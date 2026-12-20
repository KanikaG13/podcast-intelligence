
import os
import pandas as pd
from collections import Counter

# ============================================================
# Paths
# ============================================================

ENTITIES_PATH = "data/gold/entities/entities.parquet"
MENTIONS_PATH = "data/gold/episode_mentions/episode_mentions.parquet"
RELATIONSHIPS_PATH = "data/gold/entity_relationships/entity_relationships.parquet"

ALIASES_PATH = "config/entity_aliases.csv"
CORRECTIONS_PATH = "config/entity_corrections.csv"

CLEAN_ENTITIES_PATH = "data/gold/entities_clean/entities.parquet"
CLEAN_MENTIONS_PATH = "data/gold/episode_mentions_clean/episode_mentions.parquet"
CLEAN_RELATIONSHIPS_PATH = "data/gold/entity_relationships_clean/entity_relationships.parquet"


# ============================================================
# Helper Functions
# ============================================================

def normalize_key(value):
    if pd.isna(value):
        return ""
    return " ".join(str(value).strip().lower().split())


def clean_display_name(value):
    if pd.isna(value):
        return ""
    return " ".join(str(value).strip().split())


def validate_required_columns(df, required, name):
    missing = set(required) - set(df.columns)
    if missing:
        raise ValueError(f"{name} missing columns: {sorted(missing)}")


# ============================================================
# Load Raw Gold
# ============================================================

print("=" * 50)
print("ENTITY RESOLUTION")
print("=" * 50)

entities = pd.read_parquet(ENTITIES_PATH)
mentions = pd.read_parquet(MENTIONS_PATH)
relationships = pd.read_parquet(RELATIONSHIPS_PATH)

validate_required_columns(
    entities, ["entity_id", "entity_name", "entity_type"], "Entities"
)
validate_required_columns(
    mentions, ["episode_id", "entity_name", "mention_count"], "Mentions"
)
validate_required_columns(
    relationships,
    ["entity_1", "entity_2", "co_occurrence_count"],
    "Relationships"
)

print(f"Raw entities: {len(entities):,}")
print(f"Raw episode mentions: {len(mentions):,}")
print(f"Raw relationships: {len(relationships):,}")


# ============================================================
# Validate Raw Inputs
# ============================================================

if entities.empty or mentions.empty or relationships.empty:
    raise ValueError("One or more raw Gold datasets are empty.")

if entities["entity_name"].isna().any():
    raise ValueError("Raw entities contain null entity names.")

if entities["entity_name"].duplicated().any():
    raise ValueError("Raw entity names are not unique.")

if mentions[["episode_id", "entity_name", "mention_count"]].isna().any().any():
    raise ValueError("Raw mentions contain null required values.")

if relationships[
    ["entity_1", "entity_2", "co_occurrence_count"]
].isna().any().any():
    raise ValueError("Raw relationships contain null required values.")

if (mentions["mention_count"] <= 0).any():
    raise ValueError("Raw mention counts must be positive.")

if (relationships["co_occurrence_count"] <= 0).any():
    raise ValueError("Raw relationship counts must be positive.")

raw_entity_names = set(entities["entity_name"])

unknown_mentions = set(mentions["entity_name"]) - raw_entity_names
unknown_relationships = (
    set(relationships["entity_1"]) | set(relationships["entity_2"])
) - raw_entity_names

if unknown_mentions:
    raise ValueError(f"Unknown mention entities: {len(unknown_mentions)}")

if unknown_relationships:
    raise ValueError(
        f"Unknown relationship entities: {len(unknown_relationships)}"
    )


# ============================================================
# Load Alias Rules
# ============================================================

aliases = {}

if os.path.exists(ALIASES_PATH):
    alias_df = pd.read_csv(ALIASES_PATH)
    validate_required_columns(
        alias_df, ["alias", "canonical_name"], "Alias file"
    )

    for _, row in alias_df.iterrows():
        alias = normalize_key(row["alias"])
        canonical = clean_display_name(row["canonical_name"])

        if alias and canonical:
            aliases[alias] = canonical

print(f"Loaded aliases: {len(aliases)}")


# ============================================================
# Load Entity Type Corrections
# ============================================================

type_corrections = {}

if os.path.exists(CORRECTIONS_PATH):
    corrections_df = pd.read_csv(CORRECTIONS_PATH)
    validate_required_columns(
        corrections_df,
        ["entity_name", "correct_entity_type"],
        "Correction file"
    )

    for _, row in corrections_df.iterrows():
        name = normalize_key(row["entity_name"])
        entity_type = str(row["correct_entity_type"]).strip().upper()

        if name and entity_type:
            type_corrections[name] = entity_type

