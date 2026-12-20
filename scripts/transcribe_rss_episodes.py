
import argparse
import gc
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from faster_whisper import WhisperModel


BASE_DIR = Path(__file__).resolve().parent.parent

BRONZE_PATH = BASE_DIR / "data/bronze/rss_episodes/rss_episodes.parquet"
TRANSCRIPT_DIR = BASE_DIR / "data/bronze/rss_transcripts"
AUDIT_PATH = BASE_DIR / "data/bronze/audit/rss_transcription_audit.csv"

MODEL_SIZE = "small"
DEVICE = "cpu"
COMPUTE_TYPE = "int8"
CPU_THREADS = 4
BEAM_SIZE = 5

TRANSCRIPT_COLUMNS = [
    "episode_key",
    "episode_guid",
    "podcast_name",
    "title",
    "segment_index",
    "start_seconds",
    "end_seconds",
    "text",
    "language",
    "model",
    "transcription_timestamp",
]


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def write_audit(record):
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)

    audit = pd.DataFrame([record])

    audit.to_csv(
        AUDIT_PATH,
        mode="a",
        header=not AUDIT_PATH.exists(),
        index=False,
    )


def load_bronze():
    if not BRONZE_PATH.exists():
        raise FileNotFoundError(BRONZE_PATH)

    df = pd.read_parquet(BRONZE_PATH)

    required = {
        "episode_key",
        "episode_guid",
        "podcast_name",
        "title",
        "download_status",
        "audio_path",
        "transcript_status",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing Bronze columns: {sorted(missing)}"
        )

    return df


def transcribe_episode(model, row):
    episode_key = str(row["episode_key"])

    audio_path = BASE_DIR / str(row["audio_path"])

    if not audio_path.is_file():
        raise FileNotFoundError(
            f"Audio file not found: {audio_path}"
        )

    output_path = TRANSCRIPT_DIR / f"{episode_key}.jsonl"
    temp_path = TRANSCRIPT_DIR / f"{episode_key}.jsonl.part"

    if output_path.exists():
        raise FileExistsError(
            f"Transcript already exists: {output_path}"
        )

    segments, info = model.transcribe(
        str(audio_path),
        beam_size=BEAM_SIZE,
        vad_filter=True,
    )

    segment_count = 0
    transcription_timestamp = utc_now()

    with open(temp_path, "w", encoding="utf-8") as file:
        for index, segment in enumerate(segments):
            record = {
                "episode_key": episode_key,
                "episode_guid": row["episode_guid"],
                "podcast_name": row["podcast_name"],
                "title": row["title"],
                "segment_index": index,
                "start_seconds": round(segment.start, 3),
                "end_seconds": round(segment.end, 3),
                "text": segment.text.strip(),
                "language": info.language,
                "model": MODEL_SIZE,
                "transcription_timestamp": transcription_timestamp,
            }

            file.write(json.dumps(record, ensure_ascii=False) + "\n")
            file.flush()

            segment_count += 1

    if segment_count == 0:
        temp_path.unlink(missing_ok=True)
        raise ValueError("Transcription generated zero segments.")

    temp_path.replace(output_path)

    return {
        "output_path": output_path,
        "segments": segment_count,
        "language": info.language,
        "language_probability": info.language_probability,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Incremental RSS episode transcription."
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=1,
        help="Maximum episodes to transcribe.",
    )

    args = parser.parse_args()

    if args.limit < 1:
        parser.error("--limit must be at least 1.")

    TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)

    df = load_bronze()

    # Reconcile transcript files created by an earlier successful run.
    for index, row in df.iterrows():
        episode_key = str(row["episode_key"])
        transcript_path = TRANSCRIPT_DIR / f"{episode_key}.jsonl"

        if transcript_path.is_file() and transcript_path.stat().st_size > 0:
            df.at[index, "transcript_status"] = "COMPLETED"
            df.at[index, "transcript_path"] = str(
                transcript_path.relative_to(BASE_DIR)
            )

    if "transcript_path" not in df.columns:
        df["transcript_path"] = None

    eligible = (
        df["download_status"].eq("DOWNLOADED")
        & df["transcript_status"].eq("PENDING")
    )

    candidates = df.index[eligible].tolist()[:args.limit]

    print("\n===== TRANSCRIPTION JOB =====")
    print("Model:", MODEL_SIZE)
    print("Device:", DEVICE)
    print("Compute type:", COMPUTE_TYPE)
    print("Eligible episodes:", int(eligible.sum()))
    print("Selected episodes:", len(candidates))

    if not candidates:
        df.to_parquet(BRONZE_PATH, index=False)
        print("No pending downloaded episodes.")
        return

    print("\nLoading Faster-Whisper model...")
    model = WhisperModel(
        MODEL_SIZE,
        device=DEVICE,
        compute_type=COMPUTE_TYPE,
        cpu_threads=CPU_THREADS,
    )

    completed = 0
    failed = 0

    try:
        for index in candidates:
            row = df.loc[index]
            episode_key = str(row["episode_key"])

            print(f"\nTranscribing: {row['title']}")

            started = time.time()

            try:
                result = transcribe_episode(model, row)

                df.at[index, "transcript_status"] = "COMPLETED"
                df.at[index, "transcript_path"] = str(
                    result["output_path"].relative_to(BASE_DIR)
                )

                elapsed = round(time.time() - started, 2)

                write_audit({
                    "run_timestamp": utc_now(),
                    "episode_key": episode_key,
                    "status": "COMPLETED",
                    "segments": result["segments"],
                    "language": result["language"],
                    "processing_seconds": elapsed,
                    "error": None,
                })

                completed += 1

                print("Segments:", result["segments"])
                print("Language:", result["language"])
                print("Language probability:", round(
                    result["language_probability"], 3
                ))
                print("Processing seconds:", elapsed)
                print("Transcript:", result["output_path"])

            except Exception as error:
                df.at[index, "transcript_status"] = "FAILED"

                temp_path = (
                    TRANSCRIPT_DIR / f"{episode_key}.jsonl.part"
                )
                temp_path.unlink(missing_ok=True)

                write_audit({
                    "run_timestamp": utc_now(),
                    "episode_key": episode_key,
                    "status": "FAILED",
                    "segments": 0,
                    "language": None,
                    "processing_seconds": round(
                        time.time() - started, 2
                    ),
                    "error": str(error),
                })

                failed += 1
                print("Transcription failed:", error)

            # Persist progress after each episode.
            df.to_parquet(BRONZE_PATH, index=False)

    finally:
        del model
        gc.collect()

    print("\n===== TRANSCRIPTION SUMMARY =====")
    print("Completed:", completed)
    print("Failed:", failed)
    print(
        "Remaining pending:",
        int(df["transcript_status"].eq("PENDING").sum()),
    )
    print("Bronze updated:", BRONZE_PATH)


if __name__ == "__main__":
    main()
