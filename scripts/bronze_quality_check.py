import pandas as pd

df = pd.read_parquet(
    "data/bronze/transcript_segments/"
    "bronze_transcript_segments.parquet"
)

print("\nRecord Count")

print(len(df))

print("\nDuplicate Rows")

print(df.duplicated().sum())

print("\nNull Values")

print(df.isnull().sum())