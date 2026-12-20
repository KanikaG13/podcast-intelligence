# BigQuery Warehouse Design

## 1. Overview

The Podcast Intelligence platform uses Google BigQuery as its analytical data warehouse. Processed podcast, episode, entity, topic, mention, and relationship data is loaded from the Gold layer for analytical queries and business intelligence reporting.

## 2. Project Configuration

| Property | Value |
|---|---|
| Google Cloud Project | `podcast-intelligence-504908` |
| Dataset | `podcast_intelligence` |
| Loading Script | `scripts/load_to_bigquery.py` |
| Table Definition | `sql/create_tables.sql` |
| BI View Definitions | `sql/bi_views.sql` |

The project ID and dataset ID are currently hardcoded in the Python loading script.

## 3. Warehouse Tables

### Dimension Tables

| Table | Columns | Purpose |
|---|---|---|
| `dim_podcast` | podcast_id, podcast_name, host | Stores podcast information |
| `dim_episode` | episode_id, podcast_id, title, guest | Stores episode details |
| `dim_entity` | entity_id, entity_name, entity_type | Stores extracted entities |
| `dim_topic` | topic_id, episode_id, topic, score | Stores episode-level topics |

### Fact Tables

| Table | Columns | Purpose |
|---|---|---|
| `fact_episode_mentions` | episode_id, entity_id, mention_count | Stores entity mention counts per episode |
| `fact_entity_relationships` | entity_1_id, entity_2_id, co_occurrence_count | Stores entity co-occurrence relationships |

## 4. Data Loading Strategy

The Python script `scripts/load_to_bigquery.py` prepares the processed data and loads the six warehouse tables.

The loader uses the BigQuery `WRITE_TRUNCATE` write disposition. Therefore, each load replaces the existing contents of its target table instead of appending new records.

## 5. BI-Ready Views

The SQL file `sql/bi_views.sql` defines five analytical views:

| View | Analytical Purpose |
|---|---|
| `bi_episode_overview` | Episode-level summary of guests, entities, mentions, and topics |
| `bi_entity_mentions` | Entity mention totals and episode coverage |
| `bi_topic_analysis` | Topic scores associated with episodes and guests |
| `bi_entity_network` | Entity relationships and co-occurrence counts |
| `bi_guest_entity_analysis` | Entity mentions associated with individual guests and episodes |

These views are intended to provide simplified analytical datasets for business intelligence reporting.

## 6. Implementation Notes

- The base table definitions are maintained in `sql/create_tables.sql`.
- The dimension and fact data loading logic is implemented in `scripts/load_to_bigquery.py`.
- `sql/load_dimensions.sql` and `sql/load_facts.sql` are currently empty.
- The current BI view definitions reference `fact_episode_mentions_optimized` and `fact_entity_relationships_optimized`.
- The Python loader and `create_tables.sql` define `fact_episode_mentions` and `fact_entity_relationships` without the `_optimized` suffix.
- The optimized table definitions or creation steps were not found in the inspected project SQL and Python files. The BI view references therefore need to be reconciled before those views can be considered executable.
