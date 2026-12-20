import pandas as pd

df = pd.read_csv(
    "data/raw_source/lex_fridman_podcast.csv"
)

print(df.head())

print("\nDataset Shape")
print(df.shape)

print("\nColumns")
print(df.columns)

print("\nInfo")
print(df.info())

print("\nMissing Values")
print(df.isnull().sum())

print("\nSample Transcript")

print(df["text"].iloc[0])

print("\nUnique Guests")

print(
    df["guest"]
    .dropna()
    .drop_duplicates()
    .head(30)
)

print(
    df["guest"]
    .dropna()
    .sample(20, random_state=42)
)

print("\nDuplicate Rows")

print(df.duplicated().sum())

print("\nEmpty Transcript Rows")

print(
    (df["text"]
      .astype(str)
      .str.strip() == "")
    .sum()
)

print("\nNull Start")

print(df["start"].isnull().sum())

print("\nNull End")

print(df["end"].isnull().sum())
