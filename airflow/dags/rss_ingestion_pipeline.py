
from datetime import datetime

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.empty import EmptyOperator
from airflow.operators.python import PythonOperator, BranchPythonOperator


PROJECT_DIR = "/opt/podcast-intelligence"

DOWNLOAD_LIMIT = 1
TRANSCRIPTION_LIMIT = 1

def get_silver_episode_count():
    import pandas as pd
    from pathlib import Path

    episodes_path = (
        Path(PROJECT_DIR) / "data/silver/episodes"
    )

    episodes = pd.read_parquet(episodes_path)

    return len(episodes)


def validate_silver():
    import pandas as pd

    from pathlib import Path

    base = Path(PROJECT_DIR)

    episodes_path = base / "data/silver/episodes"
    segments_path = base / "data/silver/transcript_segments"

    episodes = pd.read_parquet(episodes_path)
    segments = pd.read_parquet(segments_path)

    if episodes.empty or segments.empty:
        raise ValueError("Silver datasets must not be empty.")

    if episodes["episode_id"].duplicated().any():
        raise ValueError("Duplicate Silver episode IDs.")

    if segments["episode_id"].isna().any():
        raise ValueError("Null episode IDs in Silver segments.")

    episode_ids = set(episodes["episode_id"].astype(int))
    segment_episode_ids = set(segments["episode_id"].astype(int))

    orphan_ids = segment_episode_ids - episode_ids

    if orphan_ids:
        raise ValueError(
            f"Orphan segment episode IDs: {sorted(orphan_ids)}"
        )

    print("Silver validation passed.")
    print("Episodes:", len(episodes))
    print("Segments:", len(segments))
    print("Episode coverage:", len(segment_episode_ids))

    return len(episodes)

def decide_index_refresh(**context):
    ti = context["ti"]

    before_count = ti.xcom_pull(
        task_ids="get_silver_baseline"
    )

    after_count = ti.xcom_pull(
        task_ids="validate_silver"
    )

    if after_count > before_count:
        print(
            f"New episodes integrated: "
            f"{before_count} -> {after_count}"
        )
        return "refresh_semantic_index"

    print("No new Silver episodes. Skipping index refresh.")
    return "skip_index_refresh"



with DAG(
    dag_id="rss_ingestion_pipeline",
    description="Incremental RSS ingestion, transcription, Silver integration and semantic index refresh",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    tags=["podcast", "rss", "transcription", "semantic-search"],
) as dag:

    get_silver_baseline = PythonOperator(
        task_id="get_silver_baseline",
        python_callable=get_silver_episode_count,
    )

    ingest_rss = BashOperator(
        task_id="ingest_rss",
        bash_command=(
            f"cd {PROJECT_DIR} && "
            "python scripts/rss_ingestion.py"
        ),
    )

    download_audio = BashOperator(
        task_id="download_audio",
        bash_command=(
            f"cd {PROJECT_DIR} && "
            f"python scripts/download_rss_audio.py "
            f"--limit {DOWNLOAD_LIMIT}"
        ),
    )

    transcribe_audio = BashOperator(
        task_id="transcribe_audio",
        bash_command=(
            f"cd {PROJECT_DIR} && "
            f"python scripts/transcribe_rss_episodes_chunked.py "
            f"--limit {TRANSCRIPTION_LIMIT}"
        ),
    )

    integrate_silver = BashOperator(
        task_id="integrate_silver",
        bash_command=(
            f"cd {PROJECT_DIR} && "
            "python scripts/rss_to_silver.py"
        ),
    )

    validate_silver_task = PythonOperator(
        task_id="validate_silver",
        python_callable=validate_silver,
    )

    decide_refresh = BranchPythonOperator(
        task_id="decide_index_refresh",
        python_callable=decide_index_refresh,
    )

    refresh_semantic_index = BashOperator(
        task_id="refresh_semantic_index",
        bash_command=(
            f"cd {PROJECT_DIR} && "
            "python app/build_index.py"
        ),
    )

    skip_index_refresh = EmptyOperator(
        task_id="skip_index_refresh",
    )

    get_silver_baseline >> ingest_rss
    ingest_rss >> download_audio >> transcribe_audio
    transcribe_audio >> integrate_silver >> validate_silver_task
    validate_silver_task >> decide_refresh

    decide_refresh >> [
        refresh_semantic_index,
        skip_index_refresh,
    ]
