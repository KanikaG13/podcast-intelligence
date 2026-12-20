-- ============================================================
-- QUERY 1: TOP ENTITIES BY TOTAL MENTIONS
-- ============================================================
-- Purpose:
-- Find the entities mentioned most frequently across all episodes.

SELECT
    e.entity_name,
    e.entity_type,
    SUM(f.mention_count) AS total_mentions
FROM
    `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions` f
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_entity` e
    ON f.entity_id = e.entity_id
GROUP BY
    e.entity_name,
    e.entity_type
ORDER BY
    total_mentions DESC
LIMIT 20;


-- ============================================================
-- QUERY 2: MOST MENTIONED PEOPLE
-- ============================================================
-- Purpose:
-- Find the most frequently mentioned PERSON entities.

SELECT
    e.entity_name,
    SUM(f.mention_count) AS total_mentions
FROM
    `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions` f
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_entity` e
    ON f.entity_id = e.entity_id
WHERE
    e.entity_type = 'PERSON'
GROUP BY
    e.entity_name
ORDER BY
    total_mentions DESC
LIMIT 20;


-- ============================================================
-- QUERY 3: MOST MENTIONED ORGANIZATIONS
-- ============================================================
-- Purpose:
-- Find the most frequently mentioned ORG entities.

SELECT
    e.entity_name,
    SUM(f.mention_count) AS total_mentions
FROM
    `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions` f
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_entity` e
    ON f.entity_id = e.entity_id
WHERE
    e.entity_type = 'ORG'
GROUP BY
    e.entity_name
ORDER BY
    total_mentions DESC
LIMIT 20;


-- ============================================================
-- QUERY 4: ENTITY TYPE DISTRIBUTION
-- ============================================================
-- Purpose:
-- Analyze the number of unique entities and total mentions
-- for each entity type.

SELECT
    e.entity_type,
    COUNT(DISTINCT e.entity_id) AS entity_count,
    COALESCE(SUM(f.mention_count), 0) AS total_mentions
FROM
    `podcast-intelligence-504908.podcast_intelligence.dim_entity` e
LEFT JOIN
    `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions` f
    ON e.entity_id = f.entity_id
GROUP BY
    e.entity_type
ORDER BY
    total_mentions DESC;


-- ============================================================
-- QUERY 5: ENTITY MENTIONS IN GUEST EPISODES
-- ============================================================
-- Purpose:
-- Identify which guest episodes contain the highest number
-- of total entity mentions.
--
-- Note:
-- This measures entity mentions in the guest's episode,
-- not mentions of the guest's name specifically.

SELECT
    ep.guest,
    COUNT(DISTINCT ep.episode_id) AS episode_count,
    SUM(f.mention_count) AS total_entity_mentions
FROM
    `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions` f
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_episode` ep
    ON f.episode_id = ep.episode_id
WHERE
    ep.guest IS NOT NULL
    AND TRIM(ep.guest) != ''
GROUP BY
    ep.guest
ORDER BY
    total_entity_mentions DESC
LIMIT 20;


-- ============================================================
-- QUERY 6: MOST CONNECTED ENTITIES
-- ============================================================
-- Purpose:
-- Find entities with the strongest overall network connectivity.
--
-- An entity can appear as either entity_1 or entity_2.
-- Therefore both sides of every relationship are counted.

WITH entity_connections AS (

    SELECT
        entity_1_id AS entity_id,
        co_occurrence_count
    FROM
        `podcast-intelligence-504908.podcast_intelligence.fact_entity_relationships`

    UNION ALL

    SELECT
        entity_2_id AS entity_id,
        co_occurrence_count
    FROM
        `podcast-intelligence-504908.podcast_intelligence.fact_entity_relationships`
)

SELECT
    e.entity_name,
    e.entity_type,
    SUM(ec.co_occurrence_count) AS connection_strength,
    COUNT(*) AS relationship_count
FROM
    entity_connections ec
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_entity` e
    ON ec.entity_id = e.entity_id
GROUP BY
    e.entity_name,
    e.entity_type
ORDER BY
    connection_strength DESC
LIMIT 20;


-- ============================================================
-- QUERY 7: STRONGEST ENTITY RELATIONSHIPS
-- ============================================================
-- Purpose:
-- Find the entity pairs that co-occurred in the highest
-- number of episodes.

SELECT
    e1.entity_name AS entity_1,
    e1.entity_type AS entity_1_type,
    e2.entity_name AS entity_2,
    e2.entity_type AS entity_2_type,
    f.co_occurrence_count
FROM
    `podcast-intelligence-504908.podcast_intelligence.fact_entity_relationships` f
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_entity` e1
    ON f.entity_1_id = e1.entity_id
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_entity` e2
    ON f.entity_2_id = e2.entity_id
ORDER BY
    f.co_occurrence_count DESC
LIMIT 50;


-- ============================================================
-- QUERY 8: ENTITY MENTIONS BY EPISODE
-- ============================================================
-- Purpose:
-- Find episodes containing the highest total number of
-- entity mentions.

SELECT
    ep.episode_id,
    ep.title,
    ep.guest,
    COUNT(DISTINCT f.entity_id) AS unique_entities,
    SUM(f.mention_count) AS total_mentions
FROM
    `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions` f
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_episode` ep
    ON f.episode_id = ep.episode_id
GROUP BY
    ep.episode_id,
    ep.title,
    ep.guest
ORDER BY
    total_mentions DESC
LIMIT 20;


