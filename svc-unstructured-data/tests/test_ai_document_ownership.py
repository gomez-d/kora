
from unittest.mock import patch
from uuid import uuid4

from django.test import override_settings
from rest_framework.test import APISimpleTestCase


@override_settings(
    UNSTRUCTURED_DATA_SERVICE_TOKEN="test-internal-token"
)
class AIDocumentOwnershipTests(APISimpleTestCase):
    """
    Verify authenticated ownership during AI document creation.
    """

    TOKEN = "test-internal-token"

    def setUp(self):
        self.url = "/api/documents/"
        self.user_id = str(uuid4())
        self.other_user_id = str(uuid4())

        self.document = {
            "request_id": str(uuid4()),
            "user_id": self.user_id,
            "processing_type": "llm_recommendation",
            "model": "test-model",
            "status": "pending",
            "input_context": {"source": "text"},
            "metadata": {"service": "svc-ai"}
        }

    def create_document(self, user_id=None, token=None):
        headers = {}

        if user_id is not None:
            headers["HTTP_X_USER_ID"] = user_id

        if token is not None:
            headers["HTTP_AUTHORIZATION"] = f"Bearer {token}"

        return self.client.post(
            self.url,
            {
                "document_type": "ai_recommendations",
                "document": self.document
            },
            format="json",
            **headers
        )

    @patch("documents.views.ai_recommendations_collection.insert_one")
    def test_matching_user_can_create_document(self, mock_insert):
        """
        Accept a document belonging to the forwarded user.
        """
        mock_insert.return_value.inserted_id = (
            "6b0d1c46b1fbe709bda8d36f"
        )

        response = self.create_document(
            user_id=self.user_id,
            token=self.TOKEN
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["success"])
        mock_insert.assert_called_once()

    @patch("documents.views.ai_recommendations_collection.insert_one")
    def test_missing_user_header_is_rejected(self, mock_insert):
        """
        Reject AI document creation without a user identifier.
        """
        response = self.create_document(token=self.TOKEN)

        self.assertEqual(response.status_code, 400)
        mock_insert.assert_not_called()

    @patch("documents.views.ai_recommendations_collection.insert_one")
    def test_invalid_user_header_is_rejected(self, mock_insert):
        """
        Reject invalid authenticated user identifiers.
        """
        response = self.create_document(
            user_id="invalid-uuid",
            token=self.TOKEN
        )

        self.assertEqual(response.status_code, 400)
        mock_insert.assert_not_called()

    @patch("documents.views.ai_recommendations_collection.insert_one")
    def test_mismatched_user_is_rejected(self, mock_insert):
        """
        Prevent creating a document for another user.
        """
        response = self.create_document(
            user_id=self.other_user_id,
            token=self.TOKEN
        )

        self.assertEqual(response.status_code, 403)
        mock_insert.assert_not_called()

    @patch("documents.views.ai_recommendations_collection.insert_one")
    def test_missing_internal_token_is_rejected(self, mock_insert):
        """
        Reject document creation without internal authentication.
        """
        response = self.create_document(user_id=self.user_id)

        self.assertEqual(response.status_code, 401)
        mock_insert.assert_not_called()

    @patch("documents.views.ai_recommendations_collection.insert_one")
    def test_invalid_internal_token_is_rejected(self, mock_insert):
        """
        Reject requests with an invalid internal token.
        """
        response = self.create_document(
            user_id=self.user_id,
            token="invalid-token"
        )

        self.assertEqual(response.status_code, 401)
        mock_insert.assert_not_called()


    @patch("documents.views.ai_recommendations_collection.insert_one")
    def test_creation_with_processing_status_is_rejected(self, mock_insert):
        """
        Reject new AI documents that start directly in processing.
        """
        self.document["status"] = "processing"

        response = self.create_document(
            user_id=self.user_id,
            token=self.TOKEN
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["success"])
        mock_insert.assert_not_called()

    @patch("documents.views.ai_recommendations_collection.insert_one")
    def test_creation_with_completed_status_is_rejected(self, mock_insert):
        """
        Reject attempts to bypass processing lifecycle transitions.
        """
        self.document["status"] = "completed"
        self.document["recommendation"] = {
            "content": "Test recommendation"
        }

        response = self.create_document(
            user_id=self.user_id,
            token=self.TOKEN
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["success"])
        mock_insert.assert_not_called()

    @patch("documents.views.ai_recommendations_collection.insert_one")
    def test_creation_with_failed_status_is_rejected(self, mock_insert):
        """
        Reject new AI documents that start directly in failed.
        """
        self.document["status"] = "failed"

        response = self.create_document(
            user_id=self.user_id,
            token=self.TOKEN
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["success"])
        mock_insert.assert_not_called()


    @patch("documents.views.ai_recommendations_collection.insert_one")
    def test_creation_without_request_id_is_rejected(self, mock_insert):
        """
        Reject AI document creation without a request identifier.
        """
        del self.document["request_id"]

        response = self.create_document(
            user_id=self.user_id,
            token=self.TOKEN
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["success"])
        mock_insert.assert_not_called()

    @patch("documents.views.ai_recommendations_collection.insert_one")
    def test_creation_without_status_is_rejected(self, mock_insert):
        """
        Reject AI document creation without an initial processing status.
        """
        del self.document["status"]

        response = self.create_document(
            user_id=self.user_id,
            token=self.TOKEN
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["success"])
        mock_insert.assert_not_called()

    @patch("documents.views.ai_recommendations_collection.insert_one")
    def test_creation_with_invalid_request_id_is_rejected(self, mock_insert):
        """
        Reject new processing requests with invalid UUID identifiers.
        """
        self.document["request_id"] = "invalid-request-id"

        response = self.create_document(
            user_id=self.user_id,
            token=self.TOKEN
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["success"])
        mock_insert.assert_not_called()