print(f"Loaded type corrections: {len(type_corrections)}")


# ============================================================
# Resolve Names and Types
# ============================================================

def resolve_name(entity_name):
    key = normalize_key(entity_name)
    if key in aliases:
        return clean_display_name(aliases[key])
    return clean_display_name(entity_name)


def resolve_type(entity_name, entity_type):
    key = normalize_key(entity_name)
    if key in type_corrections:
        return type_corrections[key]
    return str(entity_type).strip().upper()


entities["canonical_name"] = entities["entity_name"].apply(resolve_name)
entities["canonical_type"] = entities.apply(
    lambda row: resolve_type(row["entity_name"], row["entity_type"]),
    axis=1
)

if (entities["canonical_name"] == "").any():
    raise ValueError("Empty canonical entity names found.")


# ============================================================
# Build Canonical Entity Table
# ============================================================

canonical_rows = []

for canonical_name, group in entities.groupby("canonical_name", sort=True):
    type_counts = Counter(group["canonical_type"])
    canonical_type = type_counts.most_common(1)[0][0]

    canonical_rows.append({
        "entity_id": len(canonical_rows) + 1,
        "entity_name": canonical_name,
        "entity_type": canonical_type
    })

clean_entities = pd.DataFrame(canonical_rows)

entity_mapping = entities[
    ["entity_name", "canonical_name"]
].copy()

canonical_lookup = clean_entities[
    ["entity_name", "entity_id"]
].copy()


# ============================================================
# Resolve Episode Mentions
# ============================================================

print("\nResolving episode mentions...")

resolved_mentions = mentions.merge(
    entity_mapping,
    on="entity_name",
    how="left",
    validate="many_to_one"
)

resolved_mentions = resolved_mentions.merge(
    canonical_lookup,
    left_on="canonical_name",
    right_on="entity_name",
    how="left",
    validate="many_to_one",
    suffixes=("", "_canonical")
)

unresolved_mentions = int(resolved_mentions["entity_id"].isna().sum())
print(f"Unresolved episode mentions: {unresolved_mentions}")

resolved_mentions = resolved_mentions.dropna(subset=["entity_id"]).copy()

clean_mentions = (
    resolved_mentions
    .groupby(["episode_id", "entity_id"], as_index=False)["mention_count"]
    .sum()
)

clean_mentions["episode_id"] = clean_mentions["episode_id"].astype("int64")
clean_mentions["entity_id"] = clean_mentions["entity_id"].astype("int64")
clean_mentions["mention_count"] = clean_mentions["mention_count"].astype("int64")


# ============================================================
# Resolve Relationships
# ============================================================

print("\nResolving relationships...")

resolved_relationships = relationships.merge(
    entity_mapping,
    left_on="entity_1",
    right_on="entity_name",
    how="left",
    validate="many_to_one"
).rename(columns={"canonical_name": "entity_1_canonical"})

resolved_relationships = resolved_relationships.drop(columns=["entity_name"])

resolved_relationships = resolved_relationships.merge(
    entity_mapping,
    left_on="entity_2",
    right_on="entity_name",
    how="left",
    validate="many_to_one"
).rename(columns={"canonical_name": "entity_2_canonical"})

resolved_relationships = resolved_relationships.drop(columns=["entity_name"])

resolved_relationships = resolved_relationships.merge(
    canonical_lookup,
    left_on="entity_1_canonical",
    right_on="entity_name",
    how="left",
    validate="many_to_one"
).rename(columns={"entity_id": "entity_1_id"})

resolved_relationships = resolved_relationships.drop(columns=["entity_name"])

resolved_relationships = resolved_relationships.merge(
    canonical_lookup,
    left_on="entity_2_canonical",
    right_on="entity_name",
    how="left",
    validate="many_to_one"
).rename(columns={"entity_id": "entity_2_id"})

resolved_relationships = resolved_relationships.drop(columns=["entity_name"])

unresolved_1 = int(resolved_relationships["entity_1_id"].isna().sum())
unresolved_2 = int(resolved_relationships["entity_2_id"].isna().sum())

print(f"Unresolved entity 1: {unresolved_1}")
print(f"Unresolved entity 2: {unresolved_2}")

resolved_relationships = resolved_relationships.dropna(
    subset=["entity_1_id", "entity_2_id"]
).copy()

resolved_relationships["entity_1_id"] = (
    resolved_relationships["entity_1_id"].astype("int64")
)
resolved_relationships["entity_2_id"] = (
    resolved_relationships["entity_2_id"].astype("int64")
)

# Normalize pair order so (A, B) and (B, A) become one pair.
left = resolved_relationships["entity_1_id"]
right = resolved_relationships["entity_2_id"]

