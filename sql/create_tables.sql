CREATE TABLE IF NOT EXISTS
`podcast-intelligence-504908.podcast_intelligence.dim_podcast`
(
    podcast_id INT64,
    podcast_name STRING,
    host STRING
);

CREATE TABLE IF NOT EXISTS
`podcast-intelligence-504908.podcast_intelligence.dim_episode`
(
    episode_id INT64,
    podcast_id INT64,
    title STRING,
    guest STRING
);

CREATE TABLE IF NOT EXISTS
`podcast-intelligence-504908.podcast_intelligence.dim_entity`
(
    entity_id INT64,
    entity_name STRING,
    entity_type STRING
);

CREATE TABLE IF NOT EXISTS
`podcast-intelligence-504908.podcast_intelligence.dim_topic`
(
    topic_id INT64,
    episode_id INT64,
    topic STRING,
    score FLOAT64
);

CREATE TABLE IF NOT EXISTS
`podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions`
(
    episode_id INT64,
    entity_id INT64,
    mention_count INT64
);

CREATE TABLE IF NOT EXISTS
`podcast-intelligence-504908.podcast_intelligence.fact_entity_relationships`
(
    entity_1_id INT64,
    entity_2_id INT64,
    co_occurrence_count INT64
);
