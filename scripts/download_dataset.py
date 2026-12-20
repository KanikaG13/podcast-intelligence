from pathlib import Path
from datasets import load_dataset

# Project paths
BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_PATH = BASE_DIR / "data" / "raw_source" / "lex_fridman_podcast.csv"

# Create output directory if it does not exist
OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

# Download dataset
dataset = load_dataset("nmac/lex_fridman_podcast")

print(dataset)

# Save training dataset
dataset["train"].to_csv(
    OUTPUT_PATH,
    index=False
)

print(f"Dataset downloaded successfully: {OUTPUT_PATH}")