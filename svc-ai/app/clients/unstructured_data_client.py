import logging
import os

import httpx

logger = logging.getLogger(__name__)

class UnstructuredDataClient:
    """
    HTTP client responsible for sending AI processing results
    to the Unstructured Data microservice.
    """

    def __init__(self):
        # Read the service URL from the environment configuration.
        self.base_url = os.getenv(
            "UNSTRUCTURED_DATA_SERVICE_URL",
            ""
        ).rstrip("/")

        self.timeout = 5.0

    def create_document(self, document_type: str, document:dict) -> dict:
        """
        Send a flexible AI document to the Unstructured Data service.
        """

        # Prevent communication when the service URL is not configured.
        if not self.base_url:
            logger.warning("Unstructured Data service URL is not configured.")
            return {
                "success": False,
                "error": "service_not_configured"
            }

        url = f"{self.base_url}/api/documents/"

        # Require internal authentication before storing AI results.
        internal_token = os.getenv("UNSTRUCTURED_DATA_SERVICE_TOKEN", "")

        if not internal_token:
            logger.warning("Unstructured Data authentication is not configured.")
            return {
                "success": False,
                "error": "authentication_not_configured"
            }

        # Authenticate the AI service when creating documents.
        headers = {
            "Authorization": f"Bearer {internal_token}"
        }

        if document_type in ("ai_recommendations", "ml_results"):
            headers["X-User-ID"] = str(document.get("user_id", ""))

        # Preserve the document contract defined for HU-046.
        payload = {
            "document_type": document_type,
            "document": document
        }

        try:
            response = httpx.post(
                url, 
                json=payload,
                headers=headers,
                timeout=self.timeout
            )

            # Handle HTTP errors without exposing document content.
            if not response.is_success:
                logger.warning(
                    "AI document delivery failed. HTTP status: %s.",
                    response.status_code
                )

                return {
                    "success": False,
                    "error": "invalid_response",
                    "status_code": response.status_code
                }

            # Validate the response format returned by the data service.
            try:
                response_data = response.json()
            except ValueError:
                return {
                    "success": False,
                    "error": "invalid_json_response"
                }

            # A confirm that the storage service accepted the document.
            # A successful HTTP status alone does not guarantee persistence.
            stored_data = (
                response_data.get("data")
                if isinstance(response_data, dict)
                else None
            )

            document_id = (
                stored_data.get("id")
                if isinstance(stored_data, dict)
                else None
            )

            # Require the documented creation response and a MongoDB ID.
            if (
                response.status_code != 201
                or not isinstance(response_data, dict)
                or response_data.get("success") is not True
                or not isinstance(document_id, str)
                or len(document_id) != 24
                or any(char not in "0123456789abcdefABCDEF" for char in document_id)
            ):

                logger.warning(
                    "AI document storage was not confirmed."
                )

                return {
                    "success": False,
                    "error": "storage_not_confirmed",
                    "status_code": response.status_code
                }

            # Return the confirmed storage response.
            return {
                "success": True,
                "status_code": response.status_code,
                "data": response_data
            }

        except httpx.TimeoutException:
            logger.warning("AI document delivery timed out.")
            return {
                "success": False,
                "error": "timeout"
            }

        except httpx.RequestError:
            logger.warning("Unstructured Data service is unavailable.")
            return {
                "success": False,
                "error": "communication_error"
            }

    
    def get_results(self, request_id: str, user_id: str) -> dict:
        """
        Retrieve stored AI results for an authenticated user
        and a specific processing request.
        """

        # Validate the required service configuration.
        if not self.base_url:
            logger.warning("Unstructured Data service URL is not configured.")
            return {
                "success": False,
                "error": "service_not_configured"
            }

        internal_token = os.getenv("UNSTRUCTURED_DATA_SERVICE_TOKEN", "")

        if not internal_token:
            logger.warning("Unstructured Data authentication is not configured.")
            return {
                "success": False,
                "error": "authentication_not_configured"
            }

        url = f"{self.base_url}/api/documents/ai-results/{request_id}/"

        # Forward only the authenticated user identifier.
        headers = {
            "Authorization": f"Bearer {internal_token}",
            "X-User-ID": user_id
        }

        try:
            response = httpx.get(
                url,
                headers=headers,
                timeout=self.timeout
            )

            # Preserve the HTTP status for controlled error handling.
            if not response.is_success:
                logger.warning(
                    "AI result retrieval failed. HTTP status: %s.",
                    response.status_code
                )
                return {
                    "success": False,
                    "error": "invalid_response",
                    "status_code": response.status_code
                }

            try:
                response_data = response.json()
            except ValueError:
                return {
                    "success": False,
                    "error": "invalid_json_response"
                }

            # Validate the response before accepting retrieved results.
            if (
                not isinstance(response_data, dict)
                or response_data.get("success") is not True
                or not isinstance(response_data.get("data"), dict)
            ):
                return {
                    "success": False,
                    "error": "invalid_result_response",
                    "status_code": response.status_code
                }

            # Verify that the response belongs to the requested operation.
            result_data = response_data["data"]

            recommendations = result_data.get("ai_recommendations")
            ml_results = result_data.get("ml_results")

            if (
                response.status_code != 200
                or result_data.get("request_id") != request_id
                or not isinstance(recommendations, list)
                or not isinstance(ml_results, list)
                or not recommendations + ml_results
                or any(
                    not isinstance(document, dict)
                    or document.get("request_id") != request_id
                    or str(document.get("user_id")) != user_id
                    for document in recommendations + ml_results
                )
            ):
                logger.warning("AI result response validation failed.")
                return {
                    "success": False,
                    "error": "invalid_result_response",
                    "status_code": response.status_code
                }

            return {
                "success": True,
                "status_code": response.status_code,
                "data": response_data
            }

        except httpx.TimeoutException:
            logger.warning("AI result retrieval timed out.")
            return {
                "success": False,
                "error": "timeout"
            }

        except httpx.RequestError:
            logger.warning("Unstructured Data service is unavailable.")
            return {
                "success": False,
                "error": "communication_error"
            }

    
    def update_processing_status(self, request_id: str, user_id: str, document_type: str, new_status: str, generated_result: dict | str | None = None) -> dict:
        """
        Update the processing status of a stored AI request.
        """

        if not self.base_url:
            return {
                "success": False,
                "error": "service_not_configured"
            }

        internal_token = os.getenv("UNSTRUCTURED_DATA_SERVICE_TOKEN", "")

        if not internal_token:
            return {
                "success": False,
                "error": "authentication_not_configured"
            }

        url = f"{self.base_url}/api/documents/ai-results/{request_id}/status/"

        headers = {
            "Authorization": f"Bearer {internal_token}",
            "X-User-ID": user_id
        }

        payload = {
            "document_type": document_type,
            "status": new_status
        }

        # Include the generated result when completing the request.
        if new_status == "completed" and generated_result is not None:
            result_field = (
                "recommendation"
                if document_type == "ai_recommendations"
                else "result"
            )

            payload[result_field] = generated_result

        try:
            response = httpx.patch(
                url,
                json=payload,
                headers=headers,
                timeout=self.timeout
            )

            if not response.is_success:
                return {
                    "success": False,
                    "error": "status_update_failed",
                    "status_code": response.status_code
                }

            response_data = response.json()

            if (
                not isinstance(response_data, dict)
                or response_data.get("success") is not True
                or not isinstance(response_data.get("data"), dict)
                or response_data["data"].get("request_id") != request_id
                or response_data["data"].get("document_type") != document_type
                or response_data["data"].get("status") != new_status
            ):
                return {
                    "success": False,
                    "error": "invalid_status_response"
                }

            return {
                "success": True,
                "status_code": response.status_code,
                "data": response_data
            }

        except httpx.TimeoutException:
            return {
                "success": False,
                "error": "timeout"
            }

        except httpx.RequestError:
            return {
                "success": False,
                "error": "communication_error"
            }

        except ValueError:
            return {
                "success": False,
                "error": "invalid_json_response"
            }

