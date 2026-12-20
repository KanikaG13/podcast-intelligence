import os
import pandas as pd
from pymongo import MongoClient

# ==========================================
# MongoDB Connection
# ==========================================

MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb://localhost:27017/"
)

client = MongoClient(MONGO_URI)

db = client["podcast_intelligence"]

print("Connected to MongoDB")

# ==========================================
# Clear Existing Collections
# ==========================================

collections = [
    "podcasts",
    "episodes",
    "entities",
    "topics",
    "relationships"
]

for collection in collections:
    db[collection].delete_many({})

print("Old Collections Cleared")

# ==========================================
# Load Podcasts
# ==========================================

print("\nLoading Podcasts...")

podcasts = pd.read_parquet(
    "data/silver/podcasts"
)

db.podcasts.insert_many(
    podcasts.to_dict("records")
)

print(
    f"Inserted Podcasts: {len(podcasts)}"
)

# ==========================================
# Load Episodes
# ==========================================

print("\nLoading Episodes...")

episodes = pd.read_parquet(
    "data/silver/episodes"
)

# Keep only required columns
episodes = episodes[
    [
        "episode_id",
        "podcast_id",
        "title",
        "guest"
    ]
]

episodes = episodes.fillna("")

db.episodes.insert_many(
    episodes.to_dict("records")
)

print(
    f"Inserted Episodes: {len(episodes)}"
)

# ==========================================
# Load Entities
# ==========================================

print("\nLoading Entities...")

entities = pd.read_parquet(
    "data/gold/entities/entities.parquet"
)

db.entities.insert_many(
    entities.to_dict("records")
)

print(
    f"Inserted Entities: {len(entities)}"
)

# ==========================================
# Load Topics
# ==========================================

print("\nLoading Topics...")

topics = pd.read_parquet(
    "data/gold/topics/topics.parquet"
)

db.topics.insert_many(
    topics.to_dict("records")
)

print(
    f"Inserted Topics: {len(topics)}"
)

# ==========================================
# Load Relationships
# ==========================================

print("\nLoading Relationships...")

relationships = pd.read_parquet(
    "data/gold/entity_relationships/entity_relationships.parquet"
)

db.relationships.insert_many(
    relationships.to_dict("records")
)

print(
    f"Inserted Relationships: {len(relationships)}"
)

# ==========================================
# Create Indexes
# ==========================================

print("\nCreating Indexes...")

db.entities.create_index(
    "entity_name"
)

db.episodes.create_index(
    "episode_id"
)

db.relationships.create_index(
    [
        ("entity_1", 1),
        ("entity_2", 1)
    ]
)

print("Indexes Created")

# ==========================================
# Final Counts
# ==========================================

print("\nMongoDB Load Complete")

print(
    "Podcasts:",
    db.podcasts.count_documents({})
)

print(
    "Episodes:",
    db.episodes.count_documents({})
)

print(
    "Entities:",
    db.entities.count_documents({})
)

print(
    "Topics:",
    db.topics.count_documents({})
)

print(
    "Relationships:",
    db.relationships.count_documents({})
)