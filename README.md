# 🎙️ Podcast Intelligence & Transcript Analytics Platform

<p align="center">
  An End-to-End Data Engineering, NLP & Podcast Analytics Platform
</p>

<p align="center">
  <b>Python · PySpark · Apache Airflow · MongoDB · Google BigQuery · FastAPI · NLP · Tableau · Power BI</b>
</p>

---

## 📌 Overview

**Podcast Intelligence & Transcript Analytics Platform** is an end-to-end Data Engineering and Analytics project that transforms podcast transcripts into structured, searchable, and meaningful insights.

The platform processes podcast data through a **Bronze–Silver–Gold Medallion Architecture**, extracts named entities and their relationships, identifies episode-level topics, and loads structured datasets into analytical storage.

It supports two ingestion workflows:

- **Hugging Face Dataset Ingestion:** Downloads the Lex Fridman Podcast transcript dataset and processes it through the primary data engineering pipeline.
- **RSS-Based Incremental Ingestion:** Collects new podcast episode information and audio from RSS feeds, transcribes the audio, and integrates the resulting transcripts into the existing Silver layer.

The processed information powers analytical dashboards, entity relationship exploration, semantic transcript search, and evidence-grounded question answering.

## 🎯 Project Objectives

- Develop an end-to-end data engineering pipeline.
- Implement Bronze, Silver, and Gold data layers.
- Process large transcript datasets using PySpark.
- Extract and classify named entities from podcast transcripts.
- Identify entity relationships using episode-level co-occurrence.
- Normalize entities using alias mapping and correction rules.
- Extract meaningful episode-level topics using NLP and TF-IDF.
- Automate data workflows using Apache Airflow.
- Store structured podcast information in MongoDB.
- Build an analytical data warehouse using Google BigQuery.
- Develop interactive dashboards using Tableau and Power BI.
- Implement semantic search using Sentence Transformers.
- Build Retrieval-Augmented Generation (RAG) for question answering.
- Evaluate generated answers against retrieved transcript evidence using NLI.

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Programming Languages | Python, SQL |
| Data Processing | PySpark, Pandas, NumPy |
| Data Architecture | Medallion Architecture |
| Data Orchestration | Apache Airflow |
| NLP | spaCy, TF-IDF, Scikit-learn |
| Database | MongoDB |
| Data Warehouse | Google BigQuery |
| Semantic Search | Sentence Transformers, Vector Embeddings |
| AI / Question Answering | RAG, Ollama |
| Answer Verification | Cross-Encoder NLI |
| Backend | FastAPI |
| Frontend | HTML, CSS, JavaScript, Chart.js |
| Business Intelligence | Tableau, Power BI |
| Containerization | Docker, Docker Compose |
| Data Formats | CSV, JSON, JSONL, Parquet |
| Audio Processing | Faster-Whisper, FFmpeg, FFprobe |

## 🏗️ System Architecture

The platform contains two ingestion workflows that converge at the Silver layer.

### Architecture Diagram

```mermaid
flowchart TD
    subgraph DATASET["Primary Dataset Pipeline"]
        A["Hugging Face Dataset"] --> B["Raw CSV"]
        B --> C["Bronze Layer"]
        C --> D["Silver Layer"]
        D --> E["Entity Extraction"]
        E --> F["Entity Relationships"]
        F --> G["Entity Resolution"]
        G --> H["Clean Gold Datasets"]
        D --> I["Topic Extraction"]
        I --> J["Gold Topics"]
    end

    subgraph RSS["RSS Incremental Pipeline"]
        R["RSS Feed Configuration"] --> S["RSS Metadata Ingestion"]
        S --> T["Audio Download"]
        T --> U["Audio Transcription"]
        U --> V["RSS to Silver Integration"]
        V --> D
    end

    H --> M["MongoDB"]
    J --> M

    H --> BQ["Google BigQuery"]
    J --> BQ

    BQ --> BI["BI Views"]
    BI --> DASH["Tableau / Power BI"]

    D --> IDX["Semantic Index Builder"]
    IDX --> SEARCH["Semantic Search"]
    SEARCH --> RAG["RAG"]
    RAG --> NLI["NLI Verification"]
    NLI --> API["FastAPI Application"]

    M --> API
    BQ --> API

    AF["Apache Airflow"] -.-> C
    AF -.-> S
    AF -.-> IDX
```

