import pandas as pd

entities = pd.read_parquet(
    "data/gold/entities/entities.parquet"
)

mentions = pd.read_parquet(
    "data/gold/episode_mentions/episode_mentions.parquet"
)

print("\nEntities")

print(entities.shape)

print(
    entities.head(20)
)

print("\nMentions")

print(mentions.shape)

print(
    mentions.head(20)
)