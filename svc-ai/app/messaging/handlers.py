
"""
Handlers for asynchronous AI processing operations.
"""

import json
import logging
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from time import monotonic
from uuid import UUID, uuid4

import redis
import requests

from app.activity.event_catalog import (
    FOOD_RECOGNITION_STARTED,
    FOOD_RECOGNITION_COMPLETED,
    FOOD_RECOGNITION_FAILED,
    LLM_RECOMMENDATION_STARTED,
    LLM_RECOMMENDATION_COMPLETED,
    LLM_RECOMMENDATION_FAILED,
)
from app.activity.event_service import record_activity_event

from app.clients.redis_client import redis_client
from app.messaging.contracts import (
    AI_PROCESSING_COMPLETED,
    AI_PROCESSING_FAILED,
    AI_RESULTS_STREAM,
)

logger = logging.getLogger(__name__)

_ai_service = None
_ai_service_lock = Lock()


PROCESSING_ACTIVITY_EVENTS = {
    "food_recognition": {
        "started": FOOD_RECOGNITION_STARTED,
        "completed": FOOD_RECOGNITION_COMPLETED,
        "failed": FOOD_RECOGNITION_FAILED,
    },
    "llm_recommendation": {
        "started": LLM_RECOMMENDATION_STARTED,
        "completed": LLM_RECOMMENDATION_COMPLETED,
        "failed": LLM_RECOMMENDATION_FAILED,
    },
}


PROCESSING_ACTIVITY_ERROR_CODES = {
    "food_recognition": frozenset({
        "missing_image_reference",
        "image_load_failed",
        "model_error",
        "unexpected_error",
    }),
    "llm_recommendation": frozenset({
        "missing_prompt",
        "llm_service_error",
        "llm_error",
        "unexpected_error",
    }),
}


def _get_ai_service():
    """Return a shared AIService instance."""
    global _ai_service

    if _ai_service is None:
        with _ai_service_lock:
            if _ai_service is None:
                from app.services.ai_service import AIService
                _ai_service = AIService()

    return _ai_service


def _utc_now_iso():
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def _normalize_activity_uuid(value):
    """Normalize an optional UUID used in activity documents."""

    if value is None:
        return None

    try:
        return str(UUID(str(value)))

    except (ValueError, TypeError, AttributeError):
        return None


def _record_processing_activity(
    event,
    operation,
    status,
    request_id,
    user_id=None,
    error_code=None,
    started_at=None,
):
    """
    Record asynchronous AI processing activity.

    Activity delivery must remain independent from Redis
    communication and the primary processing operation.
    """

    try:
        activity_event = PROCESSING_ACTIVITY_EVENTS[
            operation
        ][status]

        normalized_request_id = _normalize_activity_uuid(
            request_id
        )

        if normalized_request_id is None:
            logger.warning(
                "Unable to record activity: invalid request identifier."
            )
            return

        data = {
            "request_id": normalized_request_id,
            "processing_mode": "async",
        }

        normalized_user_id = _normalize_activity_uuid(
            user_id
        )

        if normalized_user_id is not None:
            data["user_id"] = normalized_user_id

        if status == "failed":
            allowed_codes = PROCESSING_ACTIVITY_ERROR_CODES[
                operation
            ]

            data["error_code"] = (
                error_code
                if isinstance(error_code, str)
                and error_code in allowed_codes
                else "unexpected_error"
            )

        metadata = {}

        source_event_id = _normalize_activity_uuid(
            event.get("event_id")
        )

        if source_event_id is not None:
            metadata["source_event_id"] = source_event_id

        if started_at is not None:
            metadata["duration_ms"] = max(
                0,
                int((monotonic() - started_at) * 1000),
            )

        record_activity_event(
            event=activity_event,
            actor_id=None,
            data=data,
            metadata=metadata,
        )

    except Exception:
        logger.warning(
            "Unable to record asynchronous AI processing activity."
        )


def _build_completed_event(request_id, operation, user_id, result):
    return {
        "event_id": str(uuid4()),
        "event_type": AI_PROCESSING_COMPLETED,
        "timestamp": _utc_now_iso(),
        "data": {
            "request_id": request_id,
            "operation": operation,
            "user_id": user_id,
            "status": "completed",
            "result": result,
        },
    }


def _build_failed_event(
    request_id,
    operation,
    user_id,
    error_code,
    error_message,
):
    return {
        "event_id": str(uuid4()),
        "event_type": AI_PROCESSING_FAILED,
        "timestamp": _utc_now_iso(),
        "data": {
            "request_id": request_id,
            "operation": operation,
            "user_id": user_id,
            "status": "failed",
            "error": {
                "code": error_code,
                "message": error_message,
            },
        },
    }


