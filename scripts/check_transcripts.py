from pyspark.sql import SparkSession

spark = (
    SparkSession.builder
    .appName("CheckTranscripts")
    .getOrCreate()
)

episodes = spark.read.parquet(
    "data/silver/episodes"
)

episodes.select(
    "episode_id",
    "title",
    "full_transcript"
).show(3, truncate=False)

spark.stop()