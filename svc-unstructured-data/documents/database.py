import os

from pymongo import MongoClient

# Create the MongoDB client using the connection URL defined in the environment variables.
client = MongoClient(
    os.getenv('MONGODB_URL'),
    uuidRepresentation='standard',
    serverSelectionTimeoutMS=3000
)

# Get the database defined in the MongoDB connection URL.
database = client.get_database()

# Collections used by the unstructured data service.
# Each collection stores documents with flexible internal structures.
ai_recommendations_collection = database['ai_recommendations']
ml_results_collection = database['ml_results']
logs_collection = database['logs']

# Dedicated collection for append-only activity history documents.
activity_history_collection = database['activity_history']

def ensure_ai_processing_indexes():
    """
    Ensure unique indexes exist for AI processing requests.

    Preserve compatibility with legacy documents that do not contain
    processing request identifiers.
    """

    partial_filter = {
        "request_id": {"$type": "string"},
        "user_id": {"$exists": True}
    }

    ai_recommendations_collection.create_index(
        [("request_id", 1), ("user_id", 1)],
        unique=True,
        name="unique_ai_request_user",
        partialFilterExpression=partial_filter
    )

    ml_results_collection.create_index(
        [("request_id", 1), ("user_id", 1)],
        unique=True,
        name="unique_ml_request_user",
        partialFilterExpression=partial_filter
    )
