# Project Architecture

## 1. Overview

Podcast Intelligence is an end-to-end data engineering and analytics platform designed to process podcast transcripts and transform unstructured conversational data into structured, searchable, and analytical information.

The platform supports two ingestion workflows:

1. Dataset-based ingestion using the Lex Fridman Podcast Dataset from Hugging Face.
2. RSS-based ingestion to collect new podcast episodes, download audio, transcribe recordings, and integrate the results into the existing data pipeline.

## 2. High-Level Architecture

The platform follows a Medallion Architecture consisting of Bronze, Silver, and Gold layers.

```mermaid
flowchart TD
    A[Hugging Face Dataset] --> B[Raw CSV]
    B --> C[Bronze Layer]
    C --> D[Silver Layer]

    D --> E[Entity Extraction]
    E --> F[Relationship Extraction]
    F --> G[Entity Resolution]
    G --> H[Gold Layer]

    D --> I[Topic Extraction]
    I --> H

    R[RSS Feed] --> S[Episode Metadata]
    S --> T[Audio Download]
    T --> U[Audio Transcription]
    U --> V[RSS to Silver Integration]
    V --> D

    H --> M[MongoDB]
    H --> N[BigQuery]

    N --> O[BI Views]
    O --> P[Tableau]
    O --> Q[Power BI]

    D --> W[Semantic Index]
    W --> X[Semantic Search]
    X --> Y[RAG]
    Y --> Z[NLI Verification]
    Z --> AA[FastAPI Application]

    AB[Apache Airflow] -.-> AC[Main Dataset Pipeline]
    AB -.-> AD[RSS Ingestion Pipeline]
    AB -.-> AE[Semantic Index Refresh]
```

## 3. Bronze Layer – Raw Data Ingestion

The Bronze layer stores the source transcript dataset in its raw form.

- Source: Lex Fridman Podcast Dataset from Hugging Face.
- Input format: CSV.
- Storage format: Parquet.
- Dataset size: 803,239 transcript records.
- Ingestion metadata includes `ingestion_timestamp` and `source_system`.

The RSS ingestion workflow separately collects episode metadata and audio for transcription.

## 4. Silver Layer – Data Processing

The Silver layer contains processed transcript data.

The Bronze-to-Silver process prepares transcript records for downstream entity extraction, topic analysis, and search.

The RSS workflow integrates newly transcribed episodes into the Silver layer.

## 5. Gold Layer – Intelligence Extraction

The Gold layer contains structured analytical information derived from the processed transcripts.

Major processing activities include:

- Entity extraction using NLP.
- Entity relationship and co-occurrence extraction.
- Entity resolution and normalization.
- Episode-level topic extraction.

These outputs support analytical storage, knowledge exploration, and reporting.

## 6. Data Storage

### MongoDB

MongoDB stores the platform's structured podcast intelligence data in the following collections:

- `podcasts`
- `episodes`
- `entities`
- `topics`
- `relationships`

### Google BigQuery

BigQuery provides the analytical warehouse containing dimension and fact tables for podcast, episode, entity, topic, mention, and relationship analysis.

BI-ready views are defined to support reporting and dashboard development.

## 7. Semantic Search and AI Intelligence

The platform includes a semantic search and question-answering workflow.

1. Transcript data is converted into vector embeddings.
2. Embeddings and transcript metadata are stored in the semantic index.
3. Semantic search retrieves relevant transcript segments.
4. Retrieval-Augmented Generation (RAG) uses retrieved context to prepare answers.
5. Natural Language Inference (NLI) verification evaluates whether generated answers are supported by the retrieved evidence.
6. FastAPI exposes the application functionality.

## 8. Business Intelligence

The analytical warehouse supports business intelligence through:

- Tableau dashboards.
- Power BI dashboards.
- BigQuery analytical views.

These provide insights into episode summaries, entity mentions, topics, guests, and entity relationships.

## 9. Workflow Orchestration

Apache Airflow orchestrates the main dataset processing pipeline, RSS ingestion workflow, and semantic index refresh workflow.

The main dataset pipeline includes Bronze ingestion, Silver processing, entity extraction, relationship extraction, entity resolution, topic extraction, and BigQuery loading.

The RSS workflow handles feed ingestion, audio download, transcription, Silver integration, validation, and conditional semantic index refresh.

## 10. Application Layer

The application is built using FastAPI with HTML, CSS, and JavaScript-based interfaces.

It provides functionality for:

- Podcast and episode exploration.
- Analytics dashboards.
- Semantic transcript search.
- AI-assisted question answering.
- Knowledge graph exploration.
- Topic insights.
- Guest comparison.
- Pipeline monitoring.