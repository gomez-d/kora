from app.clients.llm_client import LLMClient
from app.clients.vision_client import VisionClient
from app.clients.unstructured_data_client import UnstructuredDataClient

from uuid import UUID, uuid4
from datetime import datetime, timezone

import logging

# Configure module-level logging without exposing processing data.
logger = logging.getLogger(__name__)

class AIService:
    def __init__(self):
        self.llm_client = LLMClient()
        self.vision_client = VisionClient()

        # Initialize the client responsible for AI result persistence.
        self.unstructured_data_client = UnstructuredDataClient()

    def store_result(self, document_type: str, document: dict) -> dict:
        """
        Send an AI processing result to the Unstructured Data service.

        The data service is responsible for validating and persisting
        the document in MongoDB.
        """

        # Delegate persistence to the Unstructured Data microservice.
        # AIService must not access MongoDB directly.
        return self.unstructured_data_client.create_document(
            document_type,
            document
        )


    def get_results(self, request_id: str, user_id: str) -> dict:
        """
        Retrieve stored AI results associated with an authenticated user.

        Delegate document retrieval and ownership filtering to the
        Unstructured Data microservice.
        """

        # Reject invalid user identifiers before requesting stored results.
        if not self.is_valid_user_id(user_id):
            return {
                "success": False,
                "error": "invalid_user_id"
            }

        # Validate the required processing request identifier.
        if not isinstance(request_id, str) or not request_id.strip():
            return {
                "success": False,
                "error": "invalid_request_id"
            }

        # Delegate retrieval to the Unstructured Data microservice.
        return self.unstructured_data_client.get_results(
            request_id=request_id,
            user_id=str(UUID(user_id))
        )
    
    @staticmethod
    def is_valid_user_id(user_id: str | None) -> bool:
        """
        Check whether the provided user identifier is a valid UUID.

        This validation does not verify user ownership or authentication.
        """

        # Reject missing identifiers before attempting UUID conversion.
        if not user_id:
            return False

        try:
            UUID(str(user_id))
            return True
        except (ValueError, TypeError, AttributeError):
            return False

    def build_llm_document(self, prompt: str, response:str, user_id: str) -> dict:
        """
        Build a MongoDB document for a successful LLM recommendation.

        Follow the AI recommendation structure defined in HU-046.
        """

        # Generate a unique processing reference independent of MongoDB's _id.
        request_id = str(uuid4())

        # Build the document using the existing AI recommendation contract.
        return {
            "request_id": request_id,
            "user_id": user_id,
            "processing_type": "llm_recommendation",
            "model": self.llm_client.model,
            "status": "completed",
            "input_context": {
                "source": "text"
            },
            "recommendation": {
                "content": response
            },
            "metadata": {
                "service": "svc-ai"
            }
        }

    def build_vision_document(self, detections: list, user_id: str) -> dict:
        """
        Build a MongoDB document for successful food identification.
        
        Preserve the vision processing results without storing image data.
        """

        # Generate a processing reference independent of MongoDB's _id.
        request_id = str(uuid4())

        # Record both models involved in the vision processing pipeline.
        model_identifiers = (
            "arunapb/yolo11l-food-segmentation"
            " + openai/clip-vit-base-patch32"
        )

        # Follow the ml_results document contract defined in HU-046.
        return {
            "request_id": request_id,
            "user_id": user_id,
            "processing_type": "food_identification",
            "model": model_identifiers,
            "status": "completed",
            "input_context": {
                "source": "image"
            },
            "result": {
                "detections": detections
            },
            "metadata": {
                "service": "svc-ai"
            }
        }

    def process_llm(self, prompt: str, user_id: str | None = None):
        
        # Accept the related user identifier for subsequent result persistence.
        # Keep it optional to preserve compatibility with existing callers.
        try:

            response = self.llm_client.generate_response(prompt)

            # Persist successful LLM results only when a valid user ID is available.
            # The user ID must originate from the authenticated API Gateway request.
            if self.is_valid_user_id(user_id):

                try: 
                    # Build the document according to the HU-046 data contract.
                    document = self.build_llm_document(
                        prompt=prompt,
                        response=response,
                        user_id=user_id
                    )

                    # Delegate persistence to the Unstructured Data microservice.
                    # Storage failures must not invalidate a successful LLM response.
                    storage_result = self.store_result(
                        document_type="ai_recommendations",
                        document=document
                    )

                    # Record unsuccessful persistence without logging sensitive data.
                    if not storage_result.get("success"):
                        logger.warning(
                            "LLM result persistence failed for request_id=%s",
                            document["request_id"]
                        )

                except Exception:
                    # Preserve the vision response if document storage fails.
                    logger.error(
                        "Unexpected error during LLM result persistence"
                    )

            # Preserve the existing public response contract.
            return {
                "success": True,
                "type": "llm",
                "response": response
            }

        except Exception as e:

            return {
                "success": False,
                "type": "llm",
                "error": str(e)
            }

    def process_vision(self, image, user_id: str | None = None):
        """
        Process an image and persist successful food identification results.

        Storage failures must not affect the vision response.
        """

        try:
            # Execute the existing YOLO and CLIP processing pipeline.
            result = self.vision_client.analyze(image)

        except Exception as exc:
            # Preserve the existing response when vision processing fails.
            return {
                "success": False,
                "detections": [],
                "error": str(exc)
            }

        # Store only successful processing results with a valid user UUID.
        if result.get("success") and self.is_valid_user_id(user_id):

            try:
                # Build the document according to the HU-046 contract.
                document = self.build_vision_document(
                    detections=result.get("detections", []),
                    user_id=user_id
                )

                # Delegate persistence to the Unstructured Data microservice.
                storage_result = self.store_result(
                    document_type="ml_results",
                    document=document
                )

                # Report unsuccessful storage without exposing image contents.
                if not storage_result.get("success"):
                    logger.warning(
                        "Vision result persistence failed for request_id=%s",
                        document["request_id"]
                    )
            except Exception:
                # Preserve the vision response if document storage fails.
                logger.error(
                    "Unexpected error during vision result persistence"
                )

        # Preserve the existing public vision response.
        return result
    