def _publish_result(event):
    """Publish a completed or failed event to Redis Streams."""
    try:
        message = json.dumps(
            event,
            ensure_ascii=False,
            separators=(",", ":"),
        )

        message_id = redis_client.xadd(
            AI_RESULTS_STREAM,
            {"message": message},
        )

        logger.info(
            "Published result event: event_id=%s type=%s request_id=%s",
            event["event_id"],
            event["event_type"],
            event["data"]["request_id"],
        )

        return message_id

    except redis.RedisError:
        logger.exception(
            "Failed to publish result event for request_id=%s",
            event["data"].get("request_id"),
        )
        raise


def _store_status_in_redis(
    request_id,
    status,
    payload=None,
    user_id=None,
):
    """
    Store processing status in Redis for quick polling.
    Key: ai:status:{request_id}
    TTL: 24 hours.
    """
    key = f"ai:status:{request_id}"

    data = {
        "request_id": request_id,
        "user_id": str(user_id) if user_id is not None else None,
        "status": status,
        "updated_at": _utc_now_iso(),
    }

    if status == "completed":
        data["result"] = payload
        data["error"] = None

    elif status == "failed":
        data["error"] = payload
        data["result"] = None

    else:
        data["result"] = None
        data["error"] = None

    try:
        redis_client.setex(
            key,
            86400,
            json.dumps(data, ensure_ascii=False),
        )

    except redis.RedisError:
        logger.exception(
            "Unable to store status for request_id=%s",
            request_id,
        )


def _resolve_image_path(image_reference: str) -> Path:
    """
    Resolve storage://images/<filename> under AI_IMAGES_DIR.
    """
    if not isinstance(image_reference, str):
        raise ValueError("Image reference must be a string.")

    prefix = "storage://images/"

    if not image_reference.startswith(prefix):
        raise ValueError(
            f"Unsupported image reference: {image_reference}"
        )

    filename = image_reference[len(prefix):]

    if (
        not filename
        or "/" in filename
        or "\\" in filename
        or ".." in filename
    ):
        raise ValueError("Invalid image filename.")

    base_dir = Path(
        os.getenv("AI_IMAGES_DIR", "/tmp/kora-images")
    )

    if not base_dir.is_absolute():
        base_dir = (
            Path(__file__).resolve().parent.parent.parent / base_dir
        ).resolve()

    base_dir = base_dir.resolve()
    path = (base_dir / filename).resolve()

    if path.parent != base_dir:
        raise ValueError("Image path is outside the configured directory.")

    if not path.is_file():
        raise FileNotFoundError(f"Image not found: {filename}")

    return path


def _normalize_detections(detections):
    """Validate and normalize food recognition detections."""
    if not isinstance(detections, list):
        raise ValueError("Invalid detections structure.")

    normalized = []

    for detection in detections:
        if not isinstance(detection, dict):
            raise ValueError("Invalid detection item.")

        food = detection.get("food")
        confidence = detection.get("confidence")

        if not isinstance(food, str) or not food.strip():
            raise ValueError("Invalid food name.")

        if (
            isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
        ):
            raise ValueError("Invalid detection confidence.")

        confidence = float(confidence)

        if not math.isfinite(confidence) or not 0 <= confidence <= 1:
            raise ValueError("Confidence must be between 0 and 1.")

        normalized.append({
            "food": food.strip(),
            "confidence": confidence,
        })

    return normalized


def _publish_failure(request_id, operation, user_id, error_code, error_message, *, source_event=None, started_at=None):
    """
    Publish a failure event, update its processing status,
    and record the corresponding activity event.
    """

    error = {
        "code": error_code,
        "message": error_message,
    }

    failed = _build_failed_event(
        request_id,
        operation,
        user_id,
        error_code,
        error_message,
    )

    # Publish the original processing result to Redis Streams.
    _publish_result(failed)

    # Preserve the existing processing status mechanism.
    _store_status_in_redis(
        request_id,
        "failed",
        error,
        user_id=user_id,
    )

    # Record activity independently of the published result.
    if source_event is not None:
        _record_processing_activity(
            event=source_event,
            operation=operation,
            status="failed",
            request_id=request_id,
            user_id=user_id,
            error_code=error_code,
            started_at=started_at,
        )

    return {
        "status": "failed",
        "error": error,
    }


