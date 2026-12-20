
import os
import pandas as pd
import spacy
from pyspark.sql import SparkSession
from sklearn.feature_extraction.text import TfidfVectorizer

# ============================================================
# Paths and Configuration
# ============================================================

SILVER_PATH = "data/silver/episodes"
CUSTOM_STOPWORDS_PATH = "config/custom_stopwords.txt"
OUTPUT_PATH = "data/gold/topics/topics.parquet"

TOP_N = 10
EXPECTED_EPISODES = 321

# ============================================================
# Main Pipeline
# ============================================================

spark = None

try:
    print("=" * 50)
    print("PODCAST TOPIC EXTRACTION")
    print("=" * 50)

    # --------------------------------------------------------
    # Load Custom Stopwords
    # --------------------------------------------------------

    with open(CUSTOM_STOPWORDS_PATH, "r", encoding="utf-8") as f:
        custom_stopwords = {
            word.strip().lower()
            for word in f
            if word.strip()
        }

    # --------------------------------------------------------
    # Load spaCy
    # --------------------------------------------------------

    print("\nLoading spaCy model...")

    nlp = spacy.load(
        "en_core_web_sm",
        disable=["ner", "parser", "textcat"]
    )

    print("spaCy model loaded successfully.")

    # --------------------------------------------------------
    # Spark Session
    # --------------------------------------------------------

    spark = (
        SparkSession.builder
        .appName("PodcastTopicExtraction")
        .getOrCreate()
    )

    # --------------------------------------------------------
    # Read Silver Episodes
    # --------------------------------------------------------

    print("\nReading Silver episodes...")

    episodes = spark.read.parquet(SILVER_PATH)

    episodes_pd = episodes.select(
        "episode_id",
        "title",
        "full_transcript"
    ).orderBy("episode_id").toPandas()

    episode_count = len(episodes_pd)

    print(f"Episodes loaded: {episode_count}")

    if episode_count != EXPECTED_EPISODES:
        raise ValueError(
            f"Expected {EXPECTED_EPISODES} episodes, "
            f"but found {episode_count}."
        )

    if episodes_pd["episode_id"].isna().any():
        raise ValueError("Null episode IDs found.")

    if episodes_pd["episode_id"].duplicated().any():
        raise ValueError("Duplicate episode IDs found.")

    if episodes_pd["title"].isna().any():
        raise ValueError("Null episode titles found.")

    episodes_pd["full_transcript"] = (
        episodes_pd["full_transcript"]
        .fillna("")
        .astype(str)
    )

    # --------------------------------------------------------
    # Stopwords
    # --------------------------------------------------------

    stop_words = {
        "the", "a", "an", "and", "or", "but", "if",
        "then", "than", "is", "are", "was", "were",
        "be", "been", "being", "of", "to", "for",
        "in", "on", "at", "with", "as", "by",
        "this", "that", "these", "those",
        "it", "its", "he", "she", "they", "them",
        "we", "you", "i", "me", "my", "our",
        "your", "their", "his", "her",
        "from", "about", "into", "through",
        "after", "before", "during",
        "have", "has", "had",
        "do", "does", "did",
        "will", "would", "could", "should",
        "can", "may", "might",
        "not", "no", "yes",
        "just", "really", "very",
        "like", "know", "think",
        "one", "two", "three",
        "also", "get", "got",
        "going", "go", "come",
        "well", "right", "yeah"
    }

    stop_words.update(custom_stopwords)

    # --------------------------------------------------------
    # spaCy Preprocessing
    # --------------------------------------------------------

    print("\nPreprocessing transcripts with spaCy...")

    episode_tokens = []

    transcripts = episodes_pd["full_transcript"].tolist()

    for index, doc in enumerate(
        nlp.pipe(transcripts, batch_size=4),
        start=1
    ):
        if index == 1 or index % 10 == 0:
            print(f"Processing {index}/{episode_count}")

        tokens = []

        for token in doc:

            if token.is_space or token.is_punct:
                continue

            if token.is_stop or not token.is_alpha:
                continue

            if len(token.text) < 3:
                continue

            if token.pos_ not in {"NOUN", "PROPN", "ADJ"}:
                continue

            lemma = token.lemma_.lower().strip()

            if len(lemma) < 3:
                continue

            if lemma in stop_words:
                continue

            tokens.append(lemma)

        episode_tokens.append(" ".join(tokens))

    nonempty_documents = sum(
        bool(document.strip())
        for document in episode_tokens
    )

    print(f"Non-empty processed transcripts: {nonempty_documents}")

    if nonempty_documents < 2:
        raise ValueError(
            "Not enough non-empty transcripts for TF-IDF."
        )

    # --------------------------------------------------------
    # TF-IDF
    # --------------------------------------------------------

    print("\nCalculating TF-IDF...")

    vectorizer = TfidfVectorizer(
        lowercase=False,
        token_pattern=r"(?u)\b\w+\b",
        min_df=2,
        max_df=0.90,
        sublinear_tf=True
    )

    tfidf_matrix = vectorizer.fit_transform(episode_tokens)

    feature_names = vectorizer.get_feature_names_out()

    print(f"TF-IDF Matrix Shape: {tfidf_matrix.shape}")
    print(f"Vocabulary Size: {len(feature_names)}")

    if len(feature_names) == 0:
        raise ValueError("TF-IDF vocabulary is empty.")

    # --------------------------------------------------------
    # Extract Topics
    # --------------------------------------------------------

    print("\nExtracting top topics per episode...")

    topic_rows = []

    for index, row in episodes_pd.iterrows():

        episode_id = int(row["episode_id"])
        title = row["title"]

        row_vector = tfidf_matrix[index]
        scores = row_vector.toarray().flatten()

        if scores.sum() == 0:
            continue

        top_indices = scores.argsort()[-TOP_N:][::-1]

        seen_topics = set()

        for topic_index in top_indices:

            score = float(scores[topic_index])

            if score <= 0:
                continue

            topic = feature_names[topic_index]

            if topic in seen_topics:
                continue

            seen_topics.add(topic)

            topic_rows.append({
                "episode_id": episode_id,
                "title": title,
                "topic": topic,
                "score": round(score, 6)
            })

            if len(seen_topics) >= TOP_N:
                break

    # --------------------------------------------------------
    # Build Topics DataFrame
    # --------------------------------------------------------

    topics_df = pd.DataFrame(
        topic_rows,
        columns=[
            "episode_id",
            "title",
            "topic",
            "score"
        ]
    )

    # --------------------------------------------------------
    # Validate Before Writing
    # --------------------------------------------------------

    print("\nValidating topic records...")

    if topics_df.empty:
        raise ValueError("Topic extraction produced no records.")

    if topics_df.isna().any().any():
        raise ValueError("Null values found in topic records.")

    if (topics_df["topic"].str.strip() == "").any():
        raise ValueError("Empty topic names found.")

    if (topics_df["score"] <= 0).any():
        raise ValueError("Non-positive TF-IDF scores found.")

    if topics_df.duplicated(
        ["episode_id", "topic"]
    ).any():
        raise ValueError("Duplicate episode-topic pairs found.")

    valid_episode_ids = set(episodes_pd["episode_id"].astype(int))

    topic_episode_ids = set(topics_df["episode_id"])

    if not topic_episode_ids.issubset(valid_episode_ids):
        raise ValueError("Topics reference unknown episodes.")

    topics_per_episode = topics_df.groupby("episode_id").size()

    if (topics_per_episode > TOP_N).any():
        raise ValueError("An episode has more than 10 topics.")

    print("Topic validation passed.")

    # --------------------------------------------------------
    # Save Gold Topics
    # --------------------------------------------------------

    os.makedirs(
        os.path.dirname(OUTPUT_PATH),
        exist_ok=True
    )

    print("\nSaving Gold topics...")

    topics_df.to_parquet(
        OUTPUT_PATH,
        index=False
    )

    # --------------------------------------------------------
    # Read-Back Validation
    # --------------------------------------------------------

    saved_topics = pd.read_parquet(OUTPUT_PATH)

    if len(saved_topics) != len(topics_df):
        raise ValueError("Saved topic record count mismatch.")

    if saved_topics.duplicated(
        ["episode_id", "topic"]
    ).any():
        raise ValueError("Duplicate topics found after saving.")

    print("\n" + "=" * 50)
    print("TOPIC EXTRACTION COMPLETE")
    print("=" * 50)

    print(f"Episodes processed: {episode_count}")
    print(f"Episodes with topics: {saved_topics['episode_id'].nunique()}")
    print(f"Total topic records: {len(saved_topics)}")
    print(f"Unique topics: {saved_topics['topic'].nunique()}")

    print("\nSample topics:")
    print(saved_topics.head(20).to_string(index=False))

    print("\nGold topic dataset saved and verified successfully.")

finally:
    if spark is not None:
        spark.stop()
        print("\nSpark session stopped.")
