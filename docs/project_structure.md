# Project Structure

## 1. Overview

The Podcast Intelligence project follows a modular folder structure that separates data processing, application development, workflow orchestration, configuration, and analytical queries.

The project is organized to support independent development and maintenance of its data engineering pipeline, AI-powered features, and business intelligence components.

## 2. Root Directory Structure

```text
podcast-intelligence/
│
├── airflow/
│   ├── dags/
│   │   ├── podcast_intelligence_pipeline.py
│   │   ├── podcast_intelligence_test.py
│   │   └── rss_ingestion_pipeline.py
│   ├── Dockerfile
│   ├── docker-compose.yaml
│   └── requirements.txt
│
├── app/
│   ├── static/
│   │   ├── css/
│   │   └── js/
│   ├── templates/
│   ├── analytics.py
│   ├── build_index.py
│   ├── main.py
│   ├── nli_verifier.py
│   ├── pipeline.py
│   ├── rag.py
│   └── search.py
│
├── config/
│   ├── custom_stopwords.txt
│   ├── entity_aliases.csv
│   ├── entity_blacklist.txt
│   └── entity_corrections.csv
│
├── docs/
│   ├── screenshots/
│   ├── bronze_layer.md
│   ├── bronze_schema.md
│   ├── bigquery_design.md
│   ├── data_dictionary.md
│   ├── data_quality_report.md
│   ├── dataset_summary.md
│   ├── entity_candidates.md
│   ├── project_architecture.md
│   ├── project_scope.md
│   └── project_structure.md
│
├── scripts/
│   ├── bronze_quality_check.py
│   ├── bronze_to_silver.py
│   ├── download_dataset.py
│   ├── entity_extraction.py
│   ├── entity_relationships.py
│   ├── entity_resolution.py
│   ├── ingest_to_bronze.py
│   ├── load_to_bigquery.py
│   ├── load_to_mongodb.py
│   ├── rss_ingestion.py
│   ├── rss_to_silver.py
│   ├── topic_extraction.py
│   └── validation scripts
│
├── sql/
│   ├── analytics_queries.sql
│   ├── bi_views.sql
│   ├── create_tables.sql
│   ├── load_dimensions.sql
│   └── load_facts.sql
│
├── README.md
├── requirements.txt
└── .gitignore
```

*Note: The tree highlights important project files and directories rather than listing every supporting or backup file.*

## 3. Major Directory Description

### airflow/

Contains Apache Airflow configuration and DAG files used to orchestrate the main podcast intelligence pipeline, RSS ingestion workflow, and pipeline testing.

### app/

Contains the application backend and user interface components.

Important modules include:

| File | Responsibility |
|---|---|
| `main.py` | FastAPI application and API routes |
| `analytics.py` | Analytical operations |
| `build_index.py` | Semantic index generation |
| `search.py` | Semantic search functionality |
| `rag.py` | Retrieval-Augmented Generation |
| `nli_verifier.py` | Answer verification |
| `pipeline.py` | Pipeline-related application functionality |

The `templates/` directory contains HTML pages, while `static/` contains CSS and JavaScript assets.

### config/

Contains configuration and supporting files for entity processing, including custom stopwords, entity aliases, blacklists, and corrections.

### docs/

Contains project documentation, dataset information, data quality reports, architecture details, warehouse design, and application screenshots.

### scripts/

Contains standalone Python scripts for data ingestion, transformation, entity extraction, relationship processing, topic extraction, validation, and database loading.

### sql/

Contains SQL scripts for warehouse table creation, analytical queries, data loading, and BI-ready view definitions.

## 4. Data Directory

The `data/` directory stores project datasets and generated processing outputs.

Its major subdirectories include:

- `bronze/` – Raw ingested transcript data.
- `silver/` – Processed transcript data.
- `gold/` – Structured analytical outputs.
- `raw_source/` – Original source data.
- `raw_rss/` – RSS-related ingestion data.
- `config/` – RSS and data configuration files.
- `evaluation/` – Evaluation-related datasets and outputs.

Generated datasets and local processing artifacts are excluded from Git where configured in `.gitignore`.

## 5. Application Interface

The application provides multiple functional pages:

| Page | Route | Purpose |
|---|---|---|
| Home | `/` | Main application overview |
| Analytics | `/dashboard` | Podcast analytics |
| Ask the Podcast | `/ask` | AI-powered question answering |
| Episode Explorer | `/episodes` | Episode exploration |
| Knowledge Graph | `/knowledge-graph` | Entity relationship exploration |
| Topic Insights | `/topics` | Topic analysis |
| Guest Comparison | `/guest-comparison` | Guest-level comparison |
| Pipeline Monitor | `/pipeline` | Pipeline monitoring |

## 6. Configuration and Environment Files

The project uses environment variables and configuration files to manage application settings and external service connections.

Example files are provided for environment configuration. Actual credentials, local environment files, virtual environments, generated datasets, indexes, logs, and backup files are excluded from version control where configured.

## 7. Project Organization Benefits

- Separates data engineering logic from application code.
- Keeps orchestration workflows organized.
- Makes SQL warehouse definitions easier to maintain.
- Supports independent development of AI and analytics features.
- Keeps project documentation and screenshots in a dedicated location.