### Architecture Explanation

1. **Data Ingestion:** Collects podcast transcript data from Hugging Face and new episode information from RSS feeds.
2. **Bronze Layer:** Stores ingested transcript data and RSS episode metadata.
3. **Silver Layer:** Organizes podcast information into structured podcast, episode, and transcript-segment datasets.
4. **Gold Layer:** Stores extracted entities, episode mentions, relationships, resolved entities, and topics.
5. **Data Storage:** Uses MongoDB for document-oriented storage and Google BigQuery for analytical warehousing.
6. **Semantic Intelligence:** Generates transcript embeddings, retrieves relevant evidence, and supports question answering.
7. **Visualization:** Presents analytical insights through Tableau, Power BI, and the FastAPI application.
8. **Orchestration:** Apache Airflow coordinates the primary dataset pipeline and the separate RSS ingestion workflow.

## ⚙️ Core Data Engineering Modules

### 1. Dataset Acquisition

The primary dataset is obtained from Hugging Face:

**Dataset:** `nmac/lex_fridman_podcast`

The download script retrieves the training dataset and saves it locally as a CSV file.

**Output:**

```text
data/raw_source/lex_fridman_podcast.csv
```

This file is the input for the primary Bronze ingestion process.

### 2. Bronze Layer – Data Ingestion

The ingestion module reads the downloaded CSV and converts it into Parquet format.

**Responsibilities:**
- Read the source dataset.
- Add ingestion timestamps.
- Identify the source system.
- Store transcript records in Parquet format.
- Maintain ingestion audit information.

**Outputs:**
- Bronze transcript segments.
- Bronze ingestion audit records.

**Previously validated volume:** 803,239 transcript segments.

### 3. Silver Layer – Data Transformation

PySpark transforms the Bronze dataset into structured datasets.

**Silver datasets:**

| Dataset | Description |
|---|---|
| Podcasts | Podcast-level metadata |
| Episodes | Episode-level information |
| Transcript Segments | Individual transcript segments |

**Previously validated records:**

| Dataset | Records |
|---|---:|
| Podcasts | 1 |
| Episodes | 319 |
| Transcript Segments | 803,239 |

### 4. Entity Extraction

The entity extraction module uses **spaCy with the `en_core_web_sm` model** to identify named entities from podcast episode transcripts.

**Responsibilities:**
- Extract named entities from transcripts.
- Identify entity types.
- Apply entity blacklist rules.
- Apply entity type corrections.
- Track entity mentions by episode.
- Validate extracted records.

**Configuration files:**
- `config/entity_blacklist.txt`
- `config/entity_corrections.csv`

**Outputs:**
- Extracted entities.
- Episode-level entity mentions.

### 5. Entity Relationship Generation

This module identifies relationships between entities based on their co-occurrence within podcast episodes.

**Responsibilities:**
- Group entities by episode.
- Generate entity co-occurrence pairs.
- Aggregate relationship information.
- Validate relationship records.

**Output:** Entity relationship dataset.

### 6. Entity Resolution

Entity resolution standardizes different names or variations referring to the same entity.

It uses alias mappings and correction rules.

**Configuration files:**
- `config/entity_aliases.csv`
- `config/entity_corrections.csv`

**Responsibilities:**
- Normalize entity names.
- Apply alias mappings.
- Apply correction rules.
- Generate cleaned entity records.
- Generate cleaned episode mentions.
- Generate cleaned relationship records.

### 7. Topic Extraction

The topic extraction module uses NLP and TF-IDF techniques to identify important topics within podcast episodes.

