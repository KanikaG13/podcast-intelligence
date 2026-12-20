from pymongo import MongoClient
import os

# ==========================================
# MongoDB Connection
# ==========================================

MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb://localhost:27017/"
)

client = MongoClient(MONGO_URI)

db = client["podcast_intelligence"]

# ==========================================
# Validation
# ==========================================

print("\n=================================")
print("MONGODB VALIDATION")
print("=================================")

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

print("\n=================================")
print("VALIDATION COMPLETE")
print("=================================")