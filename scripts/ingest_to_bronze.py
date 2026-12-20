from pathlib import Path
import pandas as pd
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent.parent

SOURCE_FILE = BASE_DIR / "data/raw_source/lex_fridman_podcast.csv"

BRONZE_PATH = (
    BASE_DIR / "data/bronze/transcript_segments/"
    "bronze_transcript_segments.parquet"
)

AUDIT_PATH = BASE_DIR / "data/bronze/audit/load_audit.csv"

# Create required directories
BRONZE_PATH.parent.mkdir(parents=True, exist_ok=True)
AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)

print("Reading source dataset...")

df = pd.read_csv(SOURCE_FILE)

print("Rows:", len(df))

df["ingestion_timestamp"] = datetime.now()
df["source_system"] = "huggingface_lex_fridman"

print(df.head())

df.to_parquet(BRONZE_PATH, index=False)

print("Bronze layer created")

audit = pd.DataFrame({
    "run_date": [datetime.now()],
    "records_loaded": [len(df)],
    "status": ["SUCCESS"]
})

audit.to_csv(
    AUDIT_PATH,
    mode="a",
    header=not AUDIT_PATH.exists() or AUDIT_PATH.stat().st_size == 0,
    index=False
)

print("Audit log updated")