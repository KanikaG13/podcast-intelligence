
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from calendar import timegm

import feedparser
import pandas as pd
import requests


BASE_DIR = Path(__file__).resolve().parent.parent

CONFIG_PATH = BASE_DIR / "data/config/rss_feeds.json"
BRONZE_DIR = BASE_DIR / "data/bronze/rss_episodes"
BRONZE_PATH = BRONZE_DIR / "rss_episodes.parquet"
FEED_CACHE_DIR = BASE_DIR / "data/raw_rss/feeds"
AUDIT_PATH = BASE_DIR / "data/bronze/audit/rss_ingestion_audit.csv"

USER_AGENT = "PodcastIntelligence/1.0"
REQUEST_TIMEOUT = 30

EXPECTED_COLUMNS = [
    "episode_guid",
    "episode_key",
    "podcast_name",
    "source",
    "title",
    "description",
    "episode_url",
    "audio_url",
    "published_at",
    "guest",
    "ingestion_timestamp",
    "transcript_status",
]


def load_feed_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as file:
        config = json.load(file)

    if not isinstance(config.get("feeds"), list):
        raise ValueError("RSS configuration must contain a feeds list.")

    return config


def get_episode_guid(entry):
    guid = entry.get("id") or entry.get("guid")

    if guid:
        return str(guid).strip()

    link = entry.get("link")

    if link:
        return str(link).strip()

    raise ValueError("RSS entry has neither GUID nor episode URL.")


def get_audio_url(entry):
    for enclosure in entry.get("enclosures", []):
        audio_url = enclosure.get("href") or enclosure.get("url")

        if audio_url:
            return audio_url

    for link in entry.get("links", []):
        if link.get("rel") == "enclosure" and link.get("href"):
            return link["href"]

    return None


def parse_publication_date(entry):
    published = entry.get("published_parsed")

    if published:
        return datetime.fromtimestamp(
            timegm(published),
            tz=timezone.utc
        ).isoformat()

    return None


def load_existing_bronze():
    if not BRONZE_PATH.exists():
        return pd.DataFrame(columns=EXPECTED_COLUMNS)

    existing = pd.read_parquet(BRONZE_PATH)

    missing = set(EXPECTED_COLUMNS) - set(existing.columns)

    if missing:
        raise ValueError(
            f"Existing Bronze data is missing columns: {sorted(missing)}"
        )

    return existing


def write_audit(
    records_found,
    records_added,
    status,
    error=None
):
    audit = pd.DataFrame([{
        "run_timestamp": datetime.now(timezone.utc).isoformat(),
        "records_found": records_found,
        "records_added": records_added,
        "status": status,
        "error": error
    }])

    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)

    audit.to_csv(
        AUDIT_PATH,
        mode="a",
        header=not AUDIT_PATH.exists(),
        index=False
    )


def fetch_and_cache_feed(feed_url, source):
    response = requests.get(
        feed_url,
        headers={"User-Agent": USER_AGENT},
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    cache_path = FEED_CACHE_DIR / f"{source}.xml"
    cache_path.write_bytes(response.content)

    return feedparser.parse(response.content)


def ingest_feeds():
    BRONZE_DIR.mkdir(parents=True, exist_ok=True)
    FEED_CACHE_DIR.mkdir(parents=True, exist_ok=True)

    config = load_feed_config()
    existing = load_existing_bronze()

    # Use source + GUID to identify an episode.
    existing_keys = set(
        existing["episode_key"].dropna().astype(str)
    )

    new_records = []
    new_keys = set()

    total_found = 0
    failed_feeds = []

    for feed in config["feeds"]:
        if not feed.get("enabled", False):
            continue

        podcast_name = feed["podcast_name"]
        feed_url = feed["feed_url"]
        source = feed["source"]

        print(f"\nReading RSS feed: {podcast_name}")

        try:
            parsed = fetch_and_cache_feed(feed_url, source)

            if parsed.bozo and not parsed.entries:
                raise RuntimeError(str(parsed.bozo_exception))

            if not parsed.entries:
                print("No episodes found.")
                continue

            print("Episodes discovered:", len(parsed.entries))

            for entry in parsed.entries:
                total_found += 1

                try:
                    guid = get_episode_guid(entry)
                except ValueError:
                    print("Skipping entry without GUID or URL.")
                    continue

                episode_key = hashlib.sha256(
                    f"{source}:{guid}".encode("utf-8")
                ).hexdigest()

                if episode_key in existing_keys or episode_key in new_keys:
                    continue

                record = {
                    "episode_guid": guid,
                    "episode_key": episode_key,
                    "podcast_name": podcast_name,
                    "source": source,
                    "title": entry.get("title"),
                    "description": (
                        entry.get("summary")
                        or entry.get("description")
                    ),
                    "episode_url": entry.get("link"),
                    "audio_url": get_audio_url(entry),
                    "published_at": parse_publication_date(entry),
                    "guest": None,
                    "ingestion_timestamp": datetime.now(
                        timezone.utc
                    ).isoformat(),
                    "transcript_status": "PENDING"
                }

                new_records.append(record)
                new_keys.add(episode_key)

            print("Feed processed successfully.")

        except Exception as error:
            message = f"{source}: {error}"
            failed_feeds.append(message)
            print("Feed processing failed:", message)

    if new_records:
        new_df = pd.DataFrame(
            new_records,
            columns=EXPECTED_COLUMNS
        )

        combined = pd.concat(
            [existing, new_df],
            ignore_index=True
        )

        combined.to_parquet(
            BRONZE_PATH,
            index=False
        )

        print("\nNew episodes added:", len(new_records))

    else:
        combined = existing
        print("\nNo new episodes found.")

    if failed_feeds:
        status = "PARTIAL_SUCCESS" if new_records else "FAILED"
        error_message = "; ".join(failed_feeds)
    else:
        status = "SUCCESS"
        error_message = None

    write_audit(
        records_found=total_found,
        records_added=len(new_records),
        status=status,
        error=error_message
    )

    print("\n===== RSS INGESTION SUMMARY =====")
    print("Episodes discovered:", total_found)
    print("New episodes added:", len(new_records))
    print("Total Bronze records:", len(combined))
    print("Failed feeds:", len(failed_feeds))
    print("Status:", status)
    print("Bronze output:", BRONZE_PATH)

    if status != "SUCCESS":
        raise RuntimeError(
            f"RSS ingestion completed with status: {status}. "
            f"Errors: {error_message}"
        )


if __name__ == "__main__":
    try:
        ingest_feeds()
    except Exception as error:
        write_audit(
            records_found=0,
            records_added=0,
            status="FAILED",
            error=str(error)
        )
        raise
