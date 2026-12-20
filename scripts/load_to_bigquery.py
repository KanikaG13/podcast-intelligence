from google.cloud import bigquery
import pandas as pd


# ============================================================
# CONFIGURATION
# ============================================================

PROJECT_ID = "podcast-intelligence-504908"
DATASET_ID = "podcast_intelligence"


# ============================================================
# BIGQUERY CLIENT
# ============================================================

client = bigquery.Client(
    project=PROJECT_ID
)

print("Connected to BigQuery")
print("Project:", client.project)


# ============================================================
# GENERIC LOAD FUNCTION
# ============================================================

def load_table(df, table_name):

    table_id = (
        f"{PROJECT_ID}."
        f"{DATASET_ID}."
        f"{table_name}"
    )

    job_config = bigquery.LoadJobConfig(
        write_disposition=(
            bigquery.WriteDisposition.WRITE_TRUNCATE
        )
    )

    print("\n-----------------------------------")
    print(f"Loading {table_name}...")
    print(f"Records: {len(df)}")
    print("-----------------------------------")

    job = client.load_table_from_dataframe(
        df,
        table_id,
        job_config=job_config
    )

    job.result()

    print(f"Loaded: {table_id}")


# ============================================================
# 1. DIM PODCAST
# ============================================================

print("\n===================================")
print("1. DIM PODCAST")
print("===================================")

podcasts = pd.read_parquet(
    "data/silver/podcasts"
)

podcasts = podcasts[
    [
        "podcast_id",
        "podcast_name",
        "host"
    ]
]

podcasts["podcast_id"] = (
    podcasts["podcast_id"]
    .astype("int64")
)

load_table(
    podcasts,
    "dim_podcast"
)


# ============================================================
# 2. DIM EPISODE
# ============================================================

print("\n===================================")
print("2. DIM EPISODE")
print("===================================")

episodes = pd.read_parquet(
    "data/silver/episodes"
)

# IMPORTANT:
# Do NOT load full_transcript into BigQuery.

episodes = episodes[
    [
        "episode_id",
        "podcast_id",
        "title",
        "guest"
    ]
]

episodes["episode_id"] = (
    episodes["episode_id"]
    .astype("int64")
)

episodes["podcast_id"] = (
    episodes["podcast_id"]
    .astype("int64")
)

load_table(
    episodes,
    "dim_episode"
)


# ============================================================
# 3. DIM ENTITY
# ============================================================

print("\n===================================")
print("3. DIM ENTITY")
print("===================================")

# IMPORTANT:
# Use CLEAN entity layer.
#
# Previously:
# data/gold/entities
#
# Now:
# data/gold/entities_clean

entities = pd.read_parquet(
    "data/gold/entities_clean"
)

entities = entities[
    [
        "entity_id",
        "entity_name",
        "entity_type"
    ]
]

entities["entity_id"] = (
    entities["entity_id"]
    .astype("int64")
)

load_table(
    entities,
    "dim_entity"
)


# ============================================================
# 4. DIM TOPIC
# ============================================================

print("\n===================================")
print("4. DIM TOPIC")
print("===================================")

topics = pd.read_parquet(
    "data/gold/topics"
)

# Generate topic ID because the original
# topic dataset does not contain topic_id.

topics["topic_id"] = range(
    1,
    len(topics) + 1
)

topics = topics[
    [
        "topic_id",
        "episode_id",
        "topic",
        "score"
    ]
]

topics["topic_id"] = (
    topics["topic_id"]
    .astype("int64")
)

topics["episode_id"] = (
    topics["episode_id"]
    .astype("int64")
)

topics["score"] = (
    topics["score"]
    .astype("float64")
)

load_table(
    topics,
    "dim_topic"
)


print("\n===================================")
print("DIMENSION TABLE LOAD COMPLETE")
print("===================================")


# ============================================================
# 5. FACT EPISODE MENTIONS
# ============================================================

print("\n===================================")
print("5. FACT EPISODE MENTIONS")
print("===================================")

# IMPORTANT:
# Use the CLEAN episode mention dataset.
#
# It already contains:
#
# episode_id
# entity_id
# mention_count
#
# Therefore NO entity-name mapping is required here.

mentions = pd.read_parquet(
    "data/gold/episode_mentions_clean"
)