**Responsibilities:**
- Process episode transcripts.
- Identify important terms.
- Calculate topic relevance scores.
- Generate episode-level topic records.
- Validate topic coverage.

**Previously validated output:** 3,190 topic records.

## 📊 Validated Dataset Summary

The following figures represent previously validated project outputs.

| Dataset | Record Count |
|---|---:|
| Podcasts | 1 |
| Episodes | 319 |
| Transcript Segments | 803,239 |
| Entities | 3,226 |
| Episode Mentions | 5,897 |
| Entity Relationships | 56,584 |
| Topic Records | 3,190 |

These figures are previously validated project results, not a claim that a fresh pipeline execution was performed during repository preparation.

## 🔄 Apache Airflow Orchestration

Apache Airflow automates and coordinates the project's data engineering workflows.

### 1. Primary Dataset Pipeline

**DAG ID:** `podcast_intelligence_pipeline`

The main DAG contains seven sequential tasks:

| Order | Task ID | Description |
|---:|---|---|
| 1 | `ingest_to_bronze` | Loads the raw CSV into Bronze |
| 2 | `bronze_to_silver` | Transforms Bronze data into Silver |
| 3 | `entity_extraction` | Extracts named entities and mentions |
| 4 | `entity_relationships` | Generates entity co-occurrence relationships |
| 5 | `entity_resolution` | Normalizes and cleans entity information |
| 6 | `topic_extraction` | Extracts episode-level topics |
| 7 | `load_to_bigquery` | Loads analytical datasets into BigQuery |

**Important:** `scripts/download_dataset.py` must be executed before triggering this DAG. Dataset downloading is a prerequisite, not a task inside the DAG.

### 2. RSS Incremental Ingestion Pipeline

**DAG ID:** `rss_ingestion_pipeline`

This separate workflow collects and processes new podcast episodes.

| Order | Task | Description |
|---:|---|---|
| 1 | `get_silver_baseline` | Records the existing Silver episode count |
| 2 | `ingest_rss` | Collects podcast episode metadata |
| 3 | `download_audio` | Downloads episode audio |
| 4 | `transcribe_audio` | Converts audio into transcript segments |
| 5 | `integrate_silver` | Integrates new episodes into Silver |
| 6 | `validate_silver` | Validates the updated Silver datasets |
| 7 | `decide_index_refresh` | Checks whether the episode count increased |
| 8 | `refresh_semantic_index` / `skip_index_refresh` | Refreshes the index or skips the operation |

The current DAG is configured to download and transcribe one episode per run.

The semantic index refresh is conditional: it runs when the episode count increases.

### 3. Airflow Test DAG

**DAG ID:** `podcast_intelligence_test`

A simple test DAG containing a PythonOperator task to verify basic DAG execution.

## 🗄️ Data Storage and Warehouse

### MongoDB

MongoDB stores selected structured podcast intelligence.

**Database:** `podcast_intelligence`

**Collections:**

| Collection | Description |
|---|---|
| `podcasts` | Podcast information |
| `episodes` | Episode information |
| `entities` | Extracted entities |
| `topics` | Extracted topics |
| `relationships` | Entity relationship records |

The MongoDB loading script:

- Reads podcast and episode information from Silver.
- Reads entities, topics, and relationships from Gold.
- Inserts the records into their respective collections.
- Creates indexes on entity names, episode IDs, and relationship pairs.

**Important:** The current loader clears the existing five collections before inserting the new data. Running it is a full reload, not an incremental append operation.

The MongoDB connection uses the `MONGO_URI` environment variable.

Default connection:

```text
mongodb://localhost:27017/
```

### Google BigQuery

Google BigQuery serves as the analytical data warehouse.

**Project ID:** `podcast-intelligence-504908`

**Dataset ID:** `podcast_intelligence`

The current BigQuery loading script creates and loads six tables.

#### Dimension Tables

