
import argparse
import json
import shutil
import uuid
from pathlib import Path

import pandas as pd


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

SILVER_DIR = BASE_DIR / "data" / "silver"
EPISODES_DIR = SILVER_DIR / "episodes"
SEGMENTS_DIR = SILVER_DIR / "transcript_segments"

RSS_BRONZE_DIR = BASE_DIR / "data" / "bronze" / "rss_episodes"
RSS_TRANSCRIPT_DIR = BASE_DIR / "data" / "bronze" / "rss_transcripts"

RSS_BRONZE_PATH = RSS_BRONZE_DIR / "rss_episodes.parquet"

BACKUP_DIR = BASE_DIR / "silver_backups"

PODCAST_ID = 1


# ==========================================
# HELPERS
# ==========================================

def read_parquet_directory(path):
    return pd.read_parquet(path)


def read_transcript(path, expected_episode_key):
    records = []

    with path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSON at line {line_number}: {exc}"
                ) from exc

            if record.get("episode_key") != expected_episode_key:
                raise ValueError(
                    f"Episode key mismatch at line {line_number}"
                )

            text = record.get("text")
            start = record.get("start_seconds")
            end = record.get("end_seconds")

            if not isinstance(text, str) or not text.strip():
                raise ValueError(
                    f"Invalid transcript text at line {line_number}"
                )

            if (
                not isinstance(start, (int, float))
                or isinstance(start, bool)
                or not isinstance(end, (int, float))
                or isinstance(end, bool)
                or start < 0
                or end < start
            ):
                raise ValueError(
                    f"Invalid timestamps at line {line_number}"
                )

            records.append({
                "start": str(start),
                "end": str(end),
                "text": text.strip()
            })

    if not records:
        raise ValueError("Transcript contains no records.")

    return records


def backup_silver():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    backup_path = BACKUP_DIR / uuid.uuid4().hex
    backup_path.mkdir(parents=True)

    shutil.copytree(
        EPISODES_DIR,
        backup_path / "episodes"
    )

    shutil.copytree(
        SEGMENTS_DIR,
        backup_path / "transcript_segments"
    )

    return backup_path


# ==========================================
# LOAD EXISTING SILVER DATA
# ==========================================

