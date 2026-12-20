
from pathlib import Path
from collections import Counter

import pyarrow.dataset as ds
import pyarrow.parquet as pq

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


def read_parquet(path, columns=None):
    """Read a Parquet file or directory of Parquet parts."""
    return ds.dataset(path, format="parquet").to_table(
        columns=columns
    ).to_pylist()

def count_parquet_rows(path):
    """Count Parquet rows without loading the records into memory."""
    path = Path(path)

    if path.is_file():
        return pq.read_metadata(path).num_rows

    parquet_files = list(path.rglob("*.parquet"))
    return sum(
        pq.read_metadata(file).num_rows
        for file in parquet_files
    )


def get_dashboard_data():
    episodes = read_parquet(
        DATA_DIR / "silver" / "episodes",
        ["episode_id", "title", "guest"],
    )

    transcript_segment_count = count_parquet_rows(
        DATA_DIR / "silver" / "transcript_segments"
    )

    topics = read_parquet(
        DATA_DIR / "gold" / "topics" / "topics.parquet",
        ["episode_id", "topic", "score"],
    )

    entities = read_parquet(
        DATA_DIR / "gold" / "entities_clean" / "entities.parquet",
        ["entity_id", "entity_name", "entity_type"],
    )

    mentions = read_parquet(
        DATA_DIR / "gold" / "episode_mentions_clean"
        / "episode_mentions.parquet",
        ["episode_id", "entity_id", "mention_count"],
    )

    relationships = read_parquet(
        DATA_DIR / "gold" / "entity_relationships_clean"
        / "entity_relationships.parquet",
        ["entity_1_id", "entity_2_id", "co_occurrence_count"],
    )

    # Topic frequency counts how many topic records each topic has.
    topic_counts = Counter(
        row["topic"] for row in topics if row.get("topic")
    )

    # Entity type distribution.
    entity_type_counts = Counter(
        row["entity_type"] or "Unknown" for row in entities
    )

    # Number of episodes associated with each topic.
    topic_episodes = {}
    for row in topics:
        topic = row.get("topic")
        episode_id = row.get("episode_id")
        if topic:
            topic_episodes.setdefault(topic, set()).add(episode_id)

    # Resolve relationship IDs to readable entity names.
    entity_names = {
        row["entity_id"]: row["entity_name"]
        for row in entities
    }

    top_relationships = []
    for row in sorted(
        relationships,
        key=lambda r: r.get("co_occurrence_count") or 0,
        reverse=True,
    )[:10]:
        entity_1 = entity_names.get(row["entity_1_id"])
        entity_2 = entity_names.get(row["entity_2_id"])

        if entity_1 and entity_2:
            top_relationships.append({
                "pair": f"{entity_1} ↔ {entity_2}",
                "count": row["co_occurrence_count"],
            })

    return {
        "kpis": {
            "episodes": len(episodes),
            "transcript_segments": transcript_segment_count,
            "unique_topics": len(topic_counts),
            "entities": len(entities),
            "episode_mentions": len(mentions),
            "relationships": len(relationships),
        },
        "top_topics": [
            {
                "topic": topic,
                "records": count,
                "episodes": len(topic_episodes[topic]),
            }
            for topic, count in topic_counts.most_common(10)
        ],
        "entity_types": [
            {"type": name, "count": count}
            for name, count in entity_type_counts.most_common()
        ],
        "top_relationships": top_relationships,
    }
