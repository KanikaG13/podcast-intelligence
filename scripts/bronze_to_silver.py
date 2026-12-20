from pyspark.sql import SparkSession
from pyspark.sql import Row
from pyspark.sql.functions import (
    row_number,
    collect_list,
    concat_ws,
    lit
)
from pyspark.sql.window import Window
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

BRONZE_PATH = (
    BASE_DIR / "data/bronze/transcript_segments/"
    "bronze_transcript_segments.parquet"
)

PODCASTS_PATH = BASE_DIR / "data/silver/podcasts"
EPISODES_PATH = BASE_DIR / "data/silver/episodes"
SEGMENTS_PATH = BASE_DIR / "data/silver/transcript_segments"

# ======================================
# Create Spark Session
# ======================================

spark = (
    SparkSession.builder
    .appName("PodcastSilverLayer")
    .getOrCreate()
)

print("Spark Session Started")


# ======================================
# Read Bronze Layer
# ======================================

bronze_df = spark.read.parquet(str(BRONZE_PATH))

print("\nBronze Record Count:")
print(bronze_df.count())

bronze_df.printSchema()


# ======================================
# Create Podcasts Table
# ======================================

podcasts = spark.createDataFrame([
    Row(
        podcast_id=1,
        podcast_name="Lex Fridman Podcast",
        host="Lex Fridman"
    )
])

podcasts.write.mode("overwrite").parquet(str(PODCASTS_PATH))

print("\nPodcast Table Created")
podcasts.show(truncate=False)


# ======================================
# Create Episodes Table
# ======================================

episodes = (
    bronze_df
    .select("title", "guest")
    .filter("title IS NOT NULL")
    .distinct()
)

window_spec = Window.orderBy("title", "guest")

episodes = episodes.withColumn(
    "episode_id",
    row_number().over(window_spec)
)

episodes = episodes.withColumn(
    "podcast_id",
    lit(1)
)

print("\nEpisode Count:")
print(episodes.count())

episodes.show(10, truncate=False)


# ======================================
# Create Full Transcripts
# ======================================

full_transcripts = (
    bronze_df
    .groupBy("title", "guest")
    .agg(
        concat_ws(
            " ",
            collect_list("text")
        ).alias("full_transcript")
    )
)

print("\nFull Transcript Table Created")


# ======================================
# Join Episodes + Full Transcript
# ======================================

episodes = episodes.join(
    full_transcripts,
    on=["title", "guest"],
    how="left"
)

episodes = episodes.select(
    "episode_id",
    "podcast_id",
    "title",
    "guest",
    "full_transcript"
)

episodes.write.mode("overwrite").parquet(str(EPISODES_PATH))

print("\nEpisodes Table Saved")


# ======================================
# Create Transcript Segments
# ======================================

segments = bronze_df.join(
    episodes.select(
        "episode_id",
        "title",
        "guest"
    ),
    on=["title", "guest"],
    how="left"
)

segments = segments.select(
    "episode_id",
    "start",
    "end",
    "text"
)

segments.write.mode("overwrite").parquet(str(SEGMENTS_PATH))

print("\nTranscript Segments Table Saved")


# ======================================
# Final Counts
# ======================================

print("\n========== SILVER LAYER SUMMARY ==========")

print("Podcasts:")
print(podcasts.count())

print("\nEpisodes:")
print(episodes.count())

print("\nTranscript Segments:")
print(segments.count())

print("\nSilver Layer Created Successfully")

spark.stop()