resolved_relationships["entity_1_id"] = left.where(left < right, right)
resolved_relationships["entity_2_id"] = right.where(left < right, left)

# Grouping also removes self-relationships created by alias merging.
clean_relationships = (
    resolved_relationships
    .groupby(["entity_1_id", "entity_2_id"], as_index=False)[
        "co_occurrence_count"
    ]
    .sum()
)

clean_relationships = clean_relationships[
    clean_relationships["entity_1_id"] != clean_relationships["entity_2_id"]
].copy()

clean_relationships["entity_1_id"] = clean_relationships["entity_1_id"].astype("int64")
clean_relationships["entity_2_id"] = clean_relationships["entity_2_id"].astype("int64")
clean_relationships["co_occurrence_count"] = (
    clean_relationships["co_occurrence_count"].astype("int64")
)


# ============================================================
# Validate Clean Gold Before Writing
# ============================================================

print("\nValidating clean Gold datasets...")

if clean_entities.empty or clean_mentions.empty or clean_relationships.empty:
    raise ValueError("A clean Gold dataset is empty.")

if clean_entities["entity_id"].isna().any():
    raise ValueError("Null canonical entity IDs found.")

if clean_entities["entity_id"].duplicated().any():
    raise ValueError("Duplicate canonical entity IDs found.")

if clean_entities["entity_name"].duplicated().any():
    raise ValueError("Duplicate canonical entity names found.")

if clean_entities[["entity_name", "entity_type"]].isna().any().any():
    raise ValueError("Null canonical entity values found.")

valid_entity_ids = set(clean_entities["entity_id"])

if clean_mentions[["episode_id", "entity_id", "mention_count"]].isna().any().any():
    raise ValueError("Null values found in clean mentions.")

if clean_mentions.duplicated(["episode_id", "entity_id"]).any():
    raise ValueError("Duplicate episode/entity pairs in clean mentions.")

if not set(clean_mentions["entity_id"]).issubset(valid_entity_ids):
    raise ValueError("Clean mentions reference unknown entity IDs.")

if (clean_mentions["mention_count"] <= 0).any():
    raise ValueError("Non-positive clean mention counts found.")

if clean_relationships[
    ["entity_1_id", "entity_2_id", "co_occurrence_count"]
].isna().any().any():
    raise ValueError("Null values found in clean relationships.")

if clean_relationships.duplicated(
    ["entity_1_id", "entity_2_id"]
).any():
    raise ValueError("Duplicate canonical relationship pairs found.")

if not set(clean_relationships["entity_1_id"]).issubset(valid_entity_ids):
    raise ValueError("Relationship left IDs reference unknown entities.")

if not set(clean_relationships["entity_2_id"]).issubset(valid_entity_ids):
    raise ValueError("Relationship right IDs reference unknown entities.")

if not (clean_relationships["entity_1_id"] < clean_relationships["entity_2_id"]).all():
    raise ValueError("Relationship pairs are not normalized or contain self-links.")

if (clean_relationships["co_occurrence_count"] <= 0).any():
    raise ValueError("Non-positive relationship counts found.")

print("All clean Gold validations passed.")


# ============================================================
# Save Clean Gold
# ============================================================

os.makedirs(os.path.dirname(CLEAN_ENTITIES_PATH), exist_ok=True)
os.makedirs(os.path.dirname(CLEAN_MENTIONS_PATH), exist_ok=True)
os.makedirs(os.path.dirname(CLEAN_RELATIONSHIPS_PATH), exist_ok=True)

print("\nSaving clean Gold datasets...")

clean_entities.to_parquet(CLEAN_ENTITIES_PATH, index=False)
clean_mentions.to_parquet(CLEAN_MENTIONS_PATH, index=False)
clean_relationships.to_parquet(CLEAN_RELATIONSHIPS_PATH, index=False)


# ============================================================
# Final Summary
# ============================================================

print("\n" + "=" * 50)
print("ENTITY RESOLUTION COMPLETE")
print("=" * 50)

print(f"Raw entities: {len(entities):,}")
print(f"Clean entities: {len(clean_entities):,}")
print(f"Raw episode mentions: {len(mentions):,}")
print(f"Clean episode mentions: {len(clean_mentions):,}")
print(f"Raw relationships: {len(relationships):,}")
print(f"Clean relationships: {len(clean_relationships):,}")
print(f"Unresolved mentions: {unresolved_mentions:,}")
print(f"Unresolved relationship endpoints: {unresolved_1 + unresolved_2:,}")

print("\nSample Clean Entities:")
print(clean_entities.head(10).to_string(index=False))

print("\nSample Clean Relationships:")
print(clean_relationships.head(10).to_string(index=False))

print("\nClean Gold Layer Created Successfully.")
