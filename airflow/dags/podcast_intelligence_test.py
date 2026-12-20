from airflow import DAG
from airflow.operators.python import PythonOperator
from datetime import datetime


def test_pipeline():
    print("========================================")
    print("Podcast Intelligence Airflow Pipeline")
    print("Airflow DAG is working successfully!")
    print("========================================")


with DAG(
    dag_id="podcast_intelligence_test",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    tags=["podcast", "data-engineering", "test"],
) as dag:

    test_task = PythonOperator(
        task_id="test_pipeline",
        python_callable=test_pipeline,
    )