mentions = mentions[
    [
        "episode_id",
        "entity_id",
        "mention_count"
    ]
]

mentions["episode_id"] = (
    mentions["episode_id"]
    .astype("int64")
)

mentions["entity_id"] = (
    mentions["entity_id"]
    .astype("int64")
)

mentions["mention_count"] = (
    mentions["mention_count"]
    .astype("int64")
)


# ------------------------------------------------------------
# Fact Grain Validation
# ------------------------------------------------------------

mention_duplicates = (
    mentions
    .groupby(
        [
            "episode_id",
            "entity_id"
        ]
    )
    .size()
)

duplicate_count = (
    mention_duplicates > 1
).sum()

print(
    "Duplicate episode/entity keys:",
    duplicate_count
)

if duplicate_count > 0:

    raise ValueError(
        "fact_episode_mentions contains "
        "duplicate episode_id/entity_id keys."
    )


load_table(
    mentions,
    "fact_episode_mentions"
)


# ============================================================
# 6. FACT ENTITY RELATIONSHIPS
# ============================================================

print("\n===================================")
print("6. FACT ENTITY RELATIONSHIPS")
print("===================================")

# IMPORTANT:
# Use CLEAN relationship dataset.
#
# It already contains:
#
# entity_1_id
# entity_2_id
# co_occurrence_count
#
# Therefore NO entity-name mapping is required.

relationships = pd.read_parquet(
    "data/gold/entity_relationships_clean"
)

relationships = relationships[
    [
        "entity_1_id",
        "entity_2_id",
        "co_occurrence_count"
    ]
]

relationships["entity_1_id"] = (
    relationships["entity_1_id"]
    .astype("int64")
)

relationships["entity_2_id"] = (
    relationships["entity_2_id"]
    .astype("int64")
)

relationships["co_occurrence_count"] = (
    relationships["co_occurrence_count"]
    .astype("int64")
)


# ------------------------------------------------------------
# Relationship Grain Validation
# ------------------------------------------------------------

relationship_duplicates = (
    relationships
    .groupby(
        [
            "entity_1_id",
            "entity_2_id"
        ]
    )
    .size()
)

duplicate_relationship_count = (
    relationship_duplicates > 1
).sum()

print(
    "Duplicate entity-pair keys:",
    duplicate_relationship_count
)

if duplicate_relationship_count > 0:

    raise ValueError(
        "fact_entity_relationships contains "
        "duplicate entity pair keys."
    )


# ------------------------------------------------------------
# Self Relationship Validation
# ------------------------------------------------------------

self_relationships = (
    relationships["entity_1_id"]
    ==
    relationships["entity_2_id"]
).sum()

print(
    "Self relationships:",
    self_relationships
)

if self_relationships > 0:

    raise ValueError(
        "Self relationships detected."
    )


load_table(
    relationships,
    "fact_entity_relationships"
)


# ============================================================
# FINAL SUMMARY
# ============================================================

print("\n===================================")
print("BIGQUERY LOAD COMPLETE")
print("===================================")

print(
    "Podcasts:",
    len(podcasts)
)

print(
    "Episodes:",
    len(episodes)
)

print(
    "Clean Entities:",
    len(entities)
)

print(
    "Topics:",
    len(topics)
)

print(
    "Clean Episode Mentions:",
    len(mentions)
)

print(
    "Clean Relationships:",
    len(relationships)
)

print("\nAll BigQuery tables loaded successfully.")

# ============================================================
# FINAL SUMMARY
# ============================================================

print("\n===================================")
print("BIGQUERY LOAD SUMMARY")
print("===================================")

expected_counts = {
    "dim_podcast": len(podcasts),
    "dim_episode": len(episodes),
    "dim_entity": len(entities),
    "dim_topic": len(topics),
    "fact_episode_mentions": len(mentions),
    "fact_entity_relationships": len(relationships),
}

for table_name, expected_count in expected_counts.items():

    table_id = (
        f"{PROJECT_ID}."
        f"{DATASET_ID}."
        f"{table_name}"
    )

    table = client.get_table(table_id)

    print(
        f"{table_name}: "
        f"expected={expected_count:,}, "
        f"actual={table.num_rows:,}"
    )

    if table.num_rows != expected_count:
        raise ValueError(
            f"Row count mismatch for {table_name}"
        )

print("\nAll six BigQuery tables validated successfully.")