| Table | Description |
|---|---|
| `dim_podcast` | Podcast information |
| `dim_episode` | Episode information |
| `dim_entity` | Entity information |
| `dim_topic` | Topic information |

#### Fact Tables

| Table | Description |
|---|---|
| `fact_episode_mentions` | Entity mentions within episodes |
| `fact_entity_relationships` | Entity relationship records |

The loader uses `WRITE_TRUNCATE`, so existing contents of the target tables are replaced during each load.

### BigQuery BI Views

The project also includes SQL definitions for analytical views:

- `bi_entity_mentions`
- `bi_entity_network`
- `bi_episode_overview`
- `bi_guest_entity_analysis`
- `bi_topic_analysis`

These views support downstream business intelligence reporting.

## 🤖 Semantic Search & AI Intelligence

The platform includes a semantic search and question-answering application built with FastAPI.

### 1. Semantic Search

Sentence Transformers generate vector embeddings for transcript segments.

The semantic search module retrieves relevant transcript content based on the meaning of a user's query.

**Key capabilities:**
- Semantic transcript retrieval.
- Episode-aware search.
- Transcript evidence retrieval.
- Episode metadata association.

**Embedding model:** `sentence-transformers/all-MiniLM-L6-v2`

**Embedding dimension:** 384

**Index directory:**

```text
index_refresh/
```

**Index files:**

```text
index_refresh/
├── transcript_embeddings.npy
└── transcript_metadata.jsonl
```

Both `app/build_index.py` and `app/search.py` currently use this same directory.

The index builder validates the generated embeddings and metadata before replacing the corresponding files in that directory.

### 2. Retrieval-Augmented Generation (RAG)

The RAG module retrieves relevant transcript evidence and uses a configurable Ollama model to generate answers.

The generated answers are grounded in retrieved podcast information.

Default model:

```text
qwen2.5:3b
```

### 3. Natural Language Inference (NLI)

A Cross-Encoder NLI model evaluates the relationship between generated claims and retrieved evidence.

It helps identify whether generated claims are supported or contradicted by the available evidence.

### 4. FastAPI Application Modules

| Module | Functionality |
|---|---|
| Dashboard | Displays podcast analytics and key metrics |
| Ask | Supports evidence-grounded question answering |
| Episodes | Explores podcast episode information |
| Topics | Explores extracted topics |
| Knowledge Graph | Visualizes entity relationships |
| Guest Comparison | Compares guest-related insights |
| Pipeline Monitor | Displays pipeline monitoring information |

## 📈 Business Intelligence Dashboards

The project includes Tableau and Power BI reporting assets.

### Tableau

**Included workbooks:**
- `BOOK1.twb`
- `Podcast_Intelligence_Analytics.twbx`

The dashboard analyses include:

**Main Analytics**
- KPI cards.
- Episode and entity metrics.
- Entity and topic visualizations.

**Entity Analysis**
- Entity mentions by type.
- Top entities by episode reach.
- Entity co-occurrence.

**Topic Analysis**
- Top topic scores.
- Topic frequency.
- Episode coverage.

**Guest and Entity Analysis**
- Episode coverage by guest.
- Entity mentions by guest.
- Episode-level analysis.

### Power BI

**Included report:**

`bi.pbix`

The Power BI report provides an additional interface for exploring analytical datasets.

Dashboard data connections and refresh status should be verified against the intended warehouse before presenting updated results.

