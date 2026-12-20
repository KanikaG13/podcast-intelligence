from pyspark.sql import SparkSession
import pandas as pd
import spacy
from collections import Counter
import os


# ============================================
# Spark Session
# ============================================

spark = (
    SparkSession.builder
    .appName("PodcastEntityExtraction")
    .getOrCreate()
)

print("Reading Silver Episodes...")

episodes = spark.read.parquet(
    "data/silver/episodes"
)

print(f"Episodes: {episodes.count()}")


# ============================================
# Convert to Pandas
# ============================================

episodes_pd = episodes.select(
    "episode_id",
    "title",
    "guest",
    "full_transcript"
).toPandas()


# ============================================
# Load Entity Blacklist
# ============================================

BLACKLIST_FILE = "config/entity_blacklist.txt"

with open(
    BLACKLIST_FILE,
    "r",
    encoding="utf-8"
) as f:
    blacklist = {
        " ".join(line.strip().lower().split())
        for line in f
        if line.strip()
    }

print(
    f"Loaded {len(blacklist)} blacklisted entities"
)


# ============================================
# Load Entity Type Corrections
# ============================================

CORRECTIONS_FILE = "config/entity_corrections.csv"

corrections_df = pd.read_csv(CORRECTIONS_FILE)

entity_corrections = dict(
    zip(
        corrections_df["entity_name"].str.strip(),
        corrections_df["correct_entity_type"].str.strip()
    )
)

print(
    f"Loaded {len(entity_corrections)} entity type corrections"
)


# ============================================
# Load spaCy
# ============================================

print("Loading spaCy model...")

nlp = spacy.load(
    "en_core_web_sm",
    disable=[
        "parser",
        "tagger",
        "lemmatizer",
        "attribute_ruler"
    ]
)

print("spaCy Loaded")

# ============================================
# Transcript Chunking
# ============================================

def split_transcript(text, chunk_size=5000, overlap=300):

    text = str(text).strip()

    if not text:
        return []

    chunks = []
    start = 0

    while start < len(text):

        end = min(start + chunk_size, len(text))

        if end < len(text):
            boundary = text.rfind(" ", start, end)

            if boundary > start:
                end = boundary

        chunk = text[start:end].strip()

        if chunk:
            actual_start = text.find(chunk, start)
            chunks.append((chunk, actual_start))

        if end >= len(text):
            break

        start = max(end - overlap, start + 1)

    return chunks

# ============================================
# Storage Lists
# ============================================

entity_master = {}

entity_mentions = []

entity_id_counter = 1


# ============================================
# Entity Extraction
# ============================================

print("\nStarting Entity Extraction...\n")


for index, row in episodes_pd.iterrows():

    if index % 5 == 0:
        print(
            f"Processing Episode "
            f"{index + 1}/{len(episodes_pd)}"
        )

    episode_id = row["episode_id"]

    transcript = str(
        row["full_transcript"]
    ).strip()

    if not transcript or transcript.lower() == "nan":
        continue

    episode_entities = []
    seen_entity_spans = set()

    chunks = split_transcript(transcript)

    for chunk_text, chunk_start in chunks:

        doc = nlp(chunk_text)

        for ent in doc.ents:

            if ent.label_ not in [
                "PERSON",
                "ORG",
                "GPE",
                "PRODUCT"
            ]:
                continue

            entity_name = " ".join(
                ent.text.split()
            ).strip()

            if len(entity_name) < 2:
                continue

            if entity_name.lower() in blacklist:
                continue

            entity_type = entity_corrections.get(
                entity_name,
                ent.label_
            )

            # Original transcript position
            absolute_start = chunk_start + ent.start_char
            absolute_end = chunk_start + ent.end_char

            # Avoid duplicate detections from overlapping chunks
            entity_span = (
                absolute_start,
                absolute_end
            )

            if entity_span in seen_entity_spans:
                continue

            seen_entity_spans.add(entity_span)

            if entity_name not in entity_master:

                entity_master[entity_name] = {
                    "entity_id": entity_id_counter,
                    "entity_name": entity_name,
                    "entity_type": entity_type
                }

                entity_id_counter += 1

            else:
                entity_type = entity_master[entity_name]["entity_type"]

            episode_entities.append(
                (entity_name, entity_type)
            )

    # ========================================
    # Count Entity Mentions Per Episode
    # ========================================

    counts = Counter(
        episode_entities
    )


    for (
        entity_name,
        entity_type
    ), mention_count in counts.items():

        entity_mentions.append({

            "episode_id": episode_id,

            "entity_name": entity_name,

            "entity_type": entity_type,

            "mention_count": mention_count

        })


