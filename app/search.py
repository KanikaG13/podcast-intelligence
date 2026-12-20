
from pathlib import Path
import json

import numpy as np
import pyarrow.parquet as pq
from sentence_transformers import SentenceTransformer

BASE_DIR = Path(__file__).resolve().parent.parent
INDEX_DIR = BASE_DIR / "index_refresh"
TOPICS_PATH = BASE_DIR / "data" / "gold" / "topics" / "topics.parquet"

EMBEDDINGS_PATH = INDEX_DIR / "transcript_embeddings.npy"
METADATA_PATH = INDEX_DIR / "transcript_metadata.jsonl"
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


class PodcastSearch:
    def __init__(self):
        print("Loading saved embeddings...")
        self.embeddings = np.load(EMBEDDINGS_PATH, mmap_mode="r")

        print("Loading metadata offsets and episode IDs...")
        offsets = []
        episode_ids = []

        with METADATA_PATH.open("rb") as file:
            while True:
                offset = file.tell()
                line = file.readline()
                if not line:
                    break

                record = json.loads(line)
                offsets.append(offset)
                episode_id = record.get("episode_id")
                episode_ids.append(
                    int(episode_id) if episode_id is not None else -1
                )

        if len(offsets) != len(self.embeddings):
            raise ValueError("Embedding and metadata counts do not match.")

        self.metadata_offsets = offsets
        self.episode_ids = np.asarray(episode_ids, dtype=np.int32)
        # Map each episode to its transcript segment positions.
        self.episode_to_indices = {}

        for index, episode_id in enumerate(self.episode_ids):
            if episode_id >= 0:
                self.episode_to_indices.setdefault(
                    int(episode_id), []
                ).append(index)

        print("Loading topic mappings...")
        topic_table = pq.read_table(
            TOPICS_PATH,
            columns=["episode_id", "topic"],
        )

        self.topic_to_episodes = {}
        for row in topic_table.to_pylist():
            topic = (row["topic"] or "").strip().casefold()
            if topic:
                self.topic_to_episodes.setdefault(topic, set()).add(
                    row["episode_id"]
                )

        self.available_topics = sorted(self.topic_to_episodes)

        print("Loading embedding model...")
        self.model = SentenceTransformer(MODEL_NAME)

        print(f"Search ready: {len(self.embeddings):,} segments.")
        print(f"Available topics: {len(self.available_topics):,}")

    def search(self, query: str, top_k: int = 10, topic: str | None = None):
        query = query.strip()

        if not query:
            return []

        top_k = max(1, min(int(top_k), 50))
        candidate_k = min(max(top_k * 4, 20), 100)

        if topic and topic.strip():
            allowed_episodes = self.topic_to_episodes.get(
                topic.strip().casefold(), set()
            )

            if not allowed_episodes:
                return []

            candidate_indices = np.flatnonzero(
                np.isin(self.episode_ids, list(allowed_episodes))
            )
        else:
            candidate_indices = np.arange(len(self.embeddings))

        if candidate_indices.size == 0:
            return []

        query_embedding = self.model.encode(
            [query],
            convert_to_numpy=True,
            normalize_embeddings=True,
        )[0].astype(np.float32)

        scores = self.embeddings[candidate_indices] @ query_embedding

        result_count = min(candidate_k, len(scores))

        best = np.argpartition(
            scores,
            len(scores) - result_count
        )[-result_count:]

        ranked = best[np.argsort(scores[best])[::-1]]

        candidates = []

        with METADATA_PATH.open("rb") as file:
            for position in ranked:
                index = int(candidate_indices[position])

                file.seek(self.metadata_offsets[index])
                item = json.loads(file.readline())

                candidates.append({
                    "index": index,
                    "similarity": float(scores[position]),
                    "item": item,
                    "episode_id": item.get("episode_id"),
                })

        # Calculate episode-level relevance.
        episode_scores = {}

        for candidate in candidates:
            episode_id = candidate["episode_id"]

            if episode_id is None:
                continue

            episode_scores.setdefault(episode_id, []).append(
                candidate["similarity"]
            )

        episode_ranking = {}

        for episode_id, episode_matches in episode_scores.items():
            episode_matches.sort(reverse=True)

            strongest = episode_matches[0]

            supporting = episode_matches[1:4]

            support_bonus = (
                0.10 * sum(supporting) / len(supporting)
                if supporting else 0.0
            )

            episode_ranking[episode_id] = strongest + support_bonus

        # Rerank individual passages using episode relevance
        # while retaining their original similarity scores.
        candidates.sort(
            key=lambda candidate: (
                episode_ranking.get(candidate["episode_id"], 0.0),
                candidate["similarity"],
            ),
            reverse=True,
        )

        results = []

        for candidate in candidates[:top_k]:
            item = candidate["item"]

            item["similarity"] = round(
                candidate["similarity"], 4
            )

            item["_index"] = candidate["index"]

            results.append(item)

        return results

    def get_neighboring_segments(
        self,
        result: dict,
        window: int = 2,
    ) -> list[dict]:
        """Retrieve neighboring segments from the same episode."""

        index = result.get("_index")

        if index is None:
            return [result]

        index = int(index)
        episode_id = int(result["episode_id"])

        episode_indices = self.episode_to_indices.get(
            episode_id, []
        )

        if not episode_indices:
            return [result]

        import bisect

        position = bisect.bisect_left(episode_indices, index)

        if (
            position >= len(episode_indices)
            or episode_indices[position] != index
        ):
            return [result]

        start = max(0, position - max(0, window))
        end = min(
            len(episode_indices),
            position + max(0, window) + 1,
        )

        segments = []

        with METADATA_PATH.open("rb") as file:
            for segment_index in episode_indices[start:end]:
                file.seek(self.metadata_offsets[segment_index])
                item = json.loads(file.readline())
                item["_index"] = segment_index
                segments.append(item)

        return segments
