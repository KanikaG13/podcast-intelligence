
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi import Request
from pathlib import Path
import pyarrow.dataset as ds
import pyarrow.parquet as pq
from functools import lru_cache
from pydantic import BaseModel, Field
import requests

from app.search import PodcastSearch

from app.rag import PodcastRAG

from app.analytics import get_dashboard_data

from app.pipeline import get_pipeline_data

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.search_engine = PodcastSearch()
    app.state.rag_engine = PodcastRAG(app.state.search_engine)
    yield
    app.state.rag_engine = None
    app.state.search_engine = None


app = FastAPI(
    title="Podcast Intelligence",
    description="Semantic search across podcast transcripts",
    version="1.0.0",
    lifespan=lifespan,
)

templates = Jinja2Templates(directory="app/templates")
app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={},
    )

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={},
    )

@app.get("/ask", response_class=HTMLResponse)
async def ask_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="ask.html",
        context={},
    )

class AskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=8)
    topic: str | None = Field(default=None, max_length=100)
    sub_queries: list[str] = Field(
        default_factory=list,
        max_length=5,
    )

@app.get("/api/search")
async def search(
    request: Request,
    q: str = Query(..., min_length=2, max_length=500),
    limit: int = Query(10, ge=1, le=50),
    topic: str | None = Query(None, max_length=100),
):
    try:
        results = request.app.state.search_engine.search(
            q,
            top_k=limit,
            topic=topic,
        )
        return {
            "query": q,
            "topic": topic,
            "count": len(results),
            "results": results,
        }
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Search failed. Check the server logs.",
        ) from exc

@app.post("/api/ask")
async def ask_podcast(payload: AskRequest, request: Request):
    try:
        result = request.app.state.rag_engine.ask(
            question=payload.question,
            top_k=payload.top_k,
            topic=payload.topic,
            sub_queries=payload.sub_queries or None,
        )
        return {
            "question": payload.question,
            **result,
        }
    except requests.exceptions.RequestException as exc:
        print(
            f"OLLAMA DIAGNOSTIC: {type(exc).__name__}: {exc}",
            flush=True,
        )
        raise HTTPException(
            status_code=503,
            detail="The local LLM is unavailable. Check that Ollama is running.",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to answer the question. Check the server logs.",
        ) from exc

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/api/analytics")
async def analytics():
    try:
        return get_dashboard_data()
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Analytics failed. Check the server logs."
        ) from exc


BASE_DIR = Path(__file__).resolve().parent.parent
EPISODES_PATH = BASE_DIR / "data" / "silver" / "episodes"
SEGMENTS_PATH = BASE_DIR / "data" / "silver" / "transcript_segments"
ENTITIES_PATH = BASE_DIR / "data" / "gold" / "entities_clean"
MENTIONS_PATH = BASE_DIR / "data" / "gold" / "episode_mentions_clean"
TOPICS_PATH = BASE_DIR / "data" / "gold" / "topics"


def get_guest_comparison_data():
    episodes = ds.dataset(
        EPISODES_PATH, format="parquet"
    ).to_table(
        columns=["episode_id", "guest", "title"]
    ).to_pandas()

    topics = ds.dataset(
        TOPICS_PATH, format="parquet"
    ).to_table().to_pandas()

    mentions = ds.dataset(
        MENTIONS_PATH, format="parquet"
    ).to_table().to_pandas()

    entities = ds.dataset(
        ENTITIES_PATH, format="parquet"
    ).to_table().to_pandas()

    return episodes, topics, mentions, entities


@app.get("/api/guests")
async def list_guests(
    q: str | None = Query(None, max_length=200),
):
    dataset = ds.dataset(EPISODES_PATH, format="parquet")

    table = dataset.to_table(
        columns=["guest"]
    )

    guests = sorted({
        name.strip()
        for name in table.column("guest").to_pylist()
        if name and name.strip()
    }, key=str.casefold)

    if q and q.strip():
        term = q.strip().casefold()
        guests = [
            guest for guest in guests
            if term in guest.casefold()
        ]

    return {
        "count": len(guests),
        "guests": guests,
    }


