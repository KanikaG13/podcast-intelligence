import os
from pymongo import MongoClient
from pprint import pprint

MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb://localhost:27017/"
)

client = MongoClient(MONGO_URI)
db = client["podcast_intelligence"]