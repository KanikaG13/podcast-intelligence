import pandas as pd

rels = pd.read_parquet(
    "data/gold/entity_relationships/entity_relationships.parquet"
)

print("\nShape")

print(
    rels.shape
)

print("\nTop Relationships")

print(
    rels.sort_values(
        "co_occurrence_count",
        ascending=False
    ).head(20)
)