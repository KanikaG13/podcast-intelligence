import argparse
import gc
import json
import subprocess
import time
import math
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from faster_whisper import WhisperModel


BASE_DIR = Path(__file__).resolve().parent.parent

BRONZE_PATH = BASE_DIR / "data/bronze/rss_episodes/rss_episodes.parquet"
TRANSCRIPT_DIR = BASE_DIR / "data/bronze/rss_transcripts"
CHUNK_DIR = BASE_DIR / "data/raw_rss/audio/chunks"
AUDIT_PATH = BASE_DIR / "data/bronze/audit/rss_transcription_audit.csv"

MODEL_SIZE = "small"
DEVICE = "cpu"
COMPUTE_TYPE = "int8"
CPU_THREADS = 2
BEAM_SIZE = 1
CHUNK_SECONDS = 300
SAMPLE_RATE = 16000

def utc_now():
    return datetime.now(timezone.utc).isoformat()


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
        raise ValueError(f"Missing Bronze columns: {sorted(missing)}")

    return df


def probe_duration(audio_path):
    command = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=True,
    )

    return float(result.stdout.strip())


def extract_chunk(audio_path, chunk_path, start, duration):
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-y",
        "-ss", str(start),
        "-i", str(audio_path),
        "-t", str(duration),
        "-vn",
        "-ac", "1",
        "-ar", str(SAMPLE_RATE),
        "-c:a", "pcm_s16le",
        str(chunk_path),
    ]

    subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=True,
    )

    if not chunk_path.exists() or chunk_path.stat().st_size == 0:
        raise RuntimeError(f"Chunk extraction failed: {chunk_path}")


def load_manifest(manifest_path, episode_key, total_chunks):
    if manifest_path.exists():
        try:
            manifest = json.loads(
                manifest_path.read_text(encoding="utf-8")
            )
        except (json.JSONDecodeError, OSError) as exc:
            raise ValueError(
                f"Cannot read checkpoint manifest: {exc}"
            ) from exc

        if not isinstance(manifest, dict):
            raise ValueError("Checkpoint manifest must be a JSON object.")

        if (
            manifest.get("episode_key") != episode_key
            or manifest.get("total_chunks") != total_chunks
            or manifest.get("chunk_seconds") != CHUNK_SECONDS
            or manifest.get("model") != MODEL_SIZE
        ):
            raise ValueError(
                "Existing manifest configuration does not match this run. "
                "Do not overwrite existing checkpoints."
            )

        completed = manifest.get("completed_chunks")

        if not isinstance(completed, list):
            raise ValueError("completed_chunks must be a list.")

        if any(
            isinstance(index, bool)
            or not isinstance(index, int)
            or index < 0
            or index >= total_chunks
            for index in completed
        ):
            raise ValueError("Manifest contains invalid chunk indexes.")

        if len(completed) != len(set(completed)):
            raise ValueError("Manifest contains duplicate chunk indexes.")

        return manifest

    return {
        "episode_key": episode_key,
        "model": MODEL_SIZE,
        "chunk_seconds": CHUNK_SECONDS,
        "total_chunks": total_chunks,
        "completed_chunks": [],
        "created_at": utc_now(),
        "updated_at": utc_now(),
    }


def save_manifest(manifest_path, manifest):
    manifest["updated_at"] = utc_now()

    temp_path = manifest_path.with_suffix(".json.tmp")
    temp_path.write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )
    temp_path.replace(manifest_path)


def transcribe_chunk(model, chunk_path, output_path, row, chunk_index, offset):
    temp_path = output_path.with_suffix(".jsonl.tmp")

    segments, info = model.transcribe(
        str(chunk_path),
        beam_size=BEAM_SIZE,
        vad_filter=True,
    )

    count = 0
    timestamp = utc_now()

    with open(temp_path, "w", encoding="utf-8") as file:
        for segment_index, segment in enumerate(segments):
            record = {
                "episode_key": str(row["episode_key"]),
                "episode_guid": str(row["episode_guid"]),
                "podcast_name": str(row["podcast_name"]),
                "title": str(row["title"]),
                "chunk_index": chunk_index,
                "segment_index": segment_index,
                "start_seconds": round(offset + segment.start, 3),
                "end_seconds": round(offset + segment.end, 3),
                "text": segment.text.strip(),
                "language": info.language,
                "model": MODEL_SIZE,
                "transcription_timestamp": timestamp,
            }

            file.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1

        file.flush()

    if count == 0:
        temp_path.unlink(missing_ok=True)
        raise RuntimeError(f"No transcript segments in chunk {chunk_index}")

    temp_path.replace(output_path)

    return count, info.language, info.language_probability