## 📁 Project Structure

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
│   ├── requirements.txt
│   └── .env.example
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
│   ├── bigquery_design.md
│   ├── bronze_layer.md
│   ├── bronze_schema.md
│   ├── data_dictionary.md
│   ├── data_quality_report.md
│   ├── dataset_summary.md
│   ├── entity_candidates.md
│   ├── project_architecture.md
│   ├── project_scope.md
│   └── project_structure.md
│
├── scripts/
│   ├── download_dataset.py
│   ├── ingest_to_bronze.py
│   ├── bronze_to_silver.py
│   ├── entity_extraction.py
│   ├── entity_relationships.py
│   ├── entity_resolution.py
│   ├── topic_extraction.py
│   ├── load_to_bigquery.py
│   ├── load_to_mongodb.py
│   ├── validate_mongodb.py
│   ├── rss_ingestion.py
│   ├── download_rss_audio.py
│   ├── transcribe_rss_episodes_chunked.py
│   ├── rss_to_silver.py
│   └── ...
│
├── sql/
│   ├── analytics_queries.sql
│   ├── bi_views.sql
│   ├── create_tables.sql
│   ├── load_dimensions.sql
│   └── load_facts.sql
│
├── .env.example
├── .gitignore
├── BOOK1.twb
├── Podcast_Intelligence_Analytics.twbx
├── bi.pbix
├── requirements.txt
└── README.md
```

**Note:** This tree highlights the main project files. Supporting scripts and generated files are not shown. Generated datasets, local indexes, credentials, virtual environments, logs, and backup files are excluded from Git.

## 🖥️ Application Screenshots

The following screenshots showcase the main features of the Podcast Intelligence platform.

### Home
![Home Dashboard](docs/screenshots/home.png)
![Home Dashboard - Additional View](docs/screenshots/home_1.png)

### Analytics Dashboard
![Analytics Dashboard](docs/screenshots/analytics.png)

### Ask the Podcast
![Ask the Podcast](docs/screenshots/ask.png)
![Ask the Podcast - Additional View](docs/screenshots/ask_1.png)

### Episode Explorer
![Episode Explorer](docs/screenshots/episode.png)
![Episode Explorer - Additional View](docs/screenshots/episode_1.png)

### Knowledge Graph
![Knowledge Graph](docs/screenshots/knowledge.png)

### Topic Insights
![Topic Insights](docs/screenshots/topic.png)

### Guest Comparison
![Guest Comparison](docs/screenshots/guest.png)
![Guest Comparison - Additional View](docs/screenshots/guest_1.png)

### Pipeline Monitor
![Pipeline Monitor](docs/screenshots/pipeline.png)

## 🚀 Installation & Setup

### Prerequisites

Install or configure:

- Python environment compatible with the project dependencies.
- Java runtime compatible with the installed PySpark version.
- Docker and Docker Compose.
- MongoDB for MongoDB integration scripts.
- Google Cloud project with BigQuery access.
- Google Cloud authentication credentials.
- FFmpeg and FFprobe for RSS audio processing.
- Ollama for local RAG inference.

The Airflow Docker image is based on Apache Airflow 3.0.6 and Python 3.12.

It installs:
- OpenJDK 17 JRE.
- FFmpeg (which provides FFprobe).
- Airflow-specific Python dependencies.
- CPU-only PyTorch.
- The spaCy `en_core_web_sm` model.

### 1. Clone the Repository

```bash
git clone https://github.com/KanikaG13/podcast-intelligence.git

cd podcast-intelligence
```

### 2. Create the Python Environment

```bash
python -m venv venv
```

Activate the environment.

**Linux / WSL:**

```bash
source venv/bin/activate
```

**Windows PowerShell:**

```powershell
.\venv\Scripts\Activate.ps1
```

### 3. Install Root Dependencies

```bash
python -m pip install --upgrade pip

