
"""
Facade kept for the synchronous HTTP routes of the AI microservice.
Vision results are validated before persistence, while LLM and vision
processing preserve the existing request lifecycle.
"""

import logging
from datetime import datetime, timezone
from uuid import UUID, uuid4
from time import monotonic
from typing import Any

from app.clients.vision_client import VisionClient
from app.clients.unstructured_data_client import UnstructuredDataClient
from app.services.llm_service import LLMService

from app.activity.event_catalog import (
    FOOD_RECOGNITION_STARTED,
    FOOD_RECOGNITION_COMPLETED,
    FOOD_RECOGNITION_FAILED,
    LLM_RECOMMENDATION_STARTED,
    LLM_RECOMMENDATION_COMPLETED,
    LLM_RECOMMENDATION_FAILED,
)

from app.activity.event_service import record_activity_event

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

    def _record_processing_activity(
        self,
        event: str,
        request_id: str,
        user_id: str | None = None,
        processing_mode: str = "sync",
        error_code: str | None = None,
        started_at: float | None = None,
    ) -> None:
        """
        Record an AI processing lifecycle event.

        Activity recording remains independent from AI execution
        and result persistence.
        """

        try:
            data = {
                "request_id": request_id,
                "processing_mode": processing_mode,
            }

            normalized_user_id = None

            # Include only valid related user identifiers.
            if self.is_valid_user_id(user_id):
                normalized_user_id = str(UUID(str(user_id)))
                data["user_id"] = normalized_user_id

            # Attribute synchronous processing to the authenticated
            # user and asynchronous processing to the system.
            actor_id = (
                normalized_user_id
                if processing_mode == "sync"
                else None
            )

            # Include a controlled error code when applicable.
            if error_code is not None:
                data["error_code"] = error_code

            metadata = {}

            # Calculate elapsed processing time in milliseconds.
            if started_at is not None:
                metadata["duration_ms"] = max(
                    0,
                    int((monotonic() - started_at) * 1000),
                )

            record_activity_event(
                event=event,
                actor_id=actor_id,
                data=data,
                metadata=metadata,
            )

        except Exception:
            logger.warning(
                "Unable to record AI processing activity."
            )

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
        document_type: str,
        request_id: str | None = None
    ) -> str | None:
        """Create a pending AI processing request."""

        if not self.is_valid_user_id(user_id):
            return None

        if document_type not in ("ai_recommendations", "ml_results"):
            return None

        # Reuse an existing request identifier when provided.
        if request_id is None:
            request_id = str(uuid4())

        else:
            try:
                request_id = str(UUID(str(request_id)))

            except (ValueError, TypeError, AttributeError):
                return None

        try:
            document = self.build_pending_document(
                request_id=request_id,
                user_id=str(UUID(str(user_id))),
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
        user_id: str | None = None,
        conversation_id: str | None = None,
        user_context: dict[str, Any] | None = None,
        history: list[dict[str, str]] | None = None,
        clear_memory: bool = False,
    ) -> dict:
        """
        Process an LLM request and track its processing lifecycle.

        Activity recording and result persistence remain independent
        from successful conversational processing.
        """

        # Generate an identifier independently of result persistence.
        request_id = str(uuid4())
        processing_started = False
        started_at = monotonic()

        self._record_processing_activity(
            event=LLM_RECOMMENDATION_STARTED,
            request_id=request_id,
            user_id=user_id,
            processing_mode="sync",
        )

        # Initialize the HU-046 persistence lifecycle.
        if self.is_valid_user_id(user_id):
            persisted_request_id = self.create_processing_request(
                user_id=user_id,
                document_type="ai_recommendations",
                request_id=request_id,
            )

            if persisted_request_id is not None:
                try:
                    status_result = self.update_processing_status(
                        request_id=request_id,
                        user_id=user_id,
                        document_type="ai_recommendations",
                        new_status="processing",
                    )

                    processing_started = status_result.get(
                        "success",
                        False,
                    )

                    if not processing_started:
                        logger.warning(
                            "Failed to start LLM processing: "
                            "request_id=%s",
                            request_id,
                        )

                except Exception:
                    logger.exception(
                        "Unexpected error starting LLM processing: "
                        "request_id=%s",
                        request_id,
                    )

        error_code = "unexpected_error"

        try:
            # Delegate conversational processing to LLMService.
            result = self.llm_service.process(
                prompt=prompt,
                user_id=user_id,
                conversation_id=conversation_id,
                user_context=user_context,
                history=history,
                clear_memory=clear_memory,
                request_id=request_id,
                processing_mode="sync",
            )

            if not isinstance(result, dict):
                result = {
                    "success": False,
                    "type": "llm",
                    "error": {
                        "code": "unexpected_error",
                        "message": "Invalid LLM service response.",
                    },
                }

            elif result.get("success") is not True:
                error = result.get("error")

                if isinstance(error, dict):
                    received_error_code = error.get("code")

                    if received_error_code in (
                        "missing_prompt",
                        "llm_service_error",
                        "llm_error",
                        "unexpected_error",
                    ):
                        error_code = received_error_code

            elif (
                not isinstance(result.get("response"), str)
                or not result["response"].strip()
            ):
                result = {
                    "success": False,
                    "type": "llm",
                    "error": {
                        "code": "unexpected_error",
                        "message": "Invalid LLM response content.",
                    },
                }

        except Exception:
            logger.exception(
                "Unexpected error executing LLM service: "
                "request_id=%s",
                request_id,
            )

            error_code = "llm_service_error"

            result = {
                "success": False,
                "type": "llm",
                "error": {
                    "code": error_code,
                    "message": "Unable to process the LLM request.",
                },
            }

        # Handle unsuccessful conversational processing.
        if result.get("success") is not True:
            if processing_started:
                try:
                    status_result = self.update_processing_status(
                        request_id=request_id,
                        user_id=user_id,
                        document_type="ai_recommendations",
                        new_status="failed",
                    )

                    if not status_result.get("success"):
                        logger.warning(
                            "Failed to record LLM processing error: "
                            "request_id=%s",
                            request_id,
                        )

                except Exception:
                    logger.exception(
                        "Unexpected error updating failed LLM request"
                    )

            self._record_processing_activity(
                event=LLM_RECOMMENDATION_FAILED,
                request_id=request_id,
                user_id=user_id,
                processing_mode="sync",
                error_code=error_code,
                started_at=started_at,
            )

            return result

        # Persist the successful conversational response.
        if processing_started:
            try:
                document = self.build_llm_document(
                    prompt=prompt,
                    response=result["response"],
                    user_id=user_id,
                    request_id=request_id,
                )

                status_result = self.update_processing_status(
                    request_id=request_id,
                    user_id=user_id,
                    document_type="ai_recommendations",
                    new_status="completed",
                    generated_result=document["recommendation"],
                )

                if not status_result.get("success"):
                    logger.warning(
                        "Failed to complete LLM processing: "
                        "request_id=%s",
                        request_id,
                    )

            except Exception:
                logger.exception(
                    "Unexpected error completing LLM request: "
                    "request_id=%s",
                    request_id,
                )

        self._record_processing_activity(
            event=LLM_RECOMMENDATION_COMPLETED,
            request_id=request_id,
            user_id=user_id,
            processing_mode="sync",
            started_at=started_at,
        )

        return result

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
        user_id: str | None = None,
        *,
        track_activity: bool = True,
    ) -> dict:
        """
        Process an image and track its processing lifecycle.

        Validate detections before persistence and preserve the
        existing public vision response.
        """

        # Generate an identifier independently of result persistence.
        request_id = str(uuid4())
        processing_started = False
        started_at = monotonic()

        if track_activity:
            self._record_processing_activity(
                event=FOOD_RECOGNITION_STARTED,
                request_id=request_id,
                user_id=user_id,
                processing_mode="sync",
            )

        if self.is_valid_user_id(user_id):
            persisted_request_id = self.create_processing_request(
                user_id=user_id,
                document_type="ml_results",
                request_id=request_id,
            )

            if persisted_request_id is not None:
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
            if processing_started:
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

            if track_activity:
                self._record_processing_activity(
                    event=FOOD_RECOGNITION_FAILED,
                    request_id=request_id,
                    user_id=user_id,
                    processing_mode="sync",
                    error_code="model_error",
                    started_at=started_at,
                )

            return {
                "success": False,
                "type": "food_recognition",
                "detections": [],
                "error": {
                    "message": str(exc)
                }
            }

        error_code = "model_error"

        if not isinstance(result, dict):
            error_code = "unexpected_error"

            result = {
                "success": False,
                "type": "food_recognition",
                "detections": [],
                "error": {
                    "message": "Invalid vision response"
                }
            }

        if not result.get("success"):
            if processing_started:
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

            if track_activity:
                self._record_processing_activity(
                    event=FOOD_RECOGNITION_FAILED,
                    request_id=request_id,
                    user_id=user_id,
                    processing_mode="sync",
                    error_code=error_code,
                    started_at=started_at,
                )

            return result

        try:
            result["detections"] = self._validate_detections(
                result.get("detections")
            )

        except (ValueError, TypeError) as exc:
            if processing_started:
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

            if track_activity:
                self._record_processing_activity(
                    event=FOOD_RECOGNITION_FAILED,
                    request_id=request_id,
                    user_id=user_id,
                    processing_mode="sync",
                    error_code="unexpected_error",
                    started_at=started_at,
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

        if processing_started:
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

        if track_activity:
            self._record_processing_activity(
                event=FOOD_RECOGNITION_COMPLETED,
                request_id=request_id,
                user_id=user_id,
                processing_mode="sync",
                started_at=started_at,
            )

        return result