def main(dry_run=False):

    print("\n===== RSS TO SILVER INTEGRATION =====")

    episodes = read_parquet_directory(EPISODES_DIR)
    segments = read_parquet_directory(SEGMENTS_DIR)

    rss = pd.read_parquet(RSS_BRONZE_PATH)

    print("Existing episodes:", len(episodes))
    print("Existing segments:", len(segments))

    if episodes["episode_id"].duplicated().any():
        raise ValueError("Duplicate existing episode IDs.")

    if episodes.duplicated(["title", "guest"]).any():
        raise ValueError("Duplicate existing title/guest pairs.")

    # ======================================
    # SELECT COMPLETED RSS TRANSCRIPTS
    # ======================================

    completed_rss = rss[
        rss["transcript_status"] == "COMPLETED"
    ].copy()

    print("Completed RSS transcripts:", len(completed_rss))

    # Stable ID assignment is maintained through
    # an episode_key-to-episode_id mapping file.

    mapping_path = SILVER_DIR / "rss_episode_id_mapping.json"

    if mapping_path.exists():
        mapping = json.loads(mapping_path.read_text())
    else:
        mapping = {}

    next_episode_id = int(episodes["episode_id"].max()) + 1

    # ======================================
    # REPAIR MISSING SOURCE EPISODE METADATA
    # ======================================

    missing_metadata_id = 207

    missing_metadata_mask = (
        segments["episode_id"].isna()
    )

    missing_metadata_segments = segments[
        missing_metadata_mask
    ].copy()

    if not missing_metadata_segments.empty:

        if len(missing_metadata_segments) != 2707:
            raise ValueError(
                "Unexpected number of unmatched source segments. "
                "Expected 2707."
            )

        if 320 in set(episodes["episode_id"].tolist()):
            raise ValueError(
                "Episode ID 320 already exists. "
                "Cannot safely assign the placeholder ID."
            )

        missing_episode = pd.DataFrame([{
            "episode_id": 320,
            "podcast_id": PODCAST_ID,
            "title": "Unattributed Episode (Source ID 207)",
            "guest": "Unknown — source metadata missing",
            "full_transcript": " ".join(
                missing_metadata_segments["text"].astype(str)
            )
        }])

        episodes = pd.concat(
            [episodes, missing_episode],
            ignore_index=True
        )

        segments.loc[
            missing_metadata_mask,
            "episode_id"
        ] = 320

        next_episode_id = 321

        print(
            "Repaired missing metadata episode:",
            "Source ID 207 | Episode ID 320 |",
            len(missing_metadata_segments),
            "segments"
        )

    new_episode_rows = []
    new_segment_frames = []

    existing_episode_ids = set(episodes["episode_id"].tolist())

    # ======================================
    # PROCESS RSS EPISODES
    # ======================================

    for _, rss_row in completed_rss.iterrows():

        episode_key = rss_row["episode_key"]
        title = rss_row["title"]
        guest = rss_row.get("guest")

        if pd.isna(guest):
            guest = None

        transcript_path = BASE_DIR / rss_row["transcript_path"]

        if not transcript_path.exists():
            raise FileNotFoundError(transcript_path)

        # Assign a stable ID or reuse its previous mapping.
        if episode_key not in mapping:
            mapping[episode_key] = next_episode_id
            next_episode_id += 1

        episode_id = int(mapping[episode_key])

        # Check whether this episode is already in Silver.
        if episode_id in existing_episode_ids:

            existing_row = episodes[
                episodes["episode_id"] == episode_id
            ].iloc[0]

            existing_guest = existing_row["guest"]

            if pd.isna(existing_guest):
                existing_guest = None

            if (
                existing_row["title"] != title
                or existing_guest != guest
            ):
                raise ValueError(
                    f"Episode ID {episode_id} is already assigned "
                    f"to a different episode."
                )

            print(
                f"Already integrated: {title} "
                f"(ID: {episode_id}). Skipping."
            )
            continue

        # Prevent duplicate title/guest combinations under another ID.
        title_match = episodes[
            (episodes["title"] == title)
            & (episodes["guest"].fillna("") == (guest or ""))
        ]

        if not title_match.empty:
            raise ValueError(
                f"Episode already exists under another ID: {title}"
            )

        transcript_records = read_transcript(
            transcript_path,
            episode_key
        )

        full_transcript = " ".join(
            record["text"] for record in transcript_records
        )

        new_episode_rows.append({
            "episode_id": episode_id,
            "podcast_id": PODCAST_ID,
            "title": title,
            "guest": guest,
            "full_transcript": full_transcript
        })

        segment_df = pd.DataFrame([
            {
                "episode_id": episode_id,
                "start": record["start"],
                "end": record["end"],
                "text": record["text"]
            }
            for record in transcript_records
        ])

        new_segment_frames.append(segment_df)

        existing_episode_ids.add(episode_id)

        print(
            f"Prepared RSS episode: {title} "
            f"(ID: {episode_id}, segments: {len(segment_df)})"
        )

    # ======================================
    # BUILD UPDATED SILVER DATA
    # ======================================

    if new_episode_rows:
        new_episodes = pd.DataFrame(new_episode_rows)

        updated_episodes = pd.concat(
            [episodes, new_episodes],
            ignore_index=True
        )

        updated_segments = pd.concat(
            [segments] + new_segment_frames,
            ignore_index=True
        )

    else:
        updated_episodes = episodes.copy()
        updated_segments = segments.copy()

    # ======================================
    # SKIP WHEN THERE IS NOTHING TO INTEGRATE
    # ======================================

    if not new_episode_rows:
        print("\\nNo new RSS episodes to integrate.")
        print("Existing Silver data remains unchanged.")
        return

    # ======================================
    # VALIDATE BEFORE WRITING
    # ======================================

    if updated_episodes["episode_id"].duplicated().any():
        raise ValueError("Duplicate episode IDs detected.")

    if len(updated_episodes) != len(episodes) + len(new_episode_rows):
        raise ValueError("Unexpected episode count.")

    if len(updated_segments) != len(segments) + sum(
        len(frame) for frame in new_segment_frames
    ):
        raise ValueError("Unexpected segment count.")

    if updated_segments["episode_id"].isna().any():
        raise ValueError("Null episode IDs in transcript segments.")

    print("\n===== PRE-WRITE VALIDATION =====")
    print("Episodes:", len(updated_episodes))
    print("Segments:", len(updated_segments))

    # ======================================
    # WRITE AND VERIFY TEMPORARY OUTPUTS
    # ======================================

    run_id = uuid.uuid4().hex

    temp_episodes = SILVER_DIR / f"episodes_tmp_{run_id}"
    temp_segments = SILVER_DIR / f"segments_tmp_{run_id}"
    old_episodes = SILVER_DIR / f"episodes_old_{run_id}"
    old_segments = SILVER_DIR / f"segments_old_{run_id}"

    temp_mapping = SILVER_DIR / f"rss_episode_id_mapping_{run_id}.tmp"
    old_mapping = SILVER_DIR / f"rss_episode_id_mapping_{run_id}.old"

    episodes_moved = False
    segments_moved = False
    mapping_moved = False

    try:
        temp_episodes.mkdir(parents=True)
        temp_segments.mkdir(parents=True)

        updated_episodes.to_parquet(
            temp_episodes / "part-00000.parquet",
            index=False
        )

        updated_segments.to_parquet(
            temp_segments / "part-00000.parquet",
            index=False
        )

        check_episodes = pd.read_parquet(temp_episodes)
        check_segments = pd.read_parquet(temp_segments)

        if len(check_episodes) != len(updated_episodes):
            raise ValueError("Episode write verification failed.")

        if len(check_segments) != len(updated_segments):
            raise ValueError("Segment write verification failed.")

        if check_episodes["episode_id"].duplicated().any():
            raise ValueError("Duplicate IDs found in temporary episodes.")

        if set(check_segments["episode_id"]) - set(check_episodes["episode_id"]):
            raise ValueError("Segments reference unknown episode IDs.")

        if dry_run:
            print("\n===== DRY RUN SUCCESSFUL =====")
            print("Episodes validated:", len(check_episodes))
            print("Segments validated:", len(check_segments))
            print("New RSS episodes:", len(new_episode_rows))
            print("Silver directories were NOT modified.")
            return

        # Create backup only after dry-run validation succeeds.
        backup_path = backup_silver()
        print("Backup created:", backup_path)

        # Write mapping to a temporary file first.
        temp_mapping.write_text(
            json.dumps(mapping, indent=2),
            encoding="utf-8"
        )

        # Preserve the old mapping if it already exists.
        if mapping_path.exists():
            mapping_path.rename(old_mapping)
            mapping_moved = True

        # Move existing Silver directories aside.
        EPISODES_DIR.rename(old_episodes)
        episodes_moved = True

        SEGMENTS_DIR.rename(old_segments)
        segments_moved = True

        # Install new Silver directories.
        temp_episodes.rename(EPISODES_DIR)
        temp_segments.rename(SEGMENTS_DIR)

        # Install the new mapping.
        temp_mapping.rename(mapping_path)

    except Exception:
        print("Integration failed. Rolling back.")

        # Remove any newly installed directories.
        if EPISODES_DIR.exists() and old_episodes.exists():
            shutil.rmtree(EPISODES_DIR)

        if SEGMENTS_DIR.exists() and old_segments.exists():
            shutil.rmtree(SEGMENTS_DIR)

        # Restore original Silver directories.
        if old_episodes.exists():
            old_episodes.rename(EPISODES_DIR)

        if old_segments.exists():
            old_segments.rename(SEGMENTS_DIR)

        # Restore the original mapping.
        if mapping_moved and old_mapping.exists():
            if mapping_path.exists():
                mapping_path.unlink()

            old_mapping.rename(mapping_path)

        raise

    finally:
        if temp_episodes.exists():
            shutil.rmtree(temp_episodes)

        if temp_segments.exists():
            shutil.rmtree(temp_segments)

        if temp_mapping.exists():
            temp_mapping.unlink()

    # Clean up old versions only after successful installation.
    if old_episodes.exists():
        shutil.rmtree(old_episodes)

    if old_segments.exists():
        shutil.rmtree(old_segments)

    if old_mapping.exists():
        old_mapping.unlink()

    print("\n===== RSS TO SILVER COMPLETED =====")
    print("Episodes:", len(updated_episodes))
    print("Transcript segments:", len(updated_segments))
    print("New RSS episodes:", len(new_episode_rows))
    print("Backup:", backup_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Integrate completed RSS transcripts into Silver."
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate integration without modifying Silver data."
    )

    args = parser.parse_args()
    main(dry_run=args.dry_run)