pip install -r requirements.txt
```

Install the spaCy English model:

```bash
python -m spacy download en_core_web_sm
```

The root requirements include the libraries for data processing, NLP, database integration, BigQuery, FastAPI, and semantic search.

Airflow dependencies are installed separately in the Docker image.

### 4. Configure Environment Variables

Create the root environment file:

```bash
cp .env.example .env
```

Create the Airflow environment file:

```bash
cp airflow/.env.example airflow/.env
```

Generate new secrets:

```bash
openssl rand -hex 32
```

Configure the required values in `airflow/.env`, including:

- Airflow JWT secret.
- Airflow API secret key.
- PostgreSQL password.
- Google Cloud project ID.
- Google Cloud credential file path.

Use newly generated secrets and your own local credential path.

**Security:** Never commit `.env` files, service-account credentials, private keys, or other secrets.

### 5. Configure RSS Feeds

The RSS ingestion script expects:

```text
data/config/rss_feeds.json
```

The `data/` directory is excluded from Git. Therefore, create the configuration file after cloning.

```bash
mkdir -p data/config
```

Example configuration:

```json
{
  "feeds": [
    {
      "podcast_name": "Lex Fridman Podcast",
      "feed_url": "https://lexfridman.com/feed/podcast/",
      "source": "lex_fridman",
      "enabled": true
    }
  ]
}
```

You can add additional podcast feeds using the same structure.

### 6. Configure Google Cloud

Authenticate using Google Cloud Application Default Credentials or an appropriate service account.

Ensure the account has the permissions required to create and load BigQuery tables.

The current BigQuery loading script specifies its project and dataset directly:

```python
PROJECT_ID = "podcast-intelligence-504908"
DATASET_ID = "podcast_intelligence"
```

Update these values if using a different Google Cloud project or dataset.

### 7. Configure MongoDB

The MongoDB integration scripts use the `MONGO_URI` environment variable.

Default connection:

```text
mongodb://localhost:27017/
```

The database is:

```text
podcast_intelligence
```

Ensure MongoDB is running before executing the MongoDB loading script.

### 8. Install Audio Processing Tools

The RSS audio workflow requires both FFmpeg and FFprobe.

The Airflow Dockerfile installs FFmpeg, which provides both utilities.

For running the RSS scripts directly outside Docker, install FFmpeg on the host and ensure both `ffmpeg` and `ffprobe` are available in the system PATH.

Verify:

```bash
ffmpeg -version
ffprobe -version
```

### 9. Download the Dataset

Run:

```bash
python scripts/download_dataset.py
```

This downloads the Hugging Face dataset and creates:

```text
data/raw_source/lex_fridman_podcast.csv
```

This file is required by the primary Bronze ingestion workflow.

## ▶️ Running the Project

### 1. Primary Dataset Pipeline

Run the scripts from the project root in the following order:

```bash
python scripts/download_dataset.py

python scripts/ingest_to_bronze.py

python scripts/bronze_to_silver.py

python scripts/entity_extraction.py

python scripts/entity_relationships.py

python scripts/entity_resolution.py

python scripts/topic_extraction.py

python scripts/load_to_bigquery.py
```

Each processing stage depends on datasets generated by the preceding stages.

The MongoDB integration is a separate loading operation:

```bash
python scripts/load_to_mongodb.py
```

Run it after the required Silver and Gold datasets have been generated.

**Important:** The MongoDB loader clears its existing collections before reloading. The BigQuery loader uses `WRITE_TRUNCATE` for its target tables.

### 2. Run the RSS Incremental Pipeline

Start the Airflow services:

```bash
cd airflow

docker compose up -d --build
```

Open:

```text
http://localhost:8080
```

Trigger the DAG:

```text
rss_ingestion_pipeline
```

The workflow:

1. Reads the RSS feed configuration.
2. Collects new episode metadata.
3. Downloads audio.
4. Transcribes audio using Faster-Whisper.
5. Integrates transcript records into Silver.
6. Validates the updated Silver datasets.
7. Conditionally refreshes the semantic index.

### 3. Build the Semantic Search Index

After Silver episode and transcript-segment datasets are available, return to the project root:

```bash
python -m app.build_index
```

The index builder uses:

```text
data/silver/episodes/
data/silver/transcript_segments/
```

It generates:

```text
index_refresh/
├── transcript_embeddings.npy
└── transcript_metadata.jsonl
```

The semantic search module reads these same files from `index_refresh/`.

**Important:** The index builder validates its generated files and replaces the existing files in this directory. Keep a backup if you need to preserve an earlier index.

### 4. Run the FastAPI Application

From the project root:

```bash
uvicorn app.main:app --reload
```

Open:

```text
http://127.0.0.1:8000
```

### 5. Run Ollama

Install Ollama and download the configured model:

```bash
ollama pull qwen2.5:3b
```

The RAG module supports the following environment variables:

| Variable | Default |
|---|---|
| `OLLAMA_URL` | `http://localhost:11434/api/generate` |
| `OLLAMA_MODEL` | `qwen2.5:3b` |

