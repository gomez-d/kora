"""
Facade kept for the synchronous HTTP routes of the AI microservice.
Vision remains unchanged. LLM path now delegates to the professional LLMService.
"""

from app.clients.vision_client import VisionClient
from app.clients.unstructured_data_client import UnstructuredDataClient
from app.services.llm_service import LLMService

from uuid import UUID, uuid4
from datetime import datetime, timezone

import logging

# Configure module-level logging without exposing processing data.
logger = logging.getLogger(__name__)

class AIService:
    def __init__(self):
        self.vision_client = VisionClient()
        self.llm_service = LLMService()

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

    
    def update_processing_status(self, request_id: str, user_id: str, document_type: str, new_status: str, generated_result: dict | str | None = None) -> dict:
        """
        Update the processing status of an authenticated AI request.
        """

        # Validate the authenticated user identifier.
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

        # Restrict updates to supported AI document collections.
        if document_type not in ("ai_recommendations", "ml_results"):
            return {
                "success": False,
                "error": "invalid_document_type"
            }

        # Restrict updates to supported processing states.
        if new_status not in ("pending", "processing", "completed", "failed"):
            return {
                "success": False,
                "error": "invalid_processing_status"
            }

        # Delegate the update to the authenticated data service.
        return self.unstructured_data_client.update_processing_status(
            request_id=request_id,
            user_id=str(UUID(user_id)),
            document_type=document_type,
            new_status=new_status,
            generated_result=generated_result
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

    def build_pending_document(self, request_id: str, user_id: str, document_type: str) -> dict:
        """
        Build an initial AI processing document without a generated result.
        """

        if document_type == "ai_recommendations":
            processing_type = "llm_recommendation"
            model = self.llm_client.model
            source = "text"

        elif document_type == "ml_results":
            processing_type = "food_identification"
            model = (
                "arunapb/yolo11l-food-segmentation"
                " + openai/clip-vit-base-patch32"
            )
            source = "image"

        else:
            raise ValueError("Unsupported AI document type.")

        return {
            "request_id": request_id,
            "user_id": user_id,
            "processing_type": processing_type,
            "model": model,
            "status": "pending",
            "input_context": {
                "source": source
            },
            "metadata": {
                "service": "svc-ai"
            }
        }

    
    def create_processing_request(self, user_id: str, document_type: str) -> str | None:
        """
        Create a pending AI processing request and return its identifier.
        """

        # Only authenticated users with valid identifiers can persist requests.
        if not self.is_valid_user_id(user_id):
            return None

        if document_type not in ("ai_recommendations", "ml_results"):
            return None

        request_id = str(uuid4())

        try:
            # Build the initial document without a generated result.
            document = self.build_pending_document(
                request_id=request_id,
                user_id=str(UUID(user_id)),
                document_type=document_type
            )

            # Persist the initial request before processing begins.
            storage_result = self.store_result(
                document_type=document_type,
                document=document
            )

            if not storage_result.get("success"):
                logger.warning(
                    "Failed to create pending AI request: request_id=%s",
                    request_id
                )
                return None

            return request_id

        except Exception:
            logger.exception(
                "Unexpected error creating pending AI request: request_id=%s",
                request_id
            )
            return None
            
    def build_llm_document(self, prompt: str, response:str, user_id: str, request_id: str | None = None) -> dict:
        """
        Build a MongoDB document for a successful LLM recommendation.

        Follow the AI recommendation structure defined in HU-046.
        """

        # Reuse the processing request identifier when one is provided.
        if request_id is None:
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

    def build_vision_document(self, detections: list, user_id: str, request_id: str | None = None) -> dict:
        """
        Build a MongoDB document for successful food identification.
        
        Preserve the vision processing results without storing image data.
        """

        # Generate a processing reference independent of MongoDB's _id.
        if request_id is None:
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
        """
        Process an LLM request and track its processing lifecycle.

        Preserve the existing response contract and keep persistence
        failures independent from successful model execution.
        """

        request_id = None
        processing_started = False

        # Register the request before invoking the model.
        if self.is_valid_user_id(user_id):
            request_id = self.create_processing_request(
                user_id=user_id,
                document_type="ai_recommendations"
            )

            if request_id is not None:
                try:
                    # Mark the persisted request as actively processing.
                    status_result = self.update_processing_status(
                        request_id=request_id,
                        user_id=user_id,
                        document_type="ai_recommendations",
                        new_status="processing"
                    )

                    processing_started = status_result.get("success", False)

                    if not processing_started:
                        logger.warning(
                            "Failed to start LLM processing: request_id=%s",
                            request_id
                        )
                except Exception:
                    # Persistence failures must not prevent model execution.
                    logger.exception(
                        "Unexpected error starting LLM processing: request_id=%s",
                        request_id
                    )

        try:
            # Execute the existing LLM processing pipeline.
            response = self.llm_client.generate_response(prompt)

            if request_id is not None and processing_started:
                try:
                    # Build the result using the original request identifier.
                    document = self.build_llm_document(
                        prompt=prompt,
                        response=response,
                        user_id=user_id,
                        request_id=request_id
                    )

                    # Store the result and completion status atomically.
                    status_result = self.update_processing_status(
                        request_id=request_id,
                        user_id=user_id,
                        document_type="ai_recommendations",
                        new_status="completed",
                        generated_result=document["recommendation"]
                    )

                    if not status_result.get("success"):
                        logger.warning(
                            "Failed to complete LLM processing: request_id=%s",
                            request_id
                        )
                except Exception:
                    # Storage errors must not invalidate a successful LLM response.
                    logger.exception(
                        "Unexpected error completing LLM request: request_id=%s",
                        request_id
                    )

            # Preserve the existing public response.
            return {
                "success": True,
                "type": "llm",
                "response": response
            }

        except Exception as exc:
            # Persist failure only when the processing transition succeeded.
            if request_id is not None and processing_started:
                try:
                    status_result = self.update_processing_status(
                        request_id=request_id,
                        user_id=user_id,
                        document_type="ai_recommendations",
                        new_status="failed"
                    )

                    if not status_result.get("success"):
                        logger.warning(
                            "Failed to record LLM processing error: request_id=%s",
                            request_id
                        )

                except Exception:
                    logger.exception(
                        "Unexpected error updating failed LLM request"
                    )

        if not result.get("success"):
            return {
                "success": False,
                "type": "llm",
                "error": str(exc)
            }
          
    def process_vision(self, image, user_id: str | None = None):
        """
        Process an image and track its processing lifecycle.

        Preserve the existing vision response and keep persistence
        failures independent from model execution.
        """

        request_id = None
        processing_started = False

        # Register the request before invoking the vision models.
        if self.is_valid_user_id(user_id):
            request_id = self.create_processing_request(
                user_id=user_id,
                document_type="ml_results"
            )

            if request_id is not None:
                try:
                    # Mark the persisted request as actively processing.
                    status_result = self.update_processing_status(
                        request_id=request_id,
                        user_id=user_id,
                        document_type="ml_results",
                        new_status="processing"
                    )

                    processing_started = status_result.get(
                        "success", False
                    )

                    if not processing_started:
                        logger.warning(
                            "Failed to start vision processing: request_id=%s",
                            request_id
                        )

                except Exception:
                    # Persistence failures must not prevent image analysis.
                    logger.exception(
                        "Unexpected error starting vision processing: request_id=%s",
                        request_id
                    )

        try:
            # Execute the existing YOLO and CLIP processing pipeline.
            result = self.vision_client.analyze(image)

        except Exception as exc:
            # Record the processing failure when tracking is available.
            if request_id is not None and processing_started:
                try:
                    self.update_processing_status(
                        request_id=request_id,
                        user_id=user_id,
                        document_type="ml_results",
                        new_status="failed"
                    )
                except Exception:
                    logger.exception(
                        "Unexpected error recording failed vision request"
                    )

            return {
                "success": False,
                "detections": [],
                "error": str(exc)
            }

        # Handle unsuccessful results returned by the vision client.
        if not result.get("success"):
            if request_id is not None and processing_started:
                try:
                    status_result = self.update_processing_status(
                        request_id=request_id,
                        user_id=user_id,
                        document_type="ml_results",
                        new_status="failed"
                    )

                    if not status_result.get("success"):
                        logger.warning(
                            "Failed to record vision processing error: request_id=%s",
                            request_id
                        )

                except Exception:
                    logger.exception(
                        "Unexpected error updating failed vision request"
                    )

            return result

        # Persist the successful analysis in the existing document.
        if request_id is not None and processing_started:
            try:
                document = self.build_vision_document(
                    detections=result.get("detections", []),
                    user_id=user_id,
                    request_id=request_id
                )

                # Store detections and completion status atomically.
                status_result = self.update_processing_status(
                    request_id=request_id,
                    user_id=user_id,
                    document_type="ml_results",
                    new_status="completed",
                    generated_result=document["result"]
                )

                if not status_result.get("success"):
                    logger.warning(
                        "Failed to complete vision processing: request_id=%s",
                        request_id
                    )

            except Exception:
                # Persistence failures must not invalidate a successful analysis.
                logger.exception(
                    "Unexpected error completing vision request: request_id=%s",
                    request_id
                )

        # Preserve the existing public vision response.
        return result
    