# ============================================
# Create DataFrames
# ============================================

entities_df = pd.DataFrame(
    entity_master.values()
)

mentions_df = pd.DataFrame(
    entity_mentions
)


# ============================================
# Validate Gold Entity Extraction
# ============================================

print("\nValidating extracted Gold datasets...")

ALLOWED_ENTITY_TYPES = {
    "PERSON", "ORG", "GPE", "PRODUCT"
}

if entities_df.empty:
    raise ValueError("Entity extraction produced no entities.")

if mentions_df.empty:
    raise ValueError("Entity extraction produced no episode mentions.")

if entities_df["entity_id"].isna().any():
    raise ValueError("Null entity IDs detected.")

if entities_df["entity_id"].duplicated().any():
    raise ValueError("Duplicate entity IDs detected.")

if entities_df["entity_name"].isna().any():
    raise ValueError("Null entity names detected.")

if entities_df["entity_name"].str.strip().eq("").any():
    raise ValueError("Empty entity names detected.")

if not set(entities_df["entity_type"]).issubset(ALLOWED_ENTITY_TYPES):
    raise ValueError("Invalid entity types detected.")

if mentions_df[["episode_id", "entity_name", "entity_type", "mention_count"]].isna().any().any():
    raise ValueError("Null values detected in episode mentions.")

if (mentions_df["mention_count"] <= 0).any():
    raise ValueError("Non-positive mention counts detected.")

if not set(mentions_df["entity_name"]).issubset(set(entities_df["entity_name"])):
    raise ValueError("Episode mentions reference unknown entities.")

entity_type_map = entities_df.set_index("entity_name")["entity_type"]

if not mentions_df["entity_name"].map(entity_type_map).eq(mentions_df["entity_type"]).all():
    raise ValueError("Entity type inconsistency between entities and mentions.")

valid_episode_ids = set(episodes_pd["episode_id"])

if not set(mentions_df["episode_id"]).issubset(valid_episode_ids):
    raise ValueError("Unknown episode IDs detected in episode mentions.")

print("Entity validation passed.")
print("Episode mention validation passed.")
print(f"Validated entities: {len(entities_df)}")
print(f"Validated episode mentions: {len(mentions_df)}")


# ============================================
# Create Gold Directories
# ============================================

os.makedirs(
    "data/gold/entities",
    exist_ok=True
)

os.makedirs(
    "data/gold/episode_mentions",
    exist_ok=True
)

os.makedirs(
    "data/gold/entity_relationships",
    exist_ok=True
)


# ============================================
# Save Gold Entity Dataset
# ============================================

entities_df.to_parquet(
    "data/gold/entities/entities.parquet",
    index=False
)


# ============================================
# Save Episode Mentions
# ============================================

mentions_df.to_parquet(
    "data/gold/episode_mentions/episode_mentions.parquet",
    index=False
)


# ============================================
# Summary
# ============================================

print("\n===================================")
print("ENTITY EXTRACTION COMPLETE")
print("===================================")

print(
    f"Total Unique Entities: "
    f"{len(entities_df)}"
)

print(
    f"Total Episode Mentions: "
    f"{len(mentions_df)}"
)

print("\nTop Entities")

print(
    entities_df.head(20)
)

print("\nGold Layer Created Successfully")


# ============================================
# Stop Spark
# ============================================

spark.stop()