def validate_chunk_checkpoint(chunk_path, episode_key, chunk_index):
    if not chunk_path.is_file() or chunk_path.stat().st_size == 0:
        return False

    required = {
        "episode_key",
        "chunk_index",
        "segment_index",
        "start_seconds",
        "end_seconds",
        "text",
        "language",
    }

    try:
        count = 0

        with chunk_path.open(encoding="utf-8") as file:
            for line in file:
                record = json.loads(line)

                if not isinstance(record, dict):
                    return False

                if not required.issubset(record):
                    return False

                if record["episode_key"] != episode_key:
                    return False

                if record["chunk_index"] != chunk_index:
                    return False

                if not isinstance(record["text"], str) or not record["text"].strip():
                    return False

                start = record["start_seconds"]
                end = record["end_seconds"]

                if (
                    isinstance(start, bool)
                    or isinstance(end, bool)
                    or not isinstance(start, (int, float))
                    or not isinstance(end, (int, float))
                ):
                    return False

                if not math.isfinite(start) or not math.isfinite(end):
                    return False

                if start < 0 or end < start:
                    return False

                count += 1

        return count > 0

    except (OSError, ValueError, TypeError, KeyError):
        return False

def transcribe_episode(model, row):
    episode_key = str(row["episode_key"])
    audio_path = BASE_DIR / str(row["audio_path"])

    if not audio_path.is_file():
        raise FileNotFoundError(audio_path)

    episode_dir = TRANSCRIPT_DIR / episode_key
    episode_dir.mkdir(parents=True, exist_ok=True)

    duration = probe_duration(audio_path)
    total_chunks = int((duration + CHUNK_SECONDS - 1) // CHUNK_SECONDS)

    manifest_path = episode_dir / "manifest.json"
    manifest = load_manifest(manifest_path, episode_key, total_chunks)

    completed = set(manifest["completed_chunks"])
    total_segments = 0
    languages = []

    print("Audio duration:", round(duration / 60, 2), "minutes")
    print("Total chunks:", total_chunks)
    print("Already completed:", len(completed))

    for chunk_index in range(total_chunks):
        if chunk_index in completed:
            chunk_output = episode_dir / f"chunk_{chunk_index:04d}.jsonl"

            if validate_chunk_checkpoint(
                chunk_output, episode_key, chunk_index
            ):
                with chunk_output.open(encoding="utf-8") as file:
                    total_segments += sum(1 for _ in file)
                print(f"Skipping validated checkpoint: chunk {chunk_index}")
                continue

            print(f"Invalid or missing checkpoint: chunk {chunk_index}. Reprocessing.")

            # Remove invalid checkpoint files before retranscribing.
            chunk_output.unlink(missing_ok=True)

            # A manifest entry without a valid file is not a valid checkpoint.
            completed.remove(chunk_index)
            manifest["completed_chunks"] = sorted(completed)
            save_manifest(manifest_path, manifest)

        start = chunk_index * CHUNK_SECONDS
        length = min(CHUNK_SECONDS, duration - start)

        chunk_path = CHUNK_DIR / f"{episode_key}_{chunk_index:04d}.wav"
        chunk_output = episode_dir / f"chunk_{chunk_index:04d}.jsonl"

        print(
            f"\nChunk {chunk_index + 1}/{total_chunks}: "
            f"{start:.0f}s to {start + length:.0f}s"
        )

        started = time.time()

        try:
            extract_chunk(audio_path, chunk_path, start, length)

            count, language, probability = transcribe_chunk(
                model,
                chunk_path,
                chunk_output,
                row,
                chunk_index,
                start,
            )

            completed.add(chunk_index)
            manifest["completed_chunks"] = sorted(completed)
            save_manifest(manifest_path, manifest)

            total_segments += count
            languages.append(language)

            print("Segments:", count)
            print("Language:", language)
            print("Language probability:", round(probability, 3))
            print("Processing seconds:", round(time.time() - started, 2))

        finally:
            chunk_path.unlink(missing_ok=True)
            gc.collect()

    if len(completed) != total_chunks:
        raise RuntimeError("Not all chunks were completed.")

    # Validate every checkpoint before assembling the final transcript.
    for chunk_index in range(total_chunks):
        chunk_path = episode_dir / f"chunk_{chunk_index:04d}.jsonl"

        if not validate_chunk_checkpoint(
            chunk_path, episode_key, chunk_index
        ):
            raise RuntimeError(
                f"Checkpoint validation failed for chunk {chunk_index}. "
                "Final transcript assembly aborted."
            )

    print("All chunk checkpoints validated successfully.")

    final_path = TRANSCRIPT_DIR / f"{episode_key}.jsonl"
    final_temp = final_path.with_suffix(".jsonl.tmp")

    # Assemble final transcript in chronological chunk order.
    with open(final_temp, "w", encoding="utf-8") as output:
        for chunk_index in range(total_chunks):
            chunk_path = episode_dir / f"chunk_{chunk_index:04d}.jsonl"

            with open(chunk_path, encoding="utf-8") as source:
                for line in source:
                    output.write(line)

        output.flush()

    final_temp.replace(final_path)

    return {
        "output_path": final_path,
        "segments": total_segments,
        "duration_seconds": duration,
        "language": languages[0] if languages else None,
    }


def write_audit(record):
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)

    pd.DataFrame([record]).to_csv(
        AUDIT_PATH,
        mode="a",
        header=not AUDIT_PATH.exists(),
        index=False,
    )


