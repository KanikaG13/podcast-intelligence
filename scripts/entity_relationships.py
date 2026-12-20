import os
import pandas as pd
from collections import Counter
from itertools import combinations

# ============================================================
# Paths
# ============================================================

MENTIONS_PATH = (
    "data/gold/episode_mentions/episode_mentions.parquet"
)

ENTITIES_PATH = (
    "data/gold/entities/entities.parquet"
)

OUTPUT_PATH = (
    "data/gold/entity_relationships/"
    "entity_relationships.parquet"
)


# ============================================================
# Load Data
# ============================================================

print("Reading Episode Mentions...")

mentions = pd.read_parquet(MENTIONS_PATH)
entities = pd.read_parquet(ENTITIES_PATH)

print(f"Episode Mention Records: {len(mentions)}")
print(f"Unique Entities: {len(entities)}")


# ============================================================
# Input Validation
# ============================================================

required_mention_columns = {
    "episode_id",
    "entity_name",
    "mention_count"
}

if not required_mention_columns.issubset(mentions.columns):
    raise ValueError("Missing required episode mention columns.")

if mentions.empty:
    raise ValueError("Episode mentions dataset is empty.")

if mentions["entity_name"].isna().any():
    raise ValueError("Null entity names found.")

if mentions["episode_id"].isna().any():
    raise ValueError("Null episode IDs found.")

if not mentions["entity_name"].isin(
    entities["entity_name"]
).all():
    raise ValueError("Unknown entity names found in mentions.")


# ============================================================
# Group Entities by Episode
# ============================================================

episode_groups = (
    mentions.groupby("episode_id")["entity_name"]
    .agg(lambda values: sorted(set(values)))
)

print(f"Episodes: {len(episode_groups)}")


# ============================================================
# Generate and Aggregate Relationships
# ============================================================

relationship_counts = Counter()

print("\nGenerating Relationships...\n")

total_raw_pairs = 0

for idx, (episode_id, episode_entities) in enumerate(
    episode_groups.items(),
    start=1
):

    if idx % 25 == 0 or idx == 1:
        print(
            f"Processing Episode {idx}/{len(episode_groups)}"
        )

    if len(episode_entities) < 2:
        continue

    episode_pair_count = (
        len(episode_entities) *
        (len(episode_entities) - 1) // 2
    )

    total_raw_pairs += episode_pair_count

    relationship_counts.update(
        combinations(episode_entities, 2)
    )

print(f"\nRaw Relationships: {total_raw_pairs}")


# ============================================================
# Create Relationship DataFrame
# ============================================================

relationships_df = pd.DataFrame(
    [
        {
            "entity_1": entity_1,
            "entity_2": entity_2,
            "co_occurrence_count": count
        }
        for (entity_1, entity_2), count
        in relationship_counts.items()
    ]
)

if relationships_df.empty:
    raise ValueError("No relationships were generated.")


# ============================================================
# Validate Relationships
# ============================================================

print("\nValidating relationships...")

if relationships_df[
    ["entity_1", "entity_2", "co_occurrence_count"]
].isna().any().any():
    raise ValueError("Null relationship values found.")

if (
    relationships_df["entity_1"] >=
    relationships_df["entity_2"]
).any():
    raise ValueError("Invalid or self-relationship detected.")

if (relationships_df["co_occurrence_count"] <= 0).any():
    raise ValueError("Invalid co-occurrence counts.")

if not relationships_df["entity_1"].isin(
    entities["entity_name"]
).all():
    raise ValueError("Unknown entity_1 references.")

if not relationships_df["entity_2"].isin(
    entities["entity_name"]
).all():
    raise ValueError("Unknown entity_2 references.")

if relationships_df.duplicated(
    ["entity_1", "entity_2"]
).any():
    raise ValueError("Duplicate relationship pairs found.")

if int(relationships_df["co_occurrence_count"].sum()) != total_raw_pairs:
    raise ValueError("Relationship aggregation count mismatch.")

print("Relationship validation passed.")


# ============================================================
# Sort and Assign Relationship IDs
# ============================================================

relationships_df = (
    relationships_df
    .sort_values(
        "co_occurrence_count",
        ascending=False
    )
    .reset_index(drop=True)
)

relationships_df.insert(
    0,
    "relationship_id",
    range(1, len(relationships_df) + 1)
)


# ============================================================
# Save Gold Layer
# ============================================================

os.makedirs(
    os.path.dirname(OUTPUT_PATH),
    exist_ok=True
)

relationships_df.to_parquet(
    OUTPUT_PATH,
    index=False
)


# ============================================================
# Final Summary
# ============================================================

print("\n================================")
print("ENTITY RELATIONSHIPS COMPLETE")
print("================================")

print(f"Episodes Processed: {len(episode_groups)}")
print(f"Raw Relationships: {total_raw_pairs}")
print(f"Unique Relationships: {len(relationships_df)}")

print("\nTop 20 Relationships:")

print(relationships_df.head(20))

print("\nGold Relationship Layer Created Successfully.")