Ensure the Ollama service is running before using the question-answering functionality.

## 🎧 RSS Audio Transcription

The RSS transcription workflow uses **Faster-Whisper**.

### Configuration

| Parameter | Value |
|---|---|
| Transcription Library | Faster-Whisper |
| Model Size | `small` |
| Device | `cpu` |
| Compute Type | `int8` |
| Audio Utilities | FFmpeg, FFprobe |

The transcription script processes downloaded podcast audio and generates transcript segments.

It also uses chunk-based processing and stores transcription output and audit information.

### Airflow Dependencies

The Airflow environment uses:

| Package | Purpose |
|---|---|
| `feedparser` | RSS feed parsing |
| `faster-whisper` | Audio transcription |
| `av` | Audio/video processing |
| `sentence-transformers` | Embedding generation |
| `spacy` | NLP processing |

The Airflow Docker image also installs CPU-only PyTorch, OpenJDK 17, and FFmpeg.

## 📚 Project Documentation

Supporting technical documentation is available in the `docs/` directory.

| Document | Description |
|---|---|
| [BigQuery Design](docs/bigquery_design.md) | BigQuery dataset, dimensional model, fact tables, and BI views |
| [Project Architecture](docs/project_architecture.md) | High-level architecture and data flow across the platform |
| [Project Structure](docs/project_structure.md) | Explanation of the repository structure and main directories |
| [Bronze Layer](docs/bronze_layer.md) | Bronze layer details |
| [Bronze Schema](docs/bronze_schema.md) | Bronze dataset schema |
| [Data Dictionary](docs/data_dictionary.md) | Dataset fields and definitions |
| [Data Quality Report](docs/data_quality_report.md) | Data quality findings |
| [Dataset Summary](docs/dataset_summary.md) | Dataset overview |
| [Entity Candidates](docs/entity_candidates.md) | Entity candidate information |
| [Project Scope](docs/project_scope.md) | Project scope and objectives |

## 📌 Project Status

| Component | Status |
|---|---|
| Hugging Face Dataset Ingestion | Implemented |
| Bronze Layer | Implemented |
| Silver Layer | Implemented |
| Entity Extraction | Implemented |
| Entity Relationship Generation | Implemented |
| Entity Resolution | Implemented |
| Topic Extraction | Implemented |
| Primary Airflow DAG | Implemented |
| RSS Ingestion Workflow | Implemented |
| Audio Download and Transcription | Implemented |
| MongoDB Integration | Implemented |
| BigQuery Warehouse | Implemented |
| BigQuery BI Views | Implemented |
| Tableau Dashboards | Created |
| Power BI Report | Created |
| FastAPI Application | Implemented |
| Semantic Search | Implemented |
| RAG | Implemented |
| NLI Verification | Implemented |
| Databricks / Delta Lake Integration | Planned |
| Cloud Deployment | Planned |

## 🔮 Future Enhancements

- Integrate Databricks and Delta Lake.
- Expand RSS ingestion to additional podcast sources.
- Improve incremental data processing.
- Enhance semantic retrieval and answer evaluation.
- Improve pipeline monitoring and alerting.
- Deploy the platform using cloud infrastructure.
- Improve automated dashboard refresh and reporting.

## 👩‍💻 Author

**Kanika G.**

GitHub: [@KanikaG13](https://github.com/KanikaG13)

**Project:** Podcast Intelligence & Transcript Analytics Platform

---

<p align="center">
  Built with Python, Data Engineering, NLP, and Analytics.
</p>
