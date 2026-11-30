
import unittest
from unittest.mock import patch, Mock

from app.clients.unstructured_data_client import UnstructuredDataClient


class UnstructuredDataClientTests(unittest.TestCase):
    """
    Test communication with the Unstructured Data microservice.
    """

    @patch("app.clients.unstructured_data_client.httpx.post")
    @patch("app.clients.unstructured_data_client.os.getenv")
    def test_create_document_with_internal_authentication(
        self,
        mock_getenv,
        mock_post
    ):
        """
        Verify that document creation includes internal authentication.
        """

        mock_getenv.return_value = "test-internal-token"

        client = UnstructuredDataClient.__new__(UnstructuredDataClient)
        client.base_url = "http://svc-unstructured-data:8000"
        client.timeout = 10

        # Build a valid pending AI processing document.
        document = {
            "request_id": "a0c40f9e-6226-46f7-9d68-83f56974b264",
            "user_id": "00588cb3-1587-4b44-bd6d-a1ff7f722aec",
            "processing_type": "llm_recommendation",
            "model": "test-model",
            "status": "pending",
            "input_context": {"source": "text"},
            "metadata": {"service": "svc-ai"}
        }

        mock_response = Mock()
        mock_response.is_success = True
        mock_response.status_code = 201
        mock_response.json.return_value = {
            "success": True,
            "message": "Document created successfully.",
            "data": {
                "id": "507f1f77bcf86cd799439011",
                "document_type": "ai_recommendations"
            }
        }

        mock_post.return_value = mock_response

        result = client.create_document(
            document_type="ai_recommendations",
            document=document
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["status_code"], 201)

        # Verify that both service authentication and user ownership are forwarded.
        mock_post.assert_called_once_with(
            "http://svc-unstructured-data:8000/api/documents/",
            json={
                "document_type": "ai_recommendations",
                "document": document
            },
            headers={
                "Authorization": "Bearer test-internal-token",
                "X-User-ID": document["user_id"]
            },
            timeout=10
        )

    
    @patch("app.clients.unstructured_data_client.httpx.post")
    @patch("app.clients.unstructured_data_client.os.getenv")
    def test_create_document_without_internal_token(
        self,
        mock_getenv,
        mock_post
    ):
        """
        Verify that document creation is blocked without an internal token.
        """

        mock_getenv.return_value = ""

        client = UnstructuredDataClient.__new__(UnstructuredDataClient)
        client.base_url = "http://svc-unstructured-data:8000"
        client.timeout = 10

        document = {
            "request_id": "test-request-id",
            "user_id": "00588cb3-1587-4b44-bd6d-a1ff7f722aec"
        }

        result = client.create_document(
            document_type="ai_recommendations",
            document=document
        )

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "authentication_not_configured"
        )

        # The client must not contact the data service without credentials.
        mock_post.assert_not_called()


    @patch("app.clients.unstructured_data_client.httpx.get")
    @patch("app.clients.unstructured_data_client.os.getenv")
    def test_get_results_with_internal_authentication(
        self,
        mock_getenv,
        mock_get
    ):
        """
        Verify authenticated retrieval of stored AI results.
        """

        mock_getenv.return_value = "test-internal-token"

        client = UnstructuredDataClient.__new__(UnstructuredDataClient)
        client.base_url = "http://svc-unstructured-data:8000"
        client.timeout = 10

        request_id = "test-request-id"
        user_id = "00588cb3-1587-4b44-bd6d-a1ff7f722aec"

        document = {
            "_id": "507f1f77bcf86cd799439011",
            "request_id": request_id,
            "user_id": user_id,
            "processing_type": "llm_recommendation",
            "recommendation": {
                "content": "Test recommendation"
            }
        }

        mock_response = Mock()
        mock_response.is_success = True
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "success": True,
            "message": "AI results retrieved successfully.",
            "data": {
                "request_id": request_id,
                "ai_recommendations": [document],
                "ml_results": []
            }
        }

        mock_get.return_value = mock_response

        result = client.get_results(
            request_id=request_id,
            user_id=user_id
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["status_code"], 200)
        self.assertEqual(
            result["data"]["data"]["ai_recommendations"][0]["_id"],
            document["_id"]
        )

        mock_get.assert_called_once_with(
            f"http://svc-unstructured-data:8000/api/documents/ai-results/{request_id}/",
            headers={
                "Authorization": "Bearer test-internal-token",
                "X-User-ID": user_id
            },
            timeout=10
        )


    @patch("app.clients.unstructured_data_client.httpx.get")
    @patch("app.clients.unstructured_data_client.os.getenv")
    def test_get_results_rejects_another_users_documents(
        self,
        mock_getenv,
        mock_get
    ):
        """
        Reject retrieved documents belonging to another user.
        """

        mock_getenv.return_value = "test-internal-token"

        client = UnstructuredDataClient.__new__(UnstructuredDataClient)
        client.base_url = "http://svc-unstructured-data:8000"
        client.timeout = 10

        request_id = "test-request-id"
        authenticated_user_id = "00588cb3-1587-4b44-bd6d-a1ff7f722aec"
        another_user_id = "c12fb97c-9028-4fe2-8902-3f185f943b14"

        mock_response = Mock()
        mock_response.is_success = True
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "success": True,
            "data": {
                "request_id": request_id,
                "ai_recommendations": [
                    {
                        "_id": "507f1f77bcf86cd799439011",
                        "request_id": request_id,
                        "user_id": another_user_id
                    }
                ],
                "ml_results": []
            }
        }

        mock_get.return_value = mock_response

        result = client.get_results(
            request_id=request_id,
            user_id=authenticated_user_id
        )

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "invalid_result_response"
        )
        self.assertNotIn("data", result)

        mock_get.assert_called_once()


    @patch("app.clients.unstructured_data_client.httpx.get")
    @patch("app.clients.unstructured_data_client.os.getenv")
    def test_get_results_handles_not_found(
        self,
        mock_getenv,
        mock_get
    ):
        """
        Preserve HTTP 404 when stored AI results are not found.
        """

        mock_getenv.return_value = "test-internal-token"

        client = UnstructuredDataClient.__new__(UnstructuredDataClient)
        client.base_url = "http://svc-unstructured-data:8000"
        client.timeout = 10

        mock_response = Mock()
        mock_response.is_success = False
        mock_response.status_code = 404

        mock_get.return_value = mock_response

        result = client.get_results(
            request_id="nonexistent-request",
            user_id="00588cb3-1587-4b44-bd6d-a1ff7f722aec"
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "invalid_response")
        self.assertEqual(result["status_code"], 404)
        self.assertNotIn("data", result)

        mock_get.assert_called_once()


    @patch("app.clients.unstructured_data_client.httpx.patch")
    @patch("app.clients.unstructured_data_client.os.getenv")
    def test_update_processing_status_success(
        self,
        mock_getenv,
        mock_patch
    ):
        """
        Verify authenticated processing status updates.
        """
        mock_getenv.return_value = "test-internal-token"

        client = UnstructuredDataClient.__new__(UnstructuredDataClient)
        client.base_url = "http://svc-unstructured-data:8000"
        client.timeout = 10

        request_id = "test-request-id"
        user_id = "00588cb3-1587-4b44-bd6d-a1ff7f722aec"

        mock_response = Mock()
        mock_response.is_success = True
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "success": True,
            "data": {
                "request_id": request_id,
                "document_type": "ai_recommendations",
                "status": "processing"
            }
        }
        mock_patch.return_value = mock_response

        result = client.update_processing_status(
            request_id=request_id,
            user_id=user_id,
            document_type="ai_recommendations",
            new_status="processing"
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["status_code"], 200)

        mock_patch.assert_called_once_with(
            f"http://svc-unstructured-data:8000/api/documents/ai-results/{request_id}/status/",
            json={
                "document_type": "ai_recommendations",
                "status": "processing"
            },
            headers={
                "Authorization": "Bearer test-internal-token",
                "X-User-ID": user_id
            },
            timeout=10
        )

    @patch("app.clients.unstructured_data_client.httpx.patch")
    @patch("app.clients.unstructured_data_client.os.getenv")
    def test_update_processing_status_without_token(
        self,
        mock_getenv,
        mock_patch
    ):
        """
        Reject status updates when internal authentication is missing.
        """
        mock_getenv.return_value = ""

        client = UnstructuredDataClient.__new__(UnstructuredDataClient)
        client.base_url = "http://svc-unstructured-data:8000"
        client.timeout = 10

        result = client.update_processing_status(
            request_id="test-request-id",
            user_id="00588cb3-1587-4b44-bd6d-a1ff7f722aec",
            document_type="ai_recommendations",
            new_status="processing"
        )

        self.assertFalse(result["success"])
        self.assertEqual(
            result["error"],
            "authentication_not_configured"
        )
        mock_patch.assert_not_called()

    @patch("app.clients.unstructured_data_client.httpx.patch")
    @patch("app.clients.unstructured_data_client.os.getenv")
    def test_update_processing_status_invalid_transition(
        self,
        mock_getenv,
        mock_patch
    ):
        """
        Preserve HTTP 409 for invalid processing status transitions.
        """
        mock_getenv.return_value = "test-internal-token"

        client = UnstructuredDataClient.__new__(UnstructuredDataClient)
        client.base_url = "http://svc-unstructured-data:8000"
        client.timeout = 10

        mock_response = Mock()
        mock_response.is_success = False
        mock_response.status_code = 409
        mock_patch.return_value = mock_response

        result = client.update_processing_status(
            request_id="test-request-id",
            user_id="00588cb3-1587-4b44-bd6d-a1ff7f722aec",
            document_type="ai_recommendations",
            new_status="completed"
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "status_update_failed")
        self.assertEqual(result["status_code"], 409)


    @patch("app.clients.unstructured_data_client.httpx.patch")
    @patch("app.clients.unstructured_data_client.os.getenv")
    def test_completed_status_includes_generated_result(
        self,
        mock_getenv,
        mock_patch
    ):
        """
        Send the generated recommendation in the completion request.
        """
        mock_getenv.return_value = "test-internal-token"

        client = UnstructuredDataClient.__new__(UnstructuredDataClient)
        client.base_url = "http://svc-unstructured-data:8000"
        client.timeout = 10

        request_id = "test-request-id"
        user_id = "00588cb3-1587-4b44-bd6d-a1ff7f722aec"
        recommendation = {
            "content": "Test recommendation"
        }

        mock_response = Mock()
        mock_response.is_success = True
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "success": True,
            "data": {
                "request_id": request_id,
                "document_type": "ai_recommendations",
                "status": "completed"
            }
        }
        mock_patch.return_value = mock_response

        result = client.update_processing_status(
            request_id=request_id,
            user_id=user_id,
            document_type="ai_recommendations",
            new_status="completed",
            generated_result=recommendation
        )

        self.assertTrue(result["success"])

        mock_patch.assert_called_once_with(
            f"http://svc-unstructured-data:8000/api/documents/ai-results/{request_id}/status/",
            json={
                "document_type": "ai_recommendations",
                "status": "completed",
                "recommendation": recommendation
            },
            headers={
                "Authorization": "Bearer test-internal-token",
                "X-User-ID": user_id
            },
            timeout=10
        )

if __name__ == "__main__":
    unittest.main()
