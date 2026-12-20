from datetime import datetime

from airflow import DAG
from airflow.operators.bash import BashOperator


with DAG(
    dag_id="podcast_intelligence_pipeline",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    tags=["podcast", "data-engineering", "pipeline"],
) as dag:

    ingest_bronze = BashOperator(
        task_id="ingest_to_bronze",
        bash_command=(
            "cd /opt/podcast-intelligence && "
            "python scripts/ingest_to_bronze.py"
        ),
    )

    bronze_to_silver = BashOperator(
        task_id="bronze_to_silver",
        bash_command=(
            "cd /opt/podcast-intelligence && "
            "python scripts/bronze_to_silver.py"
        ),
    )

    entity_extraction = BashOperator(
        task_id="entity_extraction",
        bash_command=(
            "cd /opt/podcast-intelligence && "
            "python scripts/entity_extraction.py"
        ),
    )

    entity_resolution = BashOperator(
        task_id="entity_resolution",
        bash_command=(
            "cd /opt/podcast-intelligence && "
            "python scripts/entity_resolution.py"
        ),
    )

    entity_relationships = BashOperator(
        task_id="entity_relationships",
        bash_command=(
            "cd /opt/podcast-intelligence && "
            "python scripts/entity_relationships.py"
        ),
    )

    topic_extraction = BashOperator(
        task_id="topic_extraction",
        bash_command=(
            "cd /opt/podcast-intelligence && "
            "python scripts/topic_extraction.py"
        ),
    )

    load_to_bigquery = BashOperator(
        task_id="load_to_bigquery",
        bash_command=(
            "cd /opt/podcast-intelligence && "
            "python scripts/load_to_bigquery.py"
        ),
    )

    (
        ingest_bronze
        >> bronze_to_silver
        >> entity_extraction
        >> entity_relationships
        >> entity_resolution
        >> topic_extraction
        >> load_to_bigquery
    )