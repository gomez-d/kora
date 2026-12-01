import os

from unittest import skipUnless
from unittest.mock import patch
from uuid import UUID, uuid4

from bson import ObjectId
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

from django.test import override_settings
from rest_framework import status
from rest_framework.test import APISimpleTestCase

from documents.database import ensure_ai_processing_indexes

@skipUnless(
    os.getenv("RUN_MONGODB_INTEGRATION_TESTS") == "1",
    "MongoDB integration tests are explicitly disabled."
)
@override_settings(
    UNSTRUCTURED_DATA_SERVICE_TOKEN="test-internal-token"
)
class AIMongoDBIntegrationTests(APISimpleTestCase):
    """
    Verify AI document persistence and retrieval using a real MongoDB
    instance isolated from the application's existing data.
    """

    def setUp(self):
        # Require an explicit MongoDB connection for integration testing.
        mongodb_url = os.getenv("TEST_MONGODB_URL")

        if not mongodb_url:
            self.fail("TEST_MONGODB_URL must be configured.")

        # Initialize a real MongoDB connection with standard UUID encoding.
        self.mongo_client = MongoClient(
            mongodb_url,
            uuidRepresentation="standard",
            serverSelectionTimeoutMS=3000
        )

        self.addCleanup(self.mongo_client.close)

        # Verify that MongoDB is available before running the tests.
        self.mongo_client.admin.command("ping")

        # Generate an isolated database for each integration test.
        self.database_name = f"kora_test_{uuid4().hex}"
        self.database = self.mongo_client[self.database_name]

        # Remove only the temporary database when the test finishes.
        self.addCleanup(
            self.mongo_client.drop_database,
            self.database_name
        )

        self.ai_collection = self.database["ai_recommendations"]
        self.ml_collection = self.database["ml_results"]

        # Initialize production indexes in the isolated test collections.
        with patch(
            "documents.database.ai_recommendations_collection",
            self.ai_collection
        ), patch(
            "documents.database.ml_results_collection",
            self.ml_collection
        ):
            ensure_ai_processing_indexes()

        # Redirect service operations to the isolated real collections.
        self.patches = [
            patch(
                "documents.views.ai_recommendations_collection",
                self.ai_collection
            ),
            patch(
                "documents.views.ml_results_collection",
                self.ml_collection
            ),
            patch.dict(
                "documents.views.COLLECTIONS",
                {
                    "ai_recommendations": self.ai_collection,
                    "ml_results": self.ml_collection
                }
            )
        ]

        for active_patch in self.patches:
            active_patch.start()
            self.addCleanup(active_patch.stop)

        # Generate independent request and user identifiers.
        self.request_id = str(uuid4())
        self.user_id = str(uuid4())

        self.headers = {
            "HTTP_AUTHORIZATION": "Bearer test-internal-token",
            "HTTP_X_USER_ID": self.user_id
        }

    def test_llm_result_storage_and_retrieval(self):
        """
        Verify LLM result persistence and retrieval using real MongoDB.
        """

        # 1. Build a pending document with flexible attributes.
        initial_document = {
            "request_id": self.request_id,
            "user_id": self.user_id,
            "processing_type": "llm_recommendation",
            "model": "test-llm-model",
            "status": "pending",
            "input_context": {
                "source": "text",
                "language": "en",
                "preferences": {
                    "dietary_restrictions": ["vegetarian"]
                }
            },
            "metadata": {
                "service": "svc-ai",
                "model_version": "1.0"
            }
        }

        # 2. Create the document through the established API.
        creation_response = self.client.post(
            "/api/documents/",
            {
                "document_type": "ai_recommendations",
                "document": initial_document
            },
            format="json",
            **self.headers
        )

        self.assertEqual(
            creation_response.status_code,
            status.HTTP_201_CREATED,
            creation_response.data
        )

        document_id = creation_response.data["data"]["id"]

        # Verify that MongoDB generated a valid document identifier.
        self.assertTrue(ObjectId.is_valid(document_id))

        query_filter = {
            "_id": ObjectId(document_id),
            "request_id": self.request_id,
            "user_id": UUID(self.user_id)
        }

        # 3. Verify initial persistence directly in MongoDB.
        stored_document = self.ai_collection.find_one(query_filter)

        self.assertIsNotNone(stored_document)
        self.assertEqual(stored_document["status"], "pending")
        self.assertNotIn("recommendation", stored_document)
        self.assertIn("created_at", stored_document)

        status_url = (
            f"/api/documents/ai-results/"
            f"{self.request_id}/status/"
        )

        # 4. Transition the stored document into processing.
        processing_response = self.client.patch(
            status_url,
            {
                "document_type": "ai_recommendations",
                "status": "processing"
            },
            format="json",
            **self.headers
        )

        self.assertEqual(
            processing_response.status_code,
            status.HTTP_200_OK,
            processing_response.data
        )

        self.assertEqual(
            self.ai_collection.find_one(query_filter)["status"],
            "processing"
        )

        # 5. Complete processing with a flexible recommendation.
        recommendation = {
            "content": "Test nutritional recommendation",
            "suggestions": [
                {
                    "food": "oatmeal",
                    "quantity": 100,
                    "unit": "grams"
                },
                {
                    "food": "apple",
                    "quantity": 1,
                    "unit": "piece"
                }
            ],
            "nutritional_summary": {
                "calories": 250,
                "protein": 8.5
            },
            "additional_notes": ["Test recommendation"]
        }

        completion_response = self.client.patch(
            status_url,
            {
                "document_type": "ai_recommendations",
                "status": "completed",
                "recommendation": recommendation
            },
            format="json",
            **self.headers
        )

        self.assertEqual(
            completion_response.status_code,
            status.HTTP_200_OK,
            completion_response.data
        )

        # 6. Verify the completed document directly in MongoDB.
        stored_document = self.ai_collection.find_one(query_filter)

        self.assertIsNotNone(stored_document)
        self.assertEqual(stored_document["status"], "completed")
        self.assertEqual(
            stored_document["recommendation"],
            recommendation
        )
        self.assertEqual(
            stored_document["input_context"],
            initial_document["input_context"]
        )
        self.assertEqual(
            stored_document["metadata"],
            initial_document["metadata"]
        )
        self.assertIn("updated_at", stored_document)

        # 7. Retrieve the persisted result through the established API.
        retrieval_response = self.client.get(
            f"/api/documents/ai-results/{self.request_id}/",
            **self.headers
        )

        self.assertEqual(
            retrieval_response.status_code,
            status.HTTP_200_OK,
            retrieval_response.data
        )

        self.assertTrue(retrieval_response.data["success"])

        result_data = retrieval_response.data["data"]
        documents = result_data["ai_recommendations"]

        self.assertEqual(len(documents), 1)
        self.assertEqual(result_data["ml_results"], [])

        retrieved_document = documents[0]

        # 8. Verify the integrity of the retrieved document.
        self.assertEqual(retrieved_document["_id"], document_id)
        self.assertEqual(
            retrieved_document["request_id"],
            self.request_id
        )
        self.assertEqual(
            retrieved_document["user_id"],
            UUID(self.user_id)
        )
        self.assertEqual(
            retrieved_document["status"],
            "completed"
        )
        self.assertEqual(
            retrieved_document["recommendation"],
            recommendation
        )
        self.assertEqual(
            retrieved_document["input_context"],
            initial_document["input_context"]
        )
        self.assertEqual(
            retrieved_document["metadata"],
            initial_document["metadata"]
        )

        # 9. Ensure that the lifecycle preserves a single document.
        self.assertEqual(
            self.ai_collection.count_documents({}),
            1
        )
        self.assertEqual(
            self.ml_collection.count_documents({}),
            0
        )

    def test_vision_result_storage_and_retrieval(self):
        """
        Verify vision result persistence and retrieval using real MongoDB.
        """

        # 1. Build a pending vision document with flexible attributes.
        initial_document = {
            "request_id": self.request_id,
            "user_id": self.user_id,
            "processing_type": "food_identification",
            "model": "test-vision-model",
            "status": "pending",
            "input_context": {
                "source": "image",
                "format": "jpeg",
                "dimensions": {
                    "width": 640,
                    "height": 480
                }
            },
            "metadata": {
                "service": "svc-ai",
                "model_version": "1.0"
            }
        }

        # 2. Create the initial document through the established API.
        creation_response = self.client.post(
            "/api/documents/",
            {
                "document_type": "ml_results",
                "document": initial_document
            },
            format="json",
            **self.headers
        )

        self.assertEqual(
            creation_response.status_code,
            status.HTTP_201_CREATED,
            creation_response.data
        )

        document_id = creation_response.data["data"]["id"]

        self.assertTrue(ObjectId.is_valid(document_id))

        query_filter = {
            "_id": ObjectId(document_id),
            "request_id": self.request_id,
            "user_id": UUID(self.user_id)
        }

        # 3. Verify that the initial document exists in MongoDB.
        stored_document = self.ml_collection.find_one(query_filter)

        self.assertIsNotNone(stored_document)
        self.assertEqual(stored_document["status"], "pending")
        self.assertNotIn("result", stored_document)
        self.assertIn("created_at", stored_document)

        status_url = (
            f"/api/documents/ai-results/"
            f"{self.request_id}/status/"
        )

        # 4. Transition the existing document into processing.
        processing_response = self.client.patch(
            status_url,
            {
                "document_type": "ml_results",
                "status": "processing"
            },
            format="json",
            **self.headers
        )

        self.assertEqual(
            processing_response.status_code,
            status.HTTP_200_OK,
            processing_response.data
        )

        self.assertEqual(
            self.ml_collection.find_one(query_filter)["status"],
            "processing"
        )

        # 5. Generate synthetic results with variable attributes.
        vision_result = {
            "detections": [
                {
                    "label": "apple",
                    "confidence": 0.95,
                    "bounding_box": [10, 20, 100, 120]
                },
                {
                    "label": "banana",
                    "confidence": 0.89,
                    "attributes": {
                        "estimated_quantity": 2,
                        "unit": "pieces"
                    }
                }
            ],
            "processing_details": {
                "model_version": "1.0",
                "processing_time_ms": 250,
                "models": ["test-detection", "test-classification"]
            }
        }

        # Store the generated result in the existing document.
        completion_response = self.client.patch(
            status_url,
            {
                "document_type": "ml_results",
                "status": "completed",
                "result": vision_result
            },
            format="json",
            **self.headers
        )

        self.assertEqual(
            completion_response.status_code,
            status.HTTP_200_OK,
            completion_response.data
        )

        # 6. Verify the completed document directly in MongoDB.
        stored_document = self.ml_collection.find_one(query_filter)

        self.assertIsNotNone(stored_document)
        self.assertEqual(stored_document["status"], "completed")
        self.assertEqual(stored_document["result"], vision_result)
        self.assertEqual(
            stored_document["input_context"],
            initial_document["input_context"]
        )
        self.assertEqual(
            stored_document["metadata"],
            initial_document["metadata"]
        )
        self.assertIn("updated_at", stored_document)

        # 7. Retrieve the stored vision result through the API.
        retrieval_response = self.client.get(
            f"/api/documents/ai-results/{self.request_id}/",
            **self.headers
        )

        self.assertEqual(
            retrieval_response.status_code,
            status.HTTP_200_OK,
            retrieval_response.data
        )

        self.assertTrue(retrieval_response.data["success"])

        result_data = retrieval_response.data["data"]
        documents = result_data["ml_results"]

        self.assertEqual(len(documents), 1)
        self.assertEqual(result_data["ai_recommendations"], [])

        retrieved_document = documents[0]

        # 8. Verify document identity and result integrity.
        self.assertEqual(retrieved_document["_id"], document_id)
        self.assertEqual(
            retrieved_document["request_id"],
            self.request_id
        )
        self.assertEqual(
            retrieved_document["user_id"],
            UUID(self.user_id)
        )
        self.assertEqual(retrieved_document["status"], "completed")
        self.assertEqual(retrieved_document["result"], vision_result)
        self.assertEqual(
            retrieved_document["model"],
            initial_document["model"]
        )
        self.assertEqual(
            retrieved_document["processing_type"],
            initial_document["processing_type"]
        )
        self.assertEqual(
            retrieved_document["input_context"],
            initial_document["input_context"]
        )
        self.assertEqual(
            retrieved_document["metadata"],
            initial_document["metadata"]
        )

        # 9. Verify collection isolation and document uniqueness.
        self.assertEqual(
            self.ml_collection.count_documents({}),
            1
        )
        self.assertEqual(
            self.ai_collection.count_documents({}),
            0
        )

    def test_unique_request_and_user_indexes(self):
        """
        Verify that MongoDB enforces unique request and user combinations
        in both AI document collections.
        """

        collections = {
            "ai_recommendations": self.ai_collection,
            "ml_results": self.ml_collection
        }

        for document_type, collection in collections.items():
            with self.subTest(document_type=document_type):

                document = {
                    "request_id": self.request_id,
                    "user_id": UUID(self.user_id),
                    "status": "pending"
                }

                # Store the initial document.
                collection.insert_one(document.copy())

                # Reject duplicate request and user combinations.
                with self.assertRaises(DuplicateKeyError):
                    collection.insert_one(document.copy())

                self.assertEqual(
                    collection.count_documents({}),
                    1
                )

                # Allow the same request identifier for a different user.
                different_user_document = {
                    **document,
                    "user_id": uuid4()
                }

                collection.insert_one(different_user_document)

                # Allow a different request identifier for the same user.
                different_request_document = {
                    **document,
                    "request_id": str(uuid4())
                }

                collection.insert_one(different_request_document)

                # Verify that only valid document combinations are stored.
                self.assertEqual(
                    collection.count_documents({}),
                    3
                )