def handle_food_recognition(event):
    """
    Process an asynchronous food recognition request
    and record its activity lifecycle.
    """

    if not isinstance(event, dict):
        raise ValueError("Invalid event structure.")

    data = event.get("data")

    if not isinstance(data, dict):
        raise ValueError("Invalid event data.")

    request_id = data.get("request_id")

    if not isinstance(request_id, str) or not request_id.strip():
        raise ValueError("Invalid request_id.")

    user_id = data.get("user_id", "")
    payload = data.get("payload", {})

    started_at = monotonic()

    # Record the beginning of asynchronous processing.
    _record_processing_activity(
        event=event,
        operation="food_recognition",
        status="started",
        request_id=request_id,
        user_id=user_id,
    )

    if not isinstance(payload, dict):
        return _publish_failure(
            request_id,
            "food_recognition",
            user_id,
            "invalid_payload",
            "Event payload must be an object.",
            source_event=event,
            started_at=started_at,
        )

    logger.info(
        "Handling food_recognition request_id=%s user_id=%s",
        request_id,
        user_id,
    )

    _store_status_in_redis(
        request_id,
        "processing",
        user_id=user_id,
    )

    image_reference = payload.get("image_reference")

    if not image_reference:
        return _publish_failure(
            request_id,
            "food_recognition",
            user_id,
            "missing_image_reference",
            "payload.image_reference is required.",
            source_event=event,
            started_at=started_at,
        )

    try:
        image_path = _resolve_image_path(image_reference)
        image_bytes = image_path.read_bytes()

        if not image_bytes:
            raise ValueError("Image file is empty.")

    except (ValueError, FileNotFoundError, OSError) as exc:
        logger.warning(
            "Unable to load image for request_id=%s",
            request_id,
            exc_info=True,
        )

        return _publish_failure(
            request_id,
            "food_recognition",
            user_id,
            "image_load_failed",
            str(exc),
            source_event=event,
            started_at=started_at,
        )

    try:
        # Disable synchronous activity tracking to prevent
        # duplicate events from the AIService facade.
        analysis = _get_ai_service().process_vision(
            image_bytes,
            track_activity=False,
        )

        if not isinstance(analysis, dict):
            raise ValueError("Invalid AIService response.")

        if analysis.get("success") is not True:
            error = analysis.get("error")

            if isinstance(error, dict):
                message = error.get(
                    "message",
                    "Vision processing failed.",
                )

            elif isinstance(error, str):
                message = error

            else:
                message = "Vision processing failed."

            raise ValueError(message)

        detections = _normalize_detections(
            analysis.get("detections")
        )

    except Exception as exc:
        logger.exception(
            "Vision processing failed for request_id=%s",
            request_id,
        )

        return _publish_failure(
            request_id,
            "food_recognition",
            user_id,
            "model_error",
            f"Vision model error: {type(exc).__name__}",
            source_event=event,
            started_at=started_at,
        )

    result = {
        "success": True,
        "detections": detections,
        "image_reference": image_reference,
        "confirmed": False,
    }

    completed = _build_completed_event(
        request_id,
        "food_recognition",
        user_id,
        result,
    )

    _publish_result(completed)

    _store_status_in_redis(
        request_id,
        "completed",
        result,
        user_id=user_id,
    )

    # Record successful asynchronous processing.
    _record_processing_activity(
        event=event,
        operation="food_recognition",
        status="completed",
        request_id=request_id,
        user_id=user_id,
        started_at=started_at,
    )

    _try_store_ai_result(
        request_id,
        user_id,
        "food_recognition",
        result,
    )

    logger.info(
        "food_recognition completed request_id=%s detections=%s",
        request_id,
        len(detections),
    )

    return {
        "status": "completed",
        "result": result,
    }