-- ============================================================
-- QUERY 9: TOP TOPICS
-- ============================================================
-- Purpose:
-- Find topics that appear across the largest number of episodes.

SELECT
    topic,
    COUNT(DISTINCT episode_id) AS episode_count,
    AVG(score) AS avg_score
FROM
    `podcast-intelligence-504908.podcast_intelligence.dim_topic`
GROUP BY
    topic
ORDER BY
    episode_count DESC,
    avg_score DESC
LIMIT 30;


-- ============================================================
-- QUERY 10: TOPICS FOR A SPECIFIC EPISODE
-- ============================================================
-- Purpose:
-- Display the extracted topics and scores for one episode.
--
-- Change episode_id = 1 to analyze another episode.

SELECT
    ep.episode_id,
    ep.title,
    ep.guest,
    t.topic,
    t.score
FROM
    `podcast-intelligence-504908.podcast_intelligence.dim_topic` t
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_episode` ep
    ON t.episode_id = ep.episode_id
WHERE
    ep.episode_id = 1
ORDER BY
    t.score DESC;


-- ============================================================
-- QUERY 11: EPISODE ENTITY NETWORK
-- ============================================================
-- Purpose:
-- Build entity relationships at the episode level.
--
-- IMPORTANT:
-- fact_entity_relationships contains GLOBAL relationship counts
-- and does not contain episode_id.
--
-- Therefore, episode-specific relationships must be calculated
-- directly from fact_episode_mentions.
--
-- Each pair represents entities mentioned in the same episode.

SELECT
    ep.episode_id,
    ep.title,
    ep.guest,
    e1.entity_name AS entity_1,
    e1.entity_type AS entity_1_type,
    e2.entity_name AS entity_2,
    e2.entity_type AS entity_2_type,
    COUNT(*) AS episode_co_occurrence
FROM
    `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions` m1
JOIN
    `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions` m2
    ON m1.episode_id = m2.episode_id
    AND m1.entity_id < m2.entity_id
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_episode` ep
    ON m1.episode_id = ep.episode_id
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_entity` e1
    ON m1.entity_id = e1.entity_id
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_entity` e2
    ON m2.entity_id = e2.entity_id
GROUP BY
    ep.episode_id,
    ep.title,
    ep.guest,
    e1.entity_name,
    e1.entity_type,
    e2.entity_name,
    e2.entity_type
ORDER BY
    episode_co_occurrence DESC
LIMIT 50;


-- ============================================================
-- QUERY 12: ENTITY COVERAGE
-- ============================================================
-- Purpose:
-- Find entities that appear across the largest number of
-- different episodes.

SELECT
    e.entity_name,
    e.entity_type,
    COUNT(DISTINCT f.episode_id) AS episodes_mentioned,
    SUM(f.mention_count) AS total_mentions
FROM
    `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions` f
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_entity` e
    ON f.entity_id = e.entity_id
GROUP BY
    e.entity_name,
    e.entity_type
ORDER BY
    episodes_mentioned DESC,
    total_mentions DESC
LIMIT 20;


-- ============================================================
-- QUERY 13: EPISODE ENTITY DIVERSITY
-- ============================================================
-- Purpose:
-- Find episodes containing the largest number of unique entities.

SELECT
    ep.episode_id,
    ep.title,
    ep.guest,
    COUNT(DISTINCT f.entity_id) AS unique_entities,
    SUM(f.mention_count) AS total_mentions
FROM
    `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions` f
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_episode` ep
    ON f.episode_id = ep.episode_id
GROUP BY
    ep.episode_id,
    ep.title,
    ep.guest
ORDER BY
    unique_entities DESC,
    total_mentions DESC
LIMIT 20;


-- ============================================================
-- QUERY 14: GUEST ENTITY PROFILE
-- ============================================================
-- Purpose:
-- Analyze which entities are most frequently mentioned
-- in episodes featuring each guest.

SELECT
    ep.guest,
    e.entity_name,
    e.entity_type,
    SUM(f.mention_count) AS mentions
FROM
    `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions` f
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_episode` ep
    ON f.episode_id = ep.episode_id
JOIN
    `podcast-intelligence-504908.podcast_intelligence.dim_entity` e
    ON f.entity_id = e.entity_id
WHERE
    ep.guest IS NOT NULL
    AND TRIM(ep.guest) != ''
GROUP BY
    ep.guest,
    e.entity_name,
    e.entity_type
ORDER BY
    ep.guest,
    mentions DESC;


-- ============================================================
-- QUERY 15: GLOBAL PODCAST INTELLIGENCE KPIs
-- ============================================================
-- Purpose:
-- Provide a high-level summary of the entire analytical warehouse.

SELECT
    (
        SELECT COUNT(*)
        FROM `podcast-intelligence-504908.podcast_intelligence.dim_podcast`
    ) AS podcasts,

    (
        SELECT COUNT(*)
        FROM `podcast-intelligence-504908.podcast_intelligence.dim_episode`
    ) AS episodes,

    (
        SELECT COUNT(*)
        FROM `podcast-intelligence-504908.podcast_intelligence.dim_entity`
    ) AS entities,

    (
        SELECT COUNT(*)
        FROM `podcast-intelligence-504908.podcast_intelligence.dim_topic`
    ) AS topic_records,

    (
        SELECT COUNT(*)
        FROM `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions`
    ) AS entity_mentions,

    (
        SELECT COUNT(*)
        FROM `podcast-intelligence-504908.podcast_intelligence.fact_entity_relationships`
    ) AS relationships;