def main():
    parser = argparse.ArgumentParser(
        description="Resumable chunk-based RSS transcription."
    )
    parser.add_argument("--limit", type=int, default=1)
    parser.add_argument("--episode-key", type=str, default=None)

    args = parser.parse_args()

    if args.limit < 1:
        parser.error("--limit must be at least 1")

    TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)
    CHUNK_DIR.mkdir(parents=True, exist_ok=True)

    df = load_bronze()

    if "transcript_path" not in df.columns:
        df["transcript_path"] = None

    eligible = (
        df["download_status"].eq("DOWNLOADED")
        & df["transcript_status"].isin(["PENDING", "FAILED", "IN_PROGRESS"])
    )

    if args.episode_key:
        eligible &= df["episode_key"].astype(str).eq(args.episode_key)

    candidates = df.index[eligible].tolist()[:args.limit]

    print("\n===== CHUNKED TRANSCRIPTION JOB =====")
    print("Model:", MODEL_SIZE)
    print("Device:", DEVICE)
    print("Compute type:", COMPUTE_TYPE)
    print("CPU threads:", CPU_THREADS)
    print("Beam size:", BEAM_SIZE)
    print("Chunk duration:", CHUNK_SECONDS, "seconds")
    print("Eligible episodes:", int(eligible.sum()))
    print("Selected episodes:", len(candidates))

    if not candidates:
        print("No eligible downloaded episodes.")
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

            print("\nTranscribing:", row["title"])
            started = time.time()

            df.at[index, "transcript_status"] = "IN_PROGRESS"
            df.to_parquet(BRONZE_PATH, index=False)

            try:
                result = transcribe_episode(model, row)

                df.at[index, "transcript_status"] = "COMPLETED"
                df.at[index, "transcript_path"] = str(
                    result["output_path"].relative_to(BASE_DIR)
                )

                write_audit({
                    "run_timestamp": utc_now(),
                    "episode_key": episode_key,
                    "status": "COMPLETED",
                    "segments": result["segments"],
                    "language": result["language"],
                    "processing_seconds": round(time.time() - started, 2),
                    "error": None,
                })

                completed += 1

                print("\nEpisode completed!")
                print("Segments:", result["segments"])
                print("Transcript:", result["output_path"])

            except Exception as error:
                df.at[index, "transcript_status"] = "FAILED"

                write_audit({
                    "run_timestamp": utc_now(),
                    "episode_key": episode_key,
                    "status": "FAILED",
                    "segments": 0,
                    "language": None,
                    "processing_seconds": round(time.time() - started, 2),
                    "error": str(error),
                })

                failed += 1
                print("Episode failed:", error)

            finally:
                df.to_parquet(BRONZE_PATH, index=False)

    finally:
        del model
        gc.collect()

    print("\n===== TRANSCRIPTION SUMMARY =====")
    print("Completed:", completed)
    print("Failed:", failed)

    if failed > 0:
        raise RuntimeError(
            f"Transcription failed for {failed} episode(s). "
            "Check the transcription audit log and Bronze status."
        )


if __name__ == "__main__":
    main()