def handle_llm_recommendation(event):
    """
    Process an asynchronous LLM recommendation or conversation
    request and record its activity lifecycle.
    """

    from app.services.llm_service import LLMService

    if not isinstance(event, dict):
        raise ValueError("Invalid event structure.")

    data = event.get("data")

    if not isinstance(data, dict):
        raise ValueError("Invalid event data.")

    request_id = data.get("request_id")

    if not isinstance(request_id, str) or not request_id.strip():
        raise ValueError("Invalid request_id.")

    user_id = data.get("user_id", "")
    payload = data.get("payload", {}) or {}

    started_at = monotonic()

    # Record the beginning of asynchronous processing.
    _record_processing_activity(
        event=event,
        operation="llm_recommendation",
        status="started",
        request_id=request_id,
        user_id=user_id,
    )

    if not isinstance(payload, dict):
        return _publish_failure(
            request_id,
            "llm_recommendation",
            user_id,
            "invalid_payload",
            "Event payload must be an object.",
            source_event=event,
            started_at=started_at,
        )

    logger.info(
        "Handling llm_recommendation request_id=%s user_id=%s",
        request_id,
        user_id,
    )

    _store_status_in_redis(
        request_id,
        "processing",
        user_id=user_id,
    )

    prompt = payload.get("prompt")

    if not isinstance(prompt, str) or not prompt.strip():
        return _publish_failure(
            request_id,
            "llm_recommendation",
            user_id,
            "missing_prompt",
            "payload.prompt is required and must be a non-empty string.",
            source_event=event,
            started_at=started_at,
        )

    conversation_id = payload.get("conversation_id")

    user_context = payload.get("user_context")

    if user_context is not None and not isinstance(user_context, dict):
        user_context = None

    history = payload.get("history")

    if history is not None and not isinstance(history, list):
        history = None

    clear_memory = bool(payload.get("clear_memory", False))

    try:
        service = LLMService()

        result = service.process(
            prompt=prompt.strip(),
            user_id=user_id or None,
            conversation_id=conversation_id,
            user_context=user_context,
            history=history,
            clear_memory=clear_memory,
            request_id=request_id,
            processing_mode="async",
        )

        if not isinstance(result, dict):
            raise ValueError("Invalid LLMService response.")

    except Exception as exc:
        logger.exception(
            "LLMService failed for request_id=%s",
            request_id,
        )

        return _publish_failure(
            request_id,
            "llm_recommendation",
            user_id,
            "llm_service_error",
            f"{type(exc).__name__}: {exc}",
            source_event=event,
            started_at=started_at,
        )

    if result.get("success") is not True:
        error = result.get("error") or {}

        if isinstance(error, dict):
            error_code = error.get("code", "llm_error")
            error_message = error.get(
                "message",
                "LLM processing failed.",
            )

        else:
            error_code = "llm_error"
            error_message = "LLM processing failed."

        return _publish_failure(
            request_id,
            "llm_recommendation",
            user_id,
            error_code,
            error_message,
            source_event=event,
            started_at=started_at,
        )

    completed = _build_completed_event(
        request_id,
        "llm_recommendation",
        user_id,
        result,
    )

    _publish_result(completed)

    _store_status_in_redis(
        request_id,
        "completed",
        result,
        user_id=user_id,
    )

    # Record successful asynchronous processing.
    _record_processing_activity(
        event=event,
        operation="llm_recommendation",
        status="completed",
        request_id=request_id,
        user_id=user_id,
        started_at=started_at,
    )

    _try_store_ai_result(
        request_id,
        user_id,
        "llm_recommendation",
        result,
    )

    logger.info(
        "llm_recommendation completed request_id=%s conversation_id=%s",
        request_id,
        result.get("conversation_id"),
    )

    return {
        "status": "completed",
        "result": result,
    }


def _try_store_ai_result(request_id, user_id, operation, result):
    """Best-effort storage of AI results in the unstructured data service."""
    base_url = os.getenv(
        "UNSTRUCTURED_DATA_SERVICE_URL",
        "",
    ).rstrip("/")

    if not base_url:
        return

    url = f"{base_url}/api/documents/"

    document = {
        "request_id": request_id,
        "user_id": str(user_id) if user_id is not None else None,
        "operation": operation,
        "result": result,
        "created_at": _utc_now_iso(),
    }

    payload = {
        "document_type": "ai_result",
        "document": document,
    }

    try:
        response = requests.post(
            url,
            json=payload,
            timeout=5,
        )

        if not response.ok:
            logger.warning(
                "Unstructured data store returned %s for request_id=%s",
                response.status_code,
                request_id,
            )

    except Exception:
        logger.warning(
            "Could not store AI result in unstructured service "
            "for request_id=%s",
            request_id,
            exc_info=True,
        )


class HandlerRegistry:

    def __init__(self):
        self._handlers = {}

        self.register(
            "food_recognition",
            handle_food_recognition,
        )

        self.register(
            "llm_recommendation",
            handle_llm_recommendation,
        )

    def register(self, operation, handler):

        if not isinstance(operation, str) or not operation.strip():
            raise ValueError("Operation must be a non-empty string.")

        if not callable(handler):
            raise TypeError("Handler must be callable.")

        if operation in self._handlers:
            raise ValueError(
                f"Handler already registered for operation: {operation}."
            )

        self._handlers[operation] = handler

    def get_handler(self, operation):

        handler = self._handlers.get(operation)

        if handler is None:
            raise HandlerNotRegisteredError(
                f"No handler registered for operation: {operation}."
            )

        return handler

    def dispatch(self, event):

        if not isinstance(event, dict):
            raise ValueError("Invalid event structure.")

        data = event.get("data")

        if not isinstance(data, dict):
            raise ValueError("Invalid event data.")

        operation = data.get("operation")

        handler = self.get_handler(operation)

        return handler(event)


class HandlerNotRegisteredError(Exception):
    pass
