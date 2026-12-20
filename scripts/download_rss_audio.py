
import argparse
import shutil
import subprocess
import time
from pathlib import Path

import pandas as pd
import requests


BASE_DIR = Path(__file__).resolve().parent.parent

BRONZE_PATH = BASE_DIR / "data/bronze/rss_episodes/rss_episodes.parquet"
AUDIO_DIR = BASE_DIR / "data/raw_rss/audio"

CHUNK_SIZE = 1024 * 1024
REQUEST_TIMEOUT = (15, 120)
MAX_RETRIES = 3
RETRY_DELAY = 5

USER_AGENT = "PodcastIntelligence/1.0"


def validate_audio(file_path):
    """Verify that FFprobe can read the downloaded audio."""
    if shutil.which("ffprobe") is None:
        raise RuntimeError("ffprobe is not installed or not in PATH.")

    result = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(file_path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )

    if result.returncode != 0:
        raise ValueError(
            f"Invalid audio file: {result.stderr.strip()}"
        )

    try:
        duration = float(result.stdout.strip())
    except ValueError as error:
        raise ValueError("Unable to determine audio duration.") from error

    if duration <= 0:
        raise ValueError("Audio duration must be positive.")

    return duration


def download_episode(audio_url, final_path):
    """Stream an audio download to a temporary file and validate it."""
    temp_path = final_path.with_suffix(final_path.suffix + ".part")

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            print(f"Download attempt {attempt}/{MAX_RETRIES}")

            with requests.get(
                audio_url,
                headers={"User-Agent": USER_AGENT},
                stream=True,
                timeout=REQUEST_TIMEOUT,
            ) as response:

                response.raise_for_status()

                content_type = response.headers.get(
                    "Content-Type", ""
                ).lower()

                if "text/html" in content_type:
                    raise ValueError(
                        "Audio URL returned HTML instead of audio."
                    )

                bytes_written = 0

                with open(temp_path, "wb") as audio_file:
                    for chunk in response.iter_content(
                        chunk_size=CHUNK_SIZE
                    ):
                        if chunk:
                            audio_file.write(chunk)
                            bytes_written += len(chunk)

            if bytes_written == 0:
                raise ValueError("Downloaded file is empty.")

            duration = validate_audio(temp_path)

            # Publish only after validation succeeds.
            temp_path.replace(final_path)

            return bytes_written, duration

        except Exception:
            temp_path.unlink(missing_ok=True)

            if attempt == MAX_RETRIES:
                raise

            print(f"Download failed. Retrying in {RETRY_DELAY} seconds...")
            time.sleep(RETRY_DELAY)

    raise RuntimeError("Download failed unexpectedly.")


def main():
    parser = argparse.ArgumentParser(
        description="Incrementally download podcast RSS audio."
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=1,
        help="Maximum number of episodes to download (default: 1).",
    )

    args = parser.parse_args()

    if args.limit < 1:
        parser.error("--limit must be at least 1.")

    if not BRONZE_PATH.exists():
        raise FileNotFoundError(
            f"RSS Bronze file not found: {BRONZE_PATH}"
        )

    AUDIO_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_parquet(BRONZE_PATH)

    required_columns = {
        "episode_key",
        "audio_url",
        "transcript_status",
    }

    missing = required_columns - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing required Bronze columns: {sorted(missing)}"
        )

    if "download_status" not in df.columns:
        df["download_status"] = "PENDING"

    if "audio_path" not in df.columns:
        df["audio_path"] = None

    if "audio_size_bytes" not in df.columns:
        df["audio_size_bytes"] = None

    if "audio_duration_seconds" not in df.columns:
        df["audio_duration_seconds"] = None

    # Reconcile files that were downloaded before status tracking existed.
    for index, row in df.iterrows():
        audio_path = AUDIO_DIR / f"{row['episode_key']}.mp3"

        if audio_path.is_file() and audio_path.stat().st_size > 0:
            try:
                duration = validate_audio(audio_path)

                df.at[index, "download_status"] = "DOWNLOADED"
                df.at[index, "audio_path"] = str(
                    audio_path.relative_to(BASE_DIR)
                )
                df.at[index, "audio_size_bytes"] = audio_path.stat().st_size
                df.at[index, "audio_duration_seconds"] = duration

            except Exception as error:
                print(
                    f"Existing audio failed validation "
                    f"for {row['episode_key']}: {error}"
                )

    # Select only pending episodes that have audio URLs.
    pending_mask = (
        df["download_status"].eq("PENDING")
        & df["audio_url"].notna()
        & df["audio_url"].astype(str).str.strip().ne("")
    )

    candidates = df.index[pending_mask].tolist()[:args.limit]

    print("\n===== AUDIO DOWNLOAD JOB =====")
    print("Total RSS episodes:", len(df))
    print("Download candidates:", len(candidates))
    print("Download limit:", args.limit)

    downloaded = 0
    failed = 0

    for index in candidates:
        row = df.loc[index]

        episode_key = str(row["episode_key"])
        audio_url = str(row["audio_url"])

        final_path = AUDIO_DIR / f"{episode_key}.mp3"

        print(f"\nEpisode: {row.get('title', episode_key)}")

        try:
            size, duration = download_episode(
                audio_url,
                final_path,
            )

            df.at[index, "download_status"] = "DOWNLOADED"
            df.at[index, "audio_path"] = str(
                final_path.relative_to(BASE_DIR)
            )
            df.at[index, "audio_size_bytes"] = size
            df.at[index, "audio_duration_seconds"] = duration

            downloaded += 1

            print("Download successful.")
            print("Size (MB):", round(size / (1024 * 1024), 2))
            print("Duration (minutes):", round(duration / 60, 2))

        except Exception as error:
            df.at[index, "download_status"] = "FAILED"
            failed += 1

            print("Download failed:", error)

    # Persist status changes, including reconciliation of old files.
    df.to_parquet(BRONZE_PATH, index=False)

    print("\n===== DOWNLOAD SUMMARY =====")
    print("New downloads:", downloaded)
    print("Failed downloads:", failed)
    print(
        "Already downloaded:",
        int(df["download_status"].eq("DOWNLOADED").sum()),
    )
    print("Remaining pending:", int(
        df["download_status"].eq("PENDING").sum()
    ))
    print("Bronze updated:", BRONZE_PATH)

    if failed > 0:
        raise RuntimeError(
            f"Audio download failed for {failed} episode(s). "
            "Check the download summary and Bronze status."
        )


if __name__ == "__main__":
    main()