@app.get("/api/compare-guests")
async def compare_guests(
    guest_a: str = Query(..., min_length=1, max_length=200),
    guest_b: str = Query(..., min_length=1, max_length=200),
):
    episodes, topics, mentions, entities = (
        get_guest_comparison_data()
    )

    guest_a_match = episodes[
        episodes["guest"].str.casefold() == guest_a.strip().casefold()
    ]

    guest_b_match = episodes[
        episodes["guest"].str.casefold() == guest_b.strip().casefold()
    ]

    if guest_a_match.empty:
        raise HTTPException(404, "Guest A was not found.")

    if guest_b_match.empty:
        raise HTTPException(404, "Guest B was not found.")

    actual_a = guest_a_match["guest"].iloc[0]
    actual_b = guest_b_match["guest"].iloc[0]

    if actual_a.casefold() == actual_b.casefold():
        raise HTTPException(
            400, "Please select two different guests."
        )

    def build_profile(guest_episodes):
        episode_ids = guest_episodes["episode_id"].tolist()

        guest_topics = topics[
            topics["episode_id"].isin(episode_ids)
        ]

        topic_profile = (
            guest_topics.groupby("topic")["score"]
            .mean()
            .sort_values(ascending=False)
        )

        guest_mentions = mentions[
            mentions["episode_id"].isin(episode_ids)
        ]

        entity_profile = (
            guest_mentions.groupby("entity_id")["mention_count"]
            .sum()
            .reset_index()
            .merge(entities, on="entity_id", how="left")
            .sort_values("mention_count", ascending=False)
        )

        entity_profile = entity_profile.dropna(
            subset=["entity_name"]
        )

        return {
            "guest": guest_episodes["guest"].iloc[0],
            "episode_count": len(guest_episodes),
            "episodes": guest_episodes[
                ["episode_id", "title"]
            ].to_dict("records"),
            "top_topics": [
                {"topic": topic, "score": round(float(score), 4)}
                for topic, score in topic_profile.head(10).items()
            ],
            "all_topics": set(topic_profile.index),
            "top_entities": [
                {
                    "entity": row["entity_name"],
                    "entity_type": row["entity_type"],
                    "mention_count": int(row["mention_count"]),
                }
                for _, row in entity_profile.head(10).iterrows()
            ],
            "all_entities": set(entity_profile["entity_id"]),
        }

    profile_a = build_profile(guest_a_match)
    profile_b = build_profile(guest_b_match)

    common_topics = (
        profile_a["all_topics"] & profile_b["all_topics"]
    )

    unique_topics_a = (
        profile_a["all_topics"] - profile_b["all_topics"]
    )

    unique_topics_b = (
        profile_b["all_topics"] - profile_a["all_topics"]
    )

    common_entities = (
        profile_a["all_entities"] & profile_b["all_entities"]
    )

    union_topics = (
        profile_a["all_topics"] | profile_b["all_topics"]
    )

    topic_similarity = (
        len(common_topics) / len(union_topics)
        if union_topics else 0
    )

    return {
        "guest_a": {
            key: value
            for key, value in profile_a.items()
            if key not in ("all_topics", "all_entities")
        },
        "guest_b": {
            key: value
            for key, value in profile_b.items()
            if key not in ("all_topics", "all_entities")
        },
        "comparison": {
            "common_topics": sorted(common_topics),
            "unique_topics_a": sorted(unique_topics_a),
            "unique_topics_b": sorted(unique_topics_b),
            "common_topic_count": len(common_topics),
            "unique_topic_count_a": len(unique_topics_a),
            "unique_topic_count_b": len(unique_topics_b),
            "common_entity_count": len(common_entities),
            "topic_similarity": round(topic_similarity, 4),
        },
    }


@app.get("/api/episodes")
async def list_episodes(
    q: str | None = Query(None, max_length=200),
    limit: int = Query(20, ge=1, le=319),
    offset: int = Query(0, ge=0),
):
    dataset = ds.dataset(EPISODES_PATH, format="parquet")
    table = dataset.to_table(
        columns=["episode_id", "title", "guest"]
    )
    episodes = table.to_pylist()

    if q and q.strip():
        term = q.strip().casefold()
        episodes = [
            episode for episode in episodes
            if term in (episode.get("title") or "").casefold()
            or term in (episode.get("guest") or "").casefold()
        ]

    episodes.sort(key=lambda item: item["episode_id"])
    total = len(episodes)

    return {
        "count": total,
        "offset": offset,
        "limit": limit,
        "episodes": episodes[offset:offset + limit],
    }


