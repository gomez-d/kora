
from unittest.mock import Mock, patch
from uuid import UUID

from django.test import override_settings
from rest_framework import status
from rest_framework.test import APISimpleTestCase


class AIResultStatusTests(APISimpleTestCase):
    """
    Test authenticated AI processing status updates.
    """

    REQUEST_ID = "test-request-id"
    USER_ID = "00588cb3-1587-4b44-bd6d-a1ff7f722aec"
    TOKEN = "test-internal-token"

    def setUp(self):
        self.url = (
            f"/api/documents/ai-results/"
            f"{self.REQUEST_ID}/status/"
        )

    
    def update_status(
        self,
        new_status,
        token=None,
        document_type="ai_recommendations",
        generated_result=None
    ):
        """
        Send a processing status update request.
        """
        headers = {
            "HTTP_X_USER_ID": self.USER_ID,
        }

        if token is not None:
            headers["HTTP_AUTHORIZATION"] = f"Bearer {token}"

        payload = {
            "document_type": document_type,
            "status": new_status,
        }

        if generated_result is not None:
            result_field = (
                "recommendation"
                if document_type == "ai_recommendations"
                else "result"
            )
            payload[result_field] = generated_result

        return self.client.patch(
            self.url,
            payload,
            format="json",
            **headers
        )

    @override_settings(UNSTRUCTURED_DATA_SERVICE_TOKEN=TOKEN)
    @patch("documents.views.ai_recommendations_collection.find_one_and_update")
    def test_pending_to_processing(self, mock_update):
        """
        Allow pending requests to transition into processing.
        """
        mock_update.return_value = {"status": "processing"}

        response = self.update_status("processing", self.TOKEN)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        self.assertEqual(response.data["data"]["status"], "processing")
        mock_update.assert_called_once()

        query_filter = mock_update.call_args.args[0]

        self.assertEqual(query_filter["request_id"], self.REQUEST_ID)
        self.assertEqual(query_filter["user_id"], UUID(self.USER_ID))
        self.assertEqual(query_filter["status"], {"$in": ["pending"]})

    
    @override_settings(UNSTRUCTURED_DATA_SERVICE_TOKEN=TOKEN)
    @patch("documents.views.ai_recommendations_collection.find_one_and_update")
    def test_processing_to_completed(self, mock_update):
        """
        Complete a request and persist its recommendation atomically.
        """
        recommendation = {"content": "Test recommendation"}

        mock_update.return_value = {"status": "completed"}

        response = self.update_status(
            "completed",
            self.TOKEN,
            generated_result=recommendation
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["status"], "completed")

        mock_update.assert_called_once()

        query_filter = mock_update.call_args.args[0]
        update_operation = mock_update.call_args.args[1]

        self.assertEqual(query_filter["status"], {"$in": ["processing"]})
        self.assertEqual(update_operation["$set"]["status"], "completed")
        self.assertEqual(
            update_operation["$set"]["recommendation"],
            recommendation
        )
        self.assertIn("updated_at", update_operation["$set"])

    @override_settings(UNSTRUCTURED_DATA_SERVICE_TOKEN=TOKEN)
    @patch("documents.views.ai_recommendations_collection.find_one_and_update")
    def test_processing_to_failed(self, mock_update):
        """
        Allow processing requests to transition into failed.
        """
        mock_update.return_value = {"status": "failed"}

        response = self.update_status("failed", self.TOKEN)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["status"], "failed")

        query_filter = mock_update.call_args.args[0]
        self.assertEqual(query_filter["status"], {"$in": ["processing"]})

    @override_settings(UNSTRUCTURED_DATA_SERVICE_TOKEN=TOKEN)
    @patch("documents.views.ai_recommendations_collection.find_one_and_update")
    @patch("documents.views.ai_recommendations_collection.find_one")
    def test_invalid_transition_is_rejected(self, mock_find, mock_update):
        """
        Reject a transition that is not allowed by the lifecycle.
        """
        mock_update.return_value = None
        mock_find.return_value = {"status": "completed"}

        response = self.update_status("processing", self.TOKEN)

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertFalse(response.data["success"])

    @override_settings(UNSTRUCTURED_DATA_SERVICE_TOKEN=TOKEN)
    @patch("documents.views.ai_recommendations_collection.find_one_and_update")
    def test_missing_authentication_is_rejected(self, mock_update):
        """
        Reject status updates without internal authentication.
        """
        response = self.update_status("processing")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        mock_update.assert_not_called()

    @override_settings(UNSTRUCTURED_DATA_SERVICE_TOKEN=TOKEN)
    @patch("documents.views.ai_recommendations_collection.find_one_and_update")
    def test_invalid_status_is_rejected(self, mock_update):
        """
        Reject unsupported processing status values.
        """
        response = self.update_status("unknown", self.TOKEN)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        mock_update.assert_not_called()

    @override_settings(UNSTRUCTURED_DATA_SERVICE_TOKEN=TOKEN)
    @patch("documents.views.ai_recommendations_collection.find_one_and_update")
    @patch("documents.views.ai_recommendations_collection.find_one")
    def test_missing_document_returns_404(self, mock_find, mock_update):
        """
        Return 404 when no result matches the request and user.
        """
        mock_update.return_value = None
        mock_find.return_value = None

        response = self.update_status("processing", self.TOKEN)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(response.data["success"])

    @override_settings(UNSTRUCTURED_DATA_SERVICE_TOKEN=TOKEN)
    @patch("documents.views.ml_results_collection.find_one_and_update")
    def test_ml_result_status_update(self, mock_update):
        """
        Support processing status updates for ML results.
        """
        mock_update.return_value = {"status": "processing"}

        response = self.update_status(
            "processing",
            self.TOKEN,
            document_type="ml_results"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mock_update.assert_called_once()


    @override_settings(UNSTRUCTURED_DATA_SERVICE_TOKEN=TOKEN)
    @patch("documents.views.ai_recommendations_collection.find_one_and_update")
    def test_completed_llm_requires_recommendation(self, mock_update):
        """
        Reject LLM completion without a generated recommendation.
        """
        response = self.update_status("completed", self.TOKEN)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        mock_update.assert_not_called()

    @override_settings(UNSTRUCTURED_DATA_SERVICE_TOKEN=TOKEN)
    @patch("documents.views.ml_results_collection.find_one_and_update")
    def test_completed_vision_stores_result_atomically(self, mock_update):
        """
        Complete a vision request and store its detections atomically.
        """
        vision_result = {
            "detections": [
                {"label": "apple", "confidence": 0.95}
            ]
        }

        mock_update.return_value = {"status": "completed"}

        response = self.update_status(
            "completed",
            self.TOKEN,
            document_type="ml_results",
            generated_result=vision_result
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        mock_update.assert_called_once()
        update_operation = mock_update.call_args.args[1]

        self.assertEqual(update_operation["$set"]["status"], "completed")
        self.assertEqual(
            update_operation["$set"]["result"],
            vision_result
        )

    @override_settings(UNSTRUCTURED_DATA_SERVICE_TOKEN=TOKEN)
    @patch("documents.views.ml_results_collection.find_one_and_update")
    def test_completed_vision_requires_result(self, mock_update):
        """
        Reject vision completion without generated detections.
        """
        response = self.update_status(
            "completed",
            self.TOKEN,
            document_type="ml_results"
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        mock_update.assert_not_called()
