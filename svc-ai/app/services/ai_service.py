
"""
Facade kept for the synchronous HTTP routes of the AI microservice.
Vision results are validated before persistence, while LLM and vision
processing preserve the existing request lifecycle.
"""

import logging
from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.clients.vision_client import VisionClient
from app.clients.unstructured_data_client import UnstructuredDataClient
from app.services.llm_service import LLMService


logger = logging.getLogger(__name__)


class AIService:

    def __init__(self, vision_client=None, llm_service=None):
        self.vision_client = vision_client or VisionClient()
        self.llm_service = llm_service or LLMService()

        # Keep compatibility with the existing processing pipeline.
        self.llm_client = self.llm_service.llm

        # Delegate result persistence to the Unstructured Data service.
        self.unstructured_data_client = UnstructuredDataClient()

    def store_result(self, document_type: str, document: dict) -> dict:
        """Send an AI processing result to the Unstructured Data service."""
        return self.unstructured_data_client.create_document(
            document_type,
            document
        )

    def get_results(self, request_id: str, user_id: str) -> dict:
        """Retrieve stored AI results associated with an authenticated user."""

        if not self.is_valid_user_id(user_id):
            return {
                "success": False,
                "error": "invalid_user_id"
            }

        if not isinstance(request_id, str) or not request_id.strip():
            return {
                "success": False,
                "error": "invalid_request_id"
            }

        return self.unstructured_data_client.get_results(
            request_id=request_id,
            user_id=str(UUID(user_id))
        )

    def update_processing_status(
        self,
        request_id: str,
        user_id: str,
        document_type: str,
        new_status: str,
        generated_result: dict | str | None = None
    ) -> dict:
        """Update the processing status of an authenticated AI request."""

        if not self.is_valid_user_id(user_id):
            return {
                "success": False,
                "error": "invalid_user_id"
            }

        if not isinstance(request_id, str) or not request_id.strip():
            return {
                "success": False,
                "error": "invalid_request_id"
            }

        if document_type not in ("ai_recommendations", "ml_results"):
            return {
                "success": False,
                "error": "invalid_document_type"
            }

        if new_status not in (
            "pending",
            "processing",
            "completed",
            "failed"
        ):
            return {
                "success": False,
                "error": "invalid_processing_status"
            }

        return self.unstructured_data_client.update_processing_status(
            request_id=request_id,
            user_id=str(UUID(user_id)),
            document_type=document_type,
            new_status=new_status,
            generated_result=generated_result
        )

    @staticmethod
    def is_valid_user_id(user_id: str | None) -> bool:
        """Check whether the provided user identifier is a valid UUID."""

        if not user_id:
            return False

        try:
            UUID(str(user_id))
            return True
        except (ValueError, TypeError, AttributeError):
            return False

    def build_pending_document(
        self,
        request_id: str,
        user_id: str,
        document_type: str
    ) -> dict:
        """Build an initial AI processing document."""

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

    def create_processing_request(
        self,
        user_id: str,
        document_type: str
    ) -> str | None:
        """Create a pending AI processing request."""

        if not self.is_valid_user_id(user_id):
            return None

        if document_type not in ("ai_recommendations", "ml_results"):
            return None

        request_id = str(uuid4())

        try:
            document = self.build_pending_document(
                request_id=request_id,
                user_id=str(UUID(user_id)),
                document_type=document_type
            )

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

    def build_llm_document(
        self,
        prompt: str,
        response: str,
        user_id: str,
        request_id: str | None = None
    ) -> dict:
        """Build a document for a successful LLM recommendation."""

        if request_id is None:
            request_id = str(uuid4())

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

    def build_vision_document(
        self,
        detections: list,
        user_id: str,
        request_id: str | None = None
    ) -> dict:
        """Build a document for successful food identification."""

        if request_id is None:
            request_id = str(uuid4())

        model_identifiers = (
            "arunapb/yolo11l-food-segmentation"
            " + openai/clip-vit-base-patch32"
        )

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

    def process_llm(
        self,
        prompt: str,
        user_id: str | None = None
    ) -> dict:
        """
        Process an LLM request and track its processing lifecycle.

        Persistence failures remain independent from successful
        model execution.
        """

        request_id = None
        processing_started = False

        if self.is_valid_user_id(user_id):
            request_id = self.create_processing_request(
                user_id=user_id,
                document_type="ai_recommendations"
            )

            if request_id is not None:
                try:
                    status_result = self.update_processing_status(
                        request_id=request_id,
                        user_id=user_id,
                        document_type="ai_recommendations",
                        new_status="processing"
                    )

                    processing_started = status_result.get(
                        "success",
                        False
                    )

                    if not processing_started:
                        logger.warning(
                            "Failed to start LLM processing: request_id=%s",
                            request_id
                        )

                except Exception:
                    logger.exception(
                        "Unexpected error starting LLM processing: "
                        "request_id=%s",
                        request_id
                    )

        try:
            # Use the LLM client managed by LLMService.
            response = self.llm_client.generate_response(prompt)

            if request_id is not None and processing_started:
                try:
                    document = self.build_llm_document(
                        prompt=prompt,
                        response=response,
                        user_id=user_id,
                        request_id=request_id
                    )

                    status_result = self.update_processing_status(
                        request_id=request_id,
                        user_id=user_id,
                        document_type="ai_recommendations",
                        new_status="completed",
                        generated_result=document["recommendation"]
                    )

                    if not status_result.get("success"):
                        logger.warning(
                            "Failed to complete LLM processing: "
                            "request_id=%s",
                            request_id
                        )

                except Exception:
                    logger.exception(
                        "Unexpected error completing LLM request: "
                        "request_id=%s",
                        request_id
                    )

            return {
                "success": True,
                "type": "llm",
                "response": response
            }

        except Exception as exc:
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
                            "Failed to record LLM processing error: "
                            "request_id=%s",
                            request_id
                        )

                except Exception:
                    logger.exception(
                        "Unexpected error updating failed LLM request"
                    )

            return {
                "success": False,
                "type": "llm",
                "error": str(exc)
            }

    @staticmethod
    def _validate_detections(detections: list) -> list:
        """
        Validate and normalize vision detections.

        Both the current 'food' field and the legacy 'label' field
        are accepted to preserve compatibility with existing results.
        """

        if not isinstance(detections, list):
            raise ValueError("Invalid detections structure")

        normalized_detections = []

        for detection in detections:
            if not isinstance(detection, dict):
                raise ValueError("Invalid detection item")

            food_key = (
                "food" if "food" in detection
                else "label" if "label" in detection
                else None
            )

            if food_key is None:
                raise ValueError("Invalid food name")

            food = detection.get(food_key)
            confidence = detection.get("confidence")

            if not isinstance(food, str) or not food.strip():
                raise ValueError("Invalid food name")

            if isinstance(confidence, bool) or not isinstance(
                confidence,
                (int, float)
            ):
                raise ValueError("Invalid confidence")

            confidence = float(confidence)

            if not 0 <= confidence <= 1:
                raise ValueError("Confidence must be between 0 and 1")

            # Preserve the legacy label structure.
            if food_key == "label":
                normalized_detections.append(detection)
            else:
                normalized_detections.append({
                    **detection,
                    "food": food.strip(),
                    "confidence": confidence
                })

        return normalized_detections

    def process_vision(
        self,
        image,
        user_id: str | None = None
    ) -> dict:
        """
        Process an image and track its processing lifecycle.

        Validate detections before persistence and preserve the
        existing public vision response.
        """

        request_id = None
        processing_started = False

        if self.is_valid_user_id(user_id):
            request_id = self.create_processing_request(
                user_id=user_id,
                document_type="ml_results"
            )

            if request_id is not None:
                try:
                    status_result = self.update_processing_status(
                        request_id=request_id,
                        user_id=user_id,
                        document_type="ml_results",
                        new_status="processing"
                    )

                    processing_started = status_result.get(
                        "success",
                        False
                    )

                    if not processing_started:
                        logger.warning(
                            "Failed to start vision processing: "
                            "request_id=%s",
                            request_id
                        )

                except Exception:
                    logger.exception(
                        "Unexpected error starting vision processing: "
                        "request_id=%s",
                        request_id
                    )

        try:
            result = self.vision_client.analyze(image)

        except Exception as exc:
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
                "type": "food_recognition",
                "detections": [],
                "error": {
                    "message": str(exc)
                }
            }

        if not isinstance(result, dict):
            result = {
                "success": False,
                "type": "food_recognition",
                "detections": [],
                "error": {
                    "message": "Invalid vision response"
                }
            }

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
                            "Failed to record vision processing error: "
                            "request_id=%s",
                            request_id
                        )

                except Exception:
                    logger.exception(
                        "Unexpected error updating failed vision request"
                    )

            return result

        try:
            result["detections"] = self._validate_detections(
                result.get("detections")
            )

        except (ValueError, TypeError) as exc:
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
                        "Unexpected error recording invalid vision result"
                    )
                
            return {
                "success": False,
                "type": "food_recognition",
                "detections": [],
                "error": {
                    "message": str(exc)
                }
            }
        result["type"] = "food_recognition"

        if request_id is not None and processing_started:
            try:
                document = self.build_vision_document(
                    detections=result["detections"],
                    user_id=user_id,
                    request_id=request_id
                )

                status_result = self.update_processing_status(
                    request_id=request_id,
                    user_id=user_id,
                    document_type="ml_results",
                    new_status="completed",
                    generated_result=document["result"]
                )

                if not status_result.get("success"):
                    logger.warning(
                        "Failed to complete vision processing: "
                        "request_id=%s",
                        request_id
                    )

            except Exception:
                logger.exception(
                    "Unexpected error completing vision request: "
                    "request_id=%s",
                    request_id
                )

        return result
