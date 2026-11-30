
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

from bson import ObjectId
from django.test import override_settings
from rest_framework.test import APISimpleTestCase


class InMemoryCollection:
    """
    Simulate the MongoDB operations used during the AI lifecycle.
    """

    def __init__(self):
        self.documents = []

    def matches(self, document, query):
        for field, expected in query.items():
            actual = document.get(field)

            if isinstance(expected, dict) and "$in" in expected:
                if actual not in expected["$in"]:
                    return False
            elif actual != expected:
                return False

        return True

    def insert_one(self, document):
        stored_document = deepcopy(document)
        stored_document["_id"] = ObjectId()

        self.documents.append(stored_document)

        return SimpleNamespace(
            inserted_id=stored_document["_id"]
        )

    def find_one_and_update(self, query, update, return_document=None):
        for document in self.documents:
            if self.matches(document, query):
                document.update(deepcopy(update["$set"]))
                return deepcopy(document)

        return None

    def find_one(self, query):
        for document in self.documents:
            if self.matches(document, query):
                return deepcopy(document)

        return None

    def find(self, query=None):
        query = query or {}

        return [
            deepcopy(document)
            for document in self.documents
            if self.matches(document, query)
        ]


@override_settings(
    UNSTRUCTURED_DATA_SERVICE_TOKEN="test-internal-token"
)
class AILifecycleIntegrationTests(APISimpleTestCase):
    """
    Verify creation, status updates, retrieval, and ownership.
    """

    def setUp(self):

        # Initialize independent collections for both AI document types.
        self.collection = InMemoryCollection()
        self.ml_collection = InMemoryCollection()

        self.request_id = str(uuid4())
        self.user_id = str(uuid4())
        self.other_user_id = str(uuid4())

        self.headers = {
            "HTTP_AUTHORIZATION": "Bearer test-internal-token",
            "HTTP_X_USER_ID": self.user_id
        }

        self.patches = [
            patch(
                "documents.views.ai_recommendations_collection",
                self.collection
            ),
            patch(
                "documents.views.ml_results_collection",
                self.ml_collection
            ),
            patch.dict(
                "documents.views.COLLECTIONS",
                {
                    "ai_recommendations": self.collection,
                    "ml_results": self.ml_collection
                }
            )
        ]

        for active_patch in self.patches:
            active_patch.start()
            self.addCleanup(active_patch.stop)

    def test_complete_llm_lifecycle(self):
        """
        Reuse one document throughout the complete LLM lifecycle.
        """

        # 1. Create a pending request.
        initial_document = {
            "request_id": self.request_id,
            "user_id": self.user_id,
            "processing_type": "llm_recommendation",
            "model": "test-llm-model",
            "status": "pending",
            "input_context": {"source": "text"},
            "metadata": {"service": "svc-ai"}
        }

        creation_response = self.client.post(
            "/api/documents/",
            {
                "document_type": "ai_recommendations",
                "document": initial_document
            },
            format="json",
            **self.headers
        )

        self.assertEqual(creation_response.status_code, 201)
        self.assertEqual(len(self.collection.documents), 1)

        # Preserve the original MongoDB identifier throughout the lifecycle.
        document_id = creation_response.data["data"]["id"]

        status_url = (
            f"/api/documents/ai-results/"
            f"{self.request_id}/status/"
        )

        # 2. Transition into processing.
        processing_response = self.client.patch(
            status_url,
            {
                "document_type": "ai_recommendations",
                "status": "processing"
            },
            format="json",
            **self.headers
        )

        self.assertEqual(processing_response.status_code, 200)
        self.assertEqual(
            self.collection.documents[0]["status"],
            "processing"
        )

        # 3. Complete processing and store the result.
        # Build a recommendation with flexible and nested attributes.
        recommendation = {
            "content": "Test generated recommendation",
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
            "additional_notes": [
                "Test dietary recommendation",
                "Consider individual nutritional requirements"
            ]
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

        self.assertEqual(completion_response.status_code, 200)

        # 4. Retrieve the result using the same request identifier.
        results_url = (
            f"/api/documents/ai-results/{self.request_id}/"
        )

        retrieval_response = self.client.get(
            results_url,
            **self.headers
        )

        self.assertEqual(retrieval_response.status_code, 200)

        documents = retrieval_response.data["data"]["ai_recommendations"]

        self.assertEqual(len(documents), 1)
        self.assertEqual(documents[0]["request_id"], self.request_id)
        self.assertEqual(documents[0]["user_id"], UUID(self.user_id))
        self.assertEqual(documents[0]["status"], "completed")
        self.assertEqual(documents[0]["recommendation"], recommendation)

        # Verify that document identity and flexible attributes are preserved.
        self.assertEqual(documents[0]["_id"], document_id)
        self.assertEqual(
            documents[0]["model"],
            initial_document["model"]
        )
        self.assertEqual(
            documents[0]["processing_type"],
            initial_document["processing_type"]
        )
        self.assertEqual(
            documents[0]["input_context"],
            initial_document["input_context"]
        )
        self.assertEqual(
            documents[0]["metadata"],
            initial_document["metadata"]
        )

        # Verify that service-managed timestamps are present.
        self.assertIn("created_at", documents[0])
        self.assertIn("updated_at", documents[0])

        # Ensure recommendations are stored in the correct collection.
        self.assertEqual(
            retrieval_response.data["data"]["ml_results"],
            []
        )

        # 5. Verify that no duplicate document was created.
        self.assertEqual(len(self.collection.documents), 1)

        # 6. Prevent another user from retrieving the result.
        other_user_headers = {
            **self.headers,
            "HTTP_X_USER_ID": self.other_user_id
        }

        unauthorized_retrieval = self.client.get(
            results_url,
            **other_user_headers
        )

        self.assertEqual(unauthorized_retrieval.status_code, 404)

        # 7. Prevent another user from updating the result.
        unauthorized_update = self.client.patch(
            status_url,
            {
                "document_type": "ai_recommendations",
                "status": "failed"
            },
            format="json",
            **other_user_headers
        )

        self.assertEqual(unauthorized_update.status_code, 404)
        self.assertEqual(
            self.collection.documents[0]["status"],
            "completed"
        )

    def test_complete_vision_lifecycle(self):
        """
        Verify the complete vision lifecycle and preserve flexible result data.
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
                "format": "jpeg"
            },
            "metadata": {
                "service": "svc-ai",
                "model_version": "1.0",
                "parameters": {
                    "temperature": 0.7
                }
            }
        }

        # 2. Create the initial processing document.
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
            201,
            creation_response.data
        )
        self.assertEqual(len(self.ml_collection.documents), 1)

        # Preserve the original MongoDB identifier throughout the lifecycle.
        document_id = creation_response.data["data"]["id"]

        status_url = (
            f"/api/documents/ai-results/"
            f"{self.request_id}/status/"
        )

        # 3. Transition the existing document into processing.
        processing_response = self.client.patch(
            status_url,
            {
                "document_type": "ml_results",
                "status": "processing"
            },
            format="json",
            **self.headers
        )

        self.assertEqual(processing_response.status_code, 200)

        # 4. Store a generated result containing variable attributes.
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
                "processing_time_ms": 250
            }
        }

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

        self.assertEqual(completion_response.status_code, 200)

        # 5. Retrieve the completed vision processing document.
        retrieval_response = self.client.get(
            f"/api/documents/ai-results/{self.request_id}/",
            **self.headers
        )

        self.assertEqual(retrieval_response.status_code, 200)
        self.assertTrue(retrieval_response.data["success"])

        result_data = retrieval_response.data["data"]
        documents = result_data["ml_results"]

        self.assertEqual(len(documents), 1)
        self.assertEqual(result_data["ai_recommendations"], [])

        stored_document = documents[0]

        # 6. Verify document identity and data integrity.
        self.assertEqual(stored_document["_id"], document_id)
        self.assertEqual(stored_document["request_id"], self.request_id)
        self.assertEqual(stored_document["user_id"], UUID(self.user_id))
        self.assertEqual(stored_document["status"], "completed")
        self.assertEqual(stored_document["result"], vision_result)

        # Verify that flexible input and metadata attributes are preserved.
        self.assertEqual(
            stored_document["input_context"],
            initial_document["input_context"]
        )
        self.assertEqual(
            stored_document["metadata"],
            initial_document["metadata"]
        )

        # 7. Ensure that completion updates the original document.
        self.assertEqual(len(self.ml_collection.documents), 1)
        self.assertEqual(len(self.collection.documents), 0)