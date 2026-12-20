import pandas as pd

topics = pd.read_parquet(
    "data/gold/topics/topics.parquet"
)

print("\nTopics Shape")

print(
    topics.shape
)

print("\nSample Topics")

print(
    topics.head(30)
)