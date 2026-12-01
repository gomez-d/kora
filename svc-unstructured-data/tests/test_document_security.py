
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APISimpleTestCase
from unittest.mock import patch


class DocumentSecurityTests(APISimpleTestCase):
    """
    Verify authentication requirements for stored AI documents.
    """

    @override_settings(
        UNSTRUCTURED_DATA_SERVICE_TOKEN="test-internal-token"
    )
    @patch("documents.views.ai_recommendations_collection.insert_one")
    def test_ai_result_creation_without_token_is_rejected(
        self,
        mock_insert
    ):
        """
        Reject unauthenticated AI result creation before validation.
        """

        payload = {
            "document_type": "ai_recommendations",
            "document": {
                "request_id": "test-unauthorized-request"
            }
        }

        response = self.client.post(
            "/api/documents/",
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )
        self.assertFalse(response.data["success"])
        self.assertEqual(
            response.data["message"],
            "Internal service authentication is required."
        )

        # Unauthorized requests must not write to MongoDB.
        mock_insert.assert_not_called()


    @override_settings(
        UNSTRUCTURED_DATA_SERVICE_TOKEN="test-internal-token"
    )
    @patch("documents.views.ai_recommendations_collection.insert_one")
    def test_ai_result_creation_with_valid_token(
        self,
        mock_insert
    ):
        """
        Allow authenticated AI result creation with valid document data.
        """

        from bson import ObjectId

        document = {
            "request_id": "a0c40f9e-6226-46f7-9d68-83f56974b264",
            "user_id": "00588cb3-1587-4b44-bd6d-a1ff7f722aec",
            "processing_type": "llm_recommendation",
            "model": "test-model",
            "status": "pending",
            "input_context": {
                "source": "text"
            },
            "metadata": {
                "service": "svc-ai"
            }
        }

        mock_insert.return_value.inserted_id = ObjectId(
            "507f1f77bcf86cd799439011"
        )

        response = self.client.post(
            "/api/documents/",
            {
                "document_type": "ai_recommendations",
                "document": document
            },
            format="json",
            HTTP_AUTHORIZATION="Bearer test-internal-token",
            HTTP_X_USER_ID=str(document["user_id"])
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED
        )
        self.assertTrue(response.data["success"])
        self.assertEqual(
            response.data["data"]["id"],
            "507f1f77bcf86cd799439011"
        )

        # Verify that the authenticated request reaches MongoDB.
        mock_insert.assert_called_once()


    @override_settings(
        UNSTRUCTURED_DATA_SERVICE_TOKEN="test-internal-token"
    )
    @patch("documents.views.ai_recommendations_collection.insert_one")
    def test_ai_result_creation_with_invalid_token_is_rejected(
        self,
        mock_insert
    ):
        """
        Reject AI result creation when the internal token is invalid.
        """

        payload = {
            "document_type": "ai_recommendations",
            "document": {
                "request_id": "test-invalid-token"
            }
        }

        response = self.client.post(
            "/api/documents/",
            payload,
            format="json",
            HTTP_AUTHORIZATION="Bearer invalid-token",
            HTTP_X_USER_ID="00588cb3-1587-4b44-bd6d-a1ff7f722aec"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )
        self.assertFalse(response.data["success"])
        self.assertEqual(
            response.data["message"],
            "Internal service authentication is required."
        )

        # Invalid credentials must never reach MongoDB.
        mock_insert.assert_not_called()


    def test_direct_ai_result_reading_is_forbidden(self):
        """
        Prevent direct listing and retrieval of stored AI results.
        """

        document_id = "507f1f77bcf86cd799439011"

        for document_type in ("ai_recommendations", "ml_results"):
            with self.subTest(document_type=document_type):
                # Attempt to list documents through the generic endpoint.
                list_response = self.client.get(
                    f"/api/documents/{document_type}/"
                )

                self.assertEqual(
                    list_response.status_code,
                    status.HTTP_403_FORBIDDEN
                )

                # Attempt to retrieve a document by its MongoDB ID.
                detail_response = self.client.get(
                    f"/api/documents/{document_type}/{document_id}/"
                )

                self.assertEqual(
                    detail_response.status_code,
                    status.HTTP_403_FORBIDDEN
                )


    @patch("documents.views.ml_results_collection.delete_one")
    @patch("documents.views.ai_recommendations_collection.delete_one")
    @patch("documents.views.ml_results_collection.update_one")
    @patch("documents.views.ai_recommendations_collection.update_one")
    def test_direct_ai_result_modification_is_forbidden(
        self,
        mock_ai_update,
        mock_ml_update,
        mock_ai_delete,
        mock_ml_delete
    ):
        """
        Prevent direct modification and deletion of stored AI results.
        """

        document_id = "507f1f77bcf86cd799439011"

        for document_type in ("ai_recommendations", "ml_results"):
            with self.subTest(document_type=document_type):
                url = f"/api/documents/{document_type}/{document_id}/"

                # Attempt to modify an AI result through the generic endpoint.
                patch_response = self.client.patch(
                    url,
                    {"document": {"status": "modified"}},
                    format="json"
                )

                self.assertEqual(
                    patch_response.status_code,
                    status.HTTP_403_FORBIDDEN
                )

                # Attempt to delete an AI result through the generic endpoint.
                delete_response = self.client.delete(url)

                self.assertEqual(
                    delete_response.status_code,
                    status.HTTP_403_FORBIDDEN
                )

        # Forbidden requests must never modify MongoDB.
        mock_ai_update.assert_not_called()
        mock_ml_update.assert_not_called()
        mock_ai_delete.assert_not_called()
        mock_ml_delete.assert_not_called()


    @override_settings(
        UNSTRUCTURED_DATA_SERVICE_TOKEN="test-internal-token"
    )
    @patch("documents.views.ml_results_collection.find")
    @patch("documents.views.ai_recommendations_collection.find")
    def test_authenticated_user_can_retrieve_own_results(
        self,
        mock_ai_find,
        mock_ml_find
    ):
        """
        Retrieve stored AI results using the authenticated user UUID.
        """

        from uuid import UUID
        from bson import ObjectId

        request_id = "test-request-id"
        user_id = "00588cb3-1587-4b44-bd6d-a1ff7f722aec"

        mock_ai_find.return_value = [
            {
                "_id": ObjectId("507f1f77bcf86cd799439011"),
                "request_id": request_id,
                "user_id": UUID(user_id),
                "processing_type": "llm_recommendation",
                "recommendation": {
                    "content": "Test recommendation"
                }
            }
        ]
        mock_ml_find.return_value = []

        response = self.client.get(
            f"/api/documents/ai-results/{request_id}/",
            HTTP_AUTHORIZATION="Bearer test-internal-token",
            HTTP_X_USER_ID=user_id
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )
        self.assertTrue(response.data["success"])

        result_data = response.data["data"]

        self.assertEqual(result_data["request_id"], request_id)
        self.assertEqual(len(result_data["ai_recommendations"]), 1)
        self.assertEqual(
            str(result_data["ai_recommendations"][0]["user_id"]),
            user_id
        )

        # Verify that MongoDB queries filter by request and owner.
        expected_filter = {
            "request_id": request_id,
            "user_id": UUID(user_id)
        }

        mock_ai_find.assert_called_once_with(expected_filter)
        mock_ml_find.assert_called_once_with(expected_filter)


    @override_settings(
        UNSTRUCTURED_DATA_SERVICE_TOKEN="test-internal-token"
    )
    @patch("documents.views.ml_results_collection.find")
    @patch("documents.views.ai_recommendations_collection.find")
    def test_authenticated_user_cannot_retrieve_other_users_results(
        self,
        mock_ai_find,
        mock_ml_find
    ):
        """
        Return HTTP 404 when no results belong to the authenticated user.
        """

        from uuid import UUID

        request_id = "test-request-id"
        user_id = "00588cb3-1587-4b44-bd6d-a1ff7f722aec"

        # Simulate MongoDB returning no matching documents for this user.
        mock_ai_find.return_value = []
        mock_ml_find.return_value = []

        response = self.client.get(
            f"/api/documents/ai-results/{request_id}/",
            HTTP_AUTHORIZATION="Bearer test-internal-token",
            HTTP_X_USER_ID=user_id
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND
        )
        self.assertFalse(response.data["success"])

        # Verify that both collections were queried using the owner UUID.
        expected_filter = {
            "request_id": request_id,
            "user_id": UUID(user_id)
        }

        mock_ai_find.assert_called_once_with(expected_filter)
        mock_ml_find.assert_called_once_with(expected_filter)
