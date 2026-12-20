
from pathlib import Path
import json
import os

import numpy as np
import pyarrow.dataset as ds
from sentence_transformers import SentenceTransformer

# ============================================================
# Configuration
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

TRANSCRIPTS_DIR = DATA_DIR / "silver" / "transcript_segments"
EPISODES_DIR = DATA_DIR / "silver" / "episodes"

# Build separately. Never overwrite the production index here.
INDEX_DIR = BASE_DIR / "index_refresh"

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIM = 384
BATCH_SIZE = 128
SCAN_BATCH_SIZE = 4096
# ============================================================
# Helpers
# ============================================================

def validate_episode_metadata(episode_lookup):
    if not episode_lookup:
        raise ValueError("No Silver episodes found.")

    if any(episode_id is None for episode_id in episode_lookup):
        raise ValueError("Null episode IDs found.")

    print(
        f"Episode metadata validation passed: "
        f"{len(episode_lookup):,} episodes."
    )


def main():
    INDEX_DIR.mkdir(parents=True, exist_ok=True)

    embedding_path = INDEX_DIR / "transcript_embeddings.npy"
    metadata_path = INDEX_DIR / "transcript_metadata.jsonl"

    temp_embedding_path = INDEX_DIR / "transcript_embeddings.tmp.npy"
    temp_metadata_path = INDEX_DIR / "transcript_metadata.tmp.jsonl"

    print("=" * 55)
    print("PODCAST SEMANTIC INDEX BUILDER")
    print("=" * 55)

    # --------------------------------------------------------
    # Load Episode Metadata
    # --------------------------------------------------------

    print("\nLoading episode metadata...")

    episode_table = ds.dataset(
        EPISODES_DIR,
        format="parquet"
    ).to_table(
        columns=["episode_id", "title", "guest"]
    )

    episode_lookup = {
        int(row["episode_id"]): {
            "title": row["title"] or "Untitled episode",
            "guest": row["guest"] or "Unknown guest",
        }
        for row in episode_table.to_pylist()
    }

    validate_episode_metadata(episode_lookup)

    print(f"Episodes loaded: {len(episode_lookup):,}")

    # --------------------------------------------------------
    # Load Transcript Dataset
    # --------------------------------------------------------

    print("\nLoading transcript dataset...")

    transcript_dataset = ds.dataset(
        TRANSCRIPTS_DIR,
        format="parquet"
    )

    # --------------------------------------------------------
    # Count Valid Transcript Records
    # --------------------------------------------------------

    print("\nCounting non-empty transcript segments...")

    total_rows = 0
    episode_ids_found = set()

    scanner = transcript_dataset.scanner(
        columns=["episode_id", "text"],
        batch_size=SCAN_BATCH_SIZE
    )

    for batch in scanner.to_batches():

        episode_values = batch.column("episode_id").to_pylist()
        text_values = batch.column("text").to_pylist()

        for episode_id, text in zip(episode_values, text_values):

            if text and text.strip():

                if episode_id is None:
                    raise ValueError(
                        "Transcript segment contains null episode_id."
                    )

                episode_id = int(episode_id)

                if episode_id not in episode_lookup:
                    raise ValueError(
                        f"Unknown transcript episode ID: {episode_id}"
                    )

                episode_ids_found.add(episode_id)
                total_rows += 1

    if total_rows == 0:
        raise RuntimeError("No non-empty transcript segments found.")

    if episode_ids_found != set(episode_lookup):
        missing = sorted(set(episode_lookup) - episode_ids_found)
        raise ValueError(
            f"Some episodes have no indexed transcript segments: {missing}"
        )

    print(f"Non-empty segments: {total_rows:,}")
    print(f"Episodes represented: {len(episode_ids_found):,}")

    # --------------------------------------------------------
    # Remove Incomplete Temporary Outputs
    # --------------------------------------------------------

    for path in (temp_embedding_path, temp_metadata_path):
        if path.exists():
            path.unlink()

    # --------------------------------------------------------
    # Load Embedding Model
    # --------------------------------------------------------

    print(f"\nLoading embedding model: {MODEL_NAME}")

    model = SentenceTransformer(MODEL_NAME)

    # --------------------------------------------------------
    # Allocate Temporary Embedding Matrix
    # --------------------------------------------------------

    print("\nAllocating embedding matrix...")

    embeddings = np.lib.format.open_memmap(
        temp_embedding_path,
        mode="w+",
        dtype=np.float32,
        shape=(total_rows, EMBEDDING_DIM)
    )

    written = 0

    # --------------------------------------------------------
    # Generate Embeddings
    # --------------------------------------------------------

    print("\nGenerating transcript embeddings...\n")

    try:
        with temp_metadata_path.open(
            "w",
            encoding="utf-8"
        ) as metadata_file:

            scanner = transcript_dataset.scanner(
                columns=["episode_id", "start", "end", "text"],
                batch_size=SCAN_BATCH_SIZE
            )

            for batch in scanner.to_batches():

                rows = batch.to_pylist()
                records = []

                for row in rows:

                    text = (row.get("text") or "").strip()

                    if not text:
                        continue

                    episode_id = int(row["episode_id"])
                    episode = episode_lookup[episode_id]

                    records.append({
                        "episode_id": episode_id,
                        "title": episode["title"],
                        "guest": episode["guest"],
                        "start": row.get("start"),
                        "end": row.get("end"),
                        "text": text,
                    })

                for offset in range(0, len(records), BATCH_SIZE):

                    chunk = records[offset:offset + BATCH_SIZE]

                    texts = [
                        record["text"]
                        for record in chunk
                    ]

                    vectors = model.encode(
                        texts,
                        batch_size=32,
                        convert_to_numpy=True,
                        normalize_embeddings=True,
                        show_progress_bar=False
                    ).astype(np.float32)

                    if vectors.shape != (
                        len(chunk),
                        EMBEDDING_DIM
                    ):
                        raise ValueError(
                            f"Unexpected embedding shape: {vectors.shape}"
                        )

                    if not np.isfinite(vectors).all():
                        raise ValueError(
                            "Non-finite embedding values detected."
                        )

                    end = written + len(chunk)

                    embeddings[written:end] = vectors

                    for record in chunk:
                        metadata_file.write(
                            json.dumps(
                                record,
                                ensure_ascii=False
                            ) + "\n"
                        )

                    written = end

                    if written % 1280 < len(chunk):
                        embeddings.flush()
                        metadata_file.flush()

                        print(
                            f"Indexed {written:,} / {total_rows:,}"
                        )

            embeddings.flush()
            metadata_file.flush()

    finally:
        del embeddings

    # --------------------------------------------------------
    # Validate Temporary Index
    # --------------------------------------------------------

    print("\nValidating generated index...")

    if written != total_rows:
        raise RuntimeError(
            f"Expected {total_rows:,} embeddings, "
            f"generated {written:,}."
        )

    temp_embeddings = np.load(
        temp_embedding_path,
        mmap_mode="r"
    )

    if temp_embeddings.shape != (
        total_rows,
        EMBEDDING_DIM
    ):
        raise ValueError("Embedding matrix shape validation failed.")

    if temp_embeddings.dtype != np.float32:
        raise ValueError("Embedding dtype validation failed.")

    metadata_count = 0
    indexed_episode_ids = set()

    with temp_metadata_path.open(
        "r",
        encoding="utf-8"
    ) as metadata_file:

        for line in metadata_file:

            record = json.loads(line)

            if not record.get("text", "").strip():
                raise ValueError("Empty transcript metadata found.")

            if record.get("episode_id") is None:
                raise ValueError("Null episode ID in metadata.")

            indexed_episode_ids.add(
                int(record["episode_id"])
            )

            metadata_count += 1

    if metadata_count != total_rows:
        raise ValueError(
            "Embedding and metadata record counts do not match."
        )

    if indexed_episode_ids != set(episode_lookup):
        raise ValueError(
            "Final index episode coverage validation failed."
        )

    del temp_embeddings

    print("Index validation passed.")
    print(f"Embedding records: {written:,}")
    print(f"Metadata records: {metadata_count:,}")
    print(f"Episode coverage: {len(indexed_episode_ids):,}")

    # --------------------------------------------------------
    # Promote Validated Temporary Files
    # --------------------------------------------------------

    # Existing production index is untouched.
    # Temporary files become final files only after validation.

    os.replace(temp_embedding_path, embedding_path)
    os.replace(temp_metadata_path, metadata_path)

    print("\n" + "=" * 55)
    print("SEMANTIC INDEX BUILD COMPLETE")
    print("=" * 55)

    print(f"Segments indexed: {written:,}")
    print(f"Episodes indexed: {len(indexed_episode_ids):,}")
    print(f"Embedding dimensions: {EMBEDDING_DIM}")
    print(f"Embeddings: {embedding_path}")
    print(f"Metadata: {metadata_path}")


if __name__ == "__main__":
    main()