@app.get("/api/episodes/{episode_id}/segments")
async def episode_segments(
    episode_id: int,
    q: str | None = Query(None, max_length=500),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    dataset = ds.dataset(SEGMENTS_PATH, format="parquet")

    table = dataset.to_table(
        columns=["episode_id", "start", "end", "text"],
        filter=ds.field("episode_id") == episode_id,
    )
    segments = table.to_pylist()

    if q and q.strip():
        term = q.strip().casefold()
        segments = [
            segment for segment in segments
            if term in (segment.get("text") or "").casefold()
        ]

    segments.sort(
        key=lambda item: (
            item.get("start") is None,
            item.get("start") or "",
        )
    )

    total = len(segments)
    page = segments[offset:offset + limit]

    return {
        "episode_id": episode_id,
        "count": total,
        "offset": offset,
        "limit": limit,
        "segments": page,
    }

@app.get("/api/recommendations")
async def related_conversations(
    request: Request,
    q: str = Query(..., min_length=2, max_length=500),
    exclude_episode_ids: list[int] = Query(default=[]),
    limit: int = Query(5, ge=1, le=10),
):
    search_engine = request.app.state.search_engine

    candidates = search_engine.search(
        q,
        top_k=50,
    )

    recommendations = []
    seen_episodes = set()

    for item in candidates:
        episode_id = item.get("episode_id")

        if episode_id is None:
            continue

        if episode_id in exclude_episode_ids:
            continue

        if episode_id in seen_episodes:
            continue

        seen_episodes.add(episode_id)

        recommendations.append({
            "episode_id": episode_id,
            "title": item.get("title"),
            "guest": item.get("guest"),
            "excerpt": item.get("text", ""),
            "start": item.get("start"),
            "end": item.get("end"),
            "similarity": item.get("similarity"),
        })

        if len(recommendations) >= limit:
            break

    return {
        "query": q,
        "count": len(recommendations),
        "recommendations": recommendations,
    }

@app.get("/episodes", response_class=HTMLResponse)
async def episodes_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="episodes.html",
        context={},
    )


ENTITIES_PATH = BASE_DIR / "data" / "gold" / "entities_clean" / "entities.parquet"
RELATIONSHIPS_PATH = (
    BASE_DIR / "data" / "gold" / "entity_relationships_clean"
    / "entity_relationships.parquet"
)
TOPICS_PATH = BASE_DIR / "data" / "gold" / "topics" / "topics.parquet"


@lru_cache(maxsize=1)
def load_graph_data():
    """Load the real Gold-layer graph tables once and reuse them."""
    entities = pq.read_table(ENTITIES_PATH).to_pylist()
    relationships = pq.read_table(RELATIONSHIPS_PATH).to_pylist()

    entity_by_id = {
        int(entity["entity_id"]): entity
        for entity in entities
    }

    return entity_by_id, relationships


@app.get("/api/graph/entities")
async def search_graph_entities(
    q: str = Query(..., min_length=1, max_length=100),
    limit: int = Query(20, ge=1, le=50),
):
    entity_by_id, _ = load_graph_data()
    term = q.strip().casefold()

    matches = [
        {
            "entity_id": entity_id,
            "entity_name": entity["entity_name"],
            "entity_type": entity["entity_type"],
        }
        for entity_id, entity in entity_by_id.items()
        if term in (entity.get("entity_name") or "").casefold()
    ]

    matches.sort(key=lambda item: item["entity_name"].casefold())

    return {
        "query": q,
        "count": len(matches),
        "entities": matches[:limit],
    }


