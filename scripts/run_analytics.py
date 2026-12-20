from google.cloud import bigquery

PROJECT_ID = "podcast-intelligence-504908"

client = bigquery.Client(project=PROJECT_ID)

queries = {
    "Query 1 - Top Entities": """
        SELECT
            e.entity_name,
            e.entity_type,
            SUM(f.mention_count) AS total_mentions
        FROM
            `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions` f
        JOIN
            `podcast-intelligence-504908.podcast_intelligence.dim_entity` e
        ON
            f.entity_id = e.entity_id
        GROUP BY
            e.entity_name,
            e.entity_type
        ORDER BY
            total_mentions DESC
        LIMIT 20
    """,

    "Query 6 - Most Discussed Topics": """
        SELECT
            topic,
            COUNT(*) AS topic_occurrences,
            COUNT(DISTINCT episode_id) AS episodes_discussed,
            AVG(score) AS average_score
        FROM
            `podcast-intelligence-504908.podcast_intelligence.dim_topic`
        GROUP BY
            topic
        ORDER BY
            episodes_discussed DESC,
            average_score DESC
        LIMIT 20
    """,

    "Query 15 - Overall Summary": """
        SELECT
            (SELECT COUNT(*)
             FROM `podcast-intelligence-504908.podcast_intelligence.dim_podcast`)
             AS podcasts,

            (SELECT COUNT(*)
             FROM `podcast-intelligence-504908.podcast_intelligence.dim_episode`)
             AS episodes,

            (SELECT COUNT(*)
             FROM `podcast-intelligence-504908.podcast_intelligence.dim_entity`)
             AS unique_entities,

            (SELECT COUNT(*)
             FROM `podcast-intelligence-504908.podcast_intelligence.dim_topic`)
             AS topic_records,

            (SELECT COUNT(*)
             FROM `podcast-intelligence-504908.podcast_intelligence.fact_episode_mentions`)
             AS episode_mentions,

            (SELECT COUNT(*)
             FROM `podcast-intelligence-504908.podcast_intelligence.fact_entity_relationships`)
             AS entity_relationships
    """
}

print("=" * 70)
print("BIGQUERY ANALYTICAL SQL")
print("=" * 70)

for name, query in queries.items():

    print(f"\n{name}")
    print("-" * 70)

    result = client.query(query).result()

    rows = list(result)

    for row in rows:
        print(dict(row))
