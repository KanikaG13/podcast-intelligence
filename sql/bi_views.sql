-- ============================================================
-- BI-READY VIEWS
-- Podcast Intelligence & Transcript Graph Engine
-- ============================================================

-- ============================================================
-- 1. EPISODE OVERVIEW
-- Grain: 1 row per episode
-- ============================================================

CREATE OR REPLACE VIEW
`podcast-intelligence-504908.podcast_intelligence.bi_episode_overview`
AS

WITH episode_summary AS (
    SELECT
        episode_id,
        ANY_VALUE(podcast_id) AS podcast_id,
        ANY_VALUE(title) AS title,
        STRING_AGG(DISTINCT guest, ', ' ORDER BY guest) AS guests
    FROM
        `podcast-intelligence-504908.podcast_intelligence.dim_episode`
    GROUP BY
        episode_id
),

mention_summary AS (
    SELECT
        episode_id,
        COUNT(DISTINCT entity_id) AS unique_entities,
        SUM(mention_count) AS total_entity_mentions
    FROM
        `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions_optimized`
    GROUP BY
        episode_id
),

topic_summary AS (
    SELECT
        episode_id,
        COUNT(DISTINCT topic) AS topic_count
    FROM
        `podcast-intelligence-504908.podcast_intelligence.dim_topic`
    GROUP BY
        episode_id
)

SELECT
    e.episode_id,
    e.podcast_id,
    p.podcast_name,
    p.host,
    e.title,
    e.guests,
    COALESCE(m.unique_entities, 0) AS unique_entities,
    COALESCE(m.total_entity_mentions, 0) AS total_entity_mentions,
    COALESCE(t.topic_count, 0) AS topic_count

FROM episode_summary e

LEFT JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_podcast` p
    ON e.podcast_id = p.podcast_id

LEFT JOIN mention_summary m
    ON e.episode_id = m.episode_id

LEFT JOIN topic_summary t
    ON e.episode_id = t.episode_id;


-- ============================================================
-- 2. ENTITY MENTIONS
-- ============================================================

CREATE OR REPLACE VIEW
`podcast-intelligence-504908.podcast_intelligence.bi_entity_mentions`
AS
SELECT
    e.entity_id,
    e.entity_name,
    e.entity_type,
    SUM(m.mention_count) AS total_mentions,
    COUNT(DISTINCT m.episode_id) AS episodes_mentioned
FROM
    `podcast-intelligence-504908.podcast_intelligence.dim_entity` e
JOIN
    `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions_optimized` m
    ON e.entity_id = m.entity_id
GROUP BY
    e.entity_id,
    e.entity_name,
    e.entity_type;


-- ============================================================
-- 3. TOPIC ANALYSIS
-- Grain: 1 row per episode + topic
-- ============================================================

CREATE OR REPLACE VIEW
`podcast-intelligence-504908.podcast_intelligence.bi_topic_analysis`
AS
SELECT
    t.episode_id,
    e.title,
    e.guests,
    t.topic,
    t.score
FROM
    `podcast-intelligence-504908.podcast_intelligence.dim_topic` t

JOIN (
    SELECT
        episode_id,
        ANY_VALUE(title) AS title,
        STRING_AGG(DISTINCT guest, ', ' ORDER BY guest) AS guests
    FROM
        `podcast-intelligence-504908.podcast_intelligence.dim_episode`
    GROUP BY
        episode_id
) e
    ON t.episode_id = e.episode_id;


-- ============================================================
-- 4. ENTITY NETWORK
-- ============================================================

CREATE OR REPLACE VIEW
`podcast-intelligence-504908.podcast_intelligence.bi_entity_network`
AS
SELECT
    r.entity_1_id,
    e1.entity_name AS entity_1,
    e1.entity_type AS entity_1_type,

    r.entity_2_id,
    e2.entity_name AS entity_2,
    e2.entity_type AS entity_2_type,

    r.co_occurrence_count
FROM
    `podcast-intelligence-504908.podcast_intelligence.fact_entity_relationships_optimized` r
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_entity` e1
    ON r.entity_1_id = e1.entity_id
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_entity` e2
    ON r.entity_2_id = e2.entity_id;


-- ============================================================
-- 5. GUEST ENTITY ANALYSIS
-- Grain: 1 row per episode + guest + entity
-- ============================================================

CREATE OR REPLACE VIEW
`podcast-intelligence-504908.podcast_intelligence.bi_guest_entity_analysis`
AS
SELECT
    e.episode_id,
    e.title,
    e.guest,
    m.entity_id,
    de.entity_name,
    de.entity_type,
    m.mention_count
FROM
    `podcast-intelligence-504908.podcast_intelligence.dim_episode` e

JOIN
    `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions_optimized` m
    ON e.episode_id = m.episode_id

JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_entity` de
    ON m.entity_id = de.entity_id

WHERE
    e.guest IS NOT NULL
    AND TRIM(e.guest) != '';