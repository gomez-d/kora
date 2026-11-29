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

        # Preserve the document contract defined for HU-046.
        payload = {
            "document_type": document_type,
            "document": document
        }

        try:
            response = httpx.post(
                url, json=payload,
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