@app.get("/api/graph/entity/{entity_id}")
async def get_entity_graph(
    entity_id: int,
    limit: int = Query(25, ge=1, le=50),
):
    entity_by_id, relationships = load_graph_data()
    selected = entity_by_id.get(entity_id)

    if selected is None:
        raise HTTPException(status_code=404, detail="Entity not found")

    connected = []

    for relation in relationships:
        left = int(relation["entity_1_id"])
        right = int(relation["entity_2_id"])

        if left == entity_id:
            neighbor_id = right
        elif right == entity_id:
            neighbor_id = left
        else:
            continue

        neighbor = entity_by_id.get(neighbor_id)
        if neighbor is None:
            continue

        connected.append({
            "entity_id": neighbor_id,
            "entity_name": neighbor["entity_name"],
            "entity_type": neighbor["entity_type"],
            "co_occurrence_count": int(
                relation["co_occurrence_count"] or 0
            ),
        })

    connected.sort(
        key=lambda item: item["co_occurrence_count"],
        reverse=True,
    )
    connected = connected[:limit]

    nodes = [{
        "id": entity_id,
        "label": selected["entity_name"],
        "type": selected["entity_type"],
        "selected": True,
    }]

    nodes.extend([
        {
            "id": item["entity_id"],
            "label": item["entity_name"],
            "type": item["entity_type"],
            "selected": False,
        }
        for item in connected
    ])

    edges = [
        {
            "from": entity_id,
            "to": item["entity_id"],
            "weight": item["co_occurrence_count"],
        }
        for item in connected
    ]

    return {
        "entity": {
            "entity_id": entity_id,
            "entity_name": selected["entity_name"],
            "entity_type": selected["entity_type"],
        },
        "connection_count": len(connected),
        "nodes": nodes,
        "edges": edges,
    }

@app.get("/knowledge-graph", response_class=HTMLResponse)
async def knowledge_graph_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="knowledge_graph.html",
        context={},
    )


from functools import lru_cache


@lru_cache(maxsize=1)
def load_topic_data():
    table = pq.read_table(TOPICS_PATH)
    return table.to_pylist()



@app.get("/api/topics")
async def list_topics(
    q: str | None = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=3000),
    offset: int = Query(0, ge=0),
):
    rows = load_topic_data()
    term = (q or "").strip().casefold()

    filtered = [
        row for row in rows
        if term in (row.get("topic") or "").casefold()
    ]

    stats = {}

    for row in filtered:
        topic = row.get("topic")
        if not topic:
            continue

        item = stats.setdefault(topic, {
            "topic": topic,
            "records": 0,
            "episodes": set(),
            "scores": [],
        })

        item["records"] += 1
        item["episodes"].add(row["episode_id"])

        if row.get("score") is not None:
            item["scores"].append(float(row["score"]))

    result = [
        {
            "topic": item["topic"],
            "records": item["records"],
            "episodes": len(item["episodes"]),
            "average_score": (
                round(sum(item["scores"]) / len(item["scores"]), 6)
                if item["scores"] else None
            ),
        }
        for item in stats.values()
    ]

    result.sort(
        key=lambda item: (-item["records"], item["topic"].casefold())
    )

    return {
        "count": len(result),
        "total_records": sum(item["records"] for item in result),
        "offset": offset,
        "limit": limit,
        "topics": result[offset:offset + limit],
    }


@app.get("/api/topics/{topic_name}/episodes")
async def topic_episodes(
    topic_name: str,
    limit: int = Query(50, ge=1, le=200),
):
    rows = load_topic_data()
    term = topic_name.strip().casefold()

    matches = [
        {
            "episode_id": row["episode_id"],
            "title": row["title"],
            "topic": row["topic"],
            "score": row["score"],
        }
        for row in rows
        if (row.get("topic") or "").casefold() == term
    ]

    matches.sort(
        key=lambda item: item["score"] or 0,
        reverse=True,
    )

    return {
        "topic": topic_name,
        "count": len(matches),
        "episodes": matches[:limit],
    }

@app.get("/topics", response_class=HTMLResponse)
async def topics_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="topics.html",
        context={},
    )

@app.get("/guest-comparison", response_class=HTMLResponse)
async def guest_comparison_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="guest-comparison.html",
        context={},
    )

@app.get("/api/pipeline")
async def pipeline_status():
    try:
        return get_pipeline_data()
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Pipeline inspection failed. Check the server logs.",
        ) from exc

@app.get("/pipeline", response_class=HTMLResponse)
async def pipeline_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="pipeline.html",
        context={},
    )
