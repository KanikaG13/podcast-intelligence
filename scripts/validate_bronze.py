import pandas as pd

df = pd.read_parquet(
    "data/bronze/transcript_segments/"
    "bronze_transcript_segments.parquet"
)

print(df.shape)

print(df.head())