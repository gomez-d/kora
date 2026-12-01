"""
Handlers for asynchronous AI processing operations.
"""

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import redis
import requests

from app.clients.redis_client import redis_client
from app.clients.vision_client import VisionClient
from app.clients.llm_client import LLMClient
from app.messaging.contracts import (
    AI_PROCESSING_COMPLETED,
    AI_PROCESSING_FAILED,
    AI_RESULTS_STREAM,
)


logger = logging.getLogger(__name__)


def _utc_now_iso():
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def _build_completed_event(request_id, operation, user_id, result):
    event = {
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
    return event


def _build_failed_event(request_id, operation, user_id, error_code, error_message):
    event = {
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
    return event


def _publish_result(event):
    """Publish a completed or failed event to the results stream."""
    try:
        message = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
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


def _store_status_in_redis(request_id, status, payload=None, user_id=None):
    """
    Store processing status in Redis for quick polling.
    Key: ai:status:{request_id}
    TTL: 24 hours
    """
    key = f"ai:status:{request_id}"
    data = {
    "request_id": request_id,
    "user_id": str(user_id) if user_id is not None else None,
    "status": status,
    "updated_at": _utc_now_iso(),
        }
    if payload is not None:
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
            86400,  # 24h
            json.dumps(data, ensure_ascii=False),
        )
    except redis.RedisError:
        logger.exception("Unable to store status for request_id=%s", request_id)


def _resolve_image_path(image_reference: str) -> Path:
    """
    Convert storage://images/<filename> to a local path under AI_IMAGES_DIR.
    """
    if not image_reference.startswith("storage://images/"):
        raise ValueError(f"Unsupported image reference: {image_reference}")

    filename = image_reference.replace("storage://images/", "", 1)
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        raise ValueError("Invalid image filename.")

    base_dir = Path(
        os.getenv("AI_IMAGES_DIR", "/tmp/kora-images")
    )
    if not base_dir.is_absolute():
        base_dir = (Path(__file__).resolve().parent.parent.parent / base_dir).resolve()

    path = base_dir / filename
    if not path.exists():
        raise FileNotFoundError(f"Image not found: {filename}")
    return path


def handle_food_recognition(event):
    """
    Process a food recognition request:
    1. Load the image from shared storage.
    2. Run the existing VisionClient / ML model.
    3. Publish completed or failed result.
    4. Store status for polling.
    """
    data = event["data"]
    request_id = data["request_id"]
    user_id = data.get("user_id", "")
    payload = data.get("payload", {})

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
        error = {
            "code": "missing_image_reference",
            "message": "payload.image_reference is required.",
        }
        failed = _build_failed_event(
            request_id, "food_recognition", user_id,
            error["code"], error["message"],
        )
        _publish_result(failed)
        _store_status_in_redis(request_id, "failed", error, user_id=user_id)
        return {"status": "failed", "error": error}

    try:
        image_path = _resolve_image_path(image_reference)
        image_bytes = image_path.read_bytes()
    except (ValueError, FileNotFoundError, OSError) as exc:
        error = {
            "code": "image_load_failed",
            "message": str(exc),
        }
        failed = _build_failed_event(
            request_id, "food_recognition", user_id,
            error["code"], error["message"],
        )
        _publish_result(failed)
        _store_status_in_redis(request_id, "failed", error, user_id=user_id)
        return {"status": "failed", "error": error}

    try:
        vision_client = VisionClient()
        analysis = vision_client.analyze(image_bytes)
    except Exception as exc:
        logger.exception("Vision model failed for request_id=%s", request_id)
        error = {
            "code": "model_error",
            "message": f"Vision model error: {type(exc).__name__}",
        }
        failed = _build_failed_event(
            request_id, "food_recognition", user_id,
            error["code"], error["message"],
        )
        _publish_result(failed)
        _store_status_in_redis(request_id, "failed", error, user_id=user_id)
        return {"status": "failed", "error": error}
    detections = analysis.get("detections", []) if isinstance(analysis, dict) else []
    success = analysis.get("success", True) if isinstance(analysis, dict) else True

    result = {
        "success": bool(success),
        "detections": [
            {
                "food": d.get("food"),
                "confidence": float(d.get("confidence", 0)),
            }
            for d in detections
            if isinstance(d, dict) and d.get("food")
        ],
        "image_reference": image_reference,
        "confirmed": False,  # requires user confirmation (HU-045)
    }

    completed = _build_completed_event(
        request_id, "food_recognition", user_id, result
    )
    _publish_result(completed)
    _store_status_in_redis(request_id, "completed", result, user_id=user_id)
    _try_store_ai_result(request_id, user_id, "food_recognition", result)

    logger.info(
        "food_recognition completed request_id=%s detections=%s",
        request_id,
        len(result["detections"]),
    )
    return {"status": "completed", "result": result}


def handle_llm_recommendation(event):
    """
    Process an asynchronous LLM recommendation / conversational request.

    Expected payload keys (all optional except prompt):
    - prompt (str, required)
    - conversation_id (str)
    - user_context (dict)  e.g. sex, age, weight_kg, height_cm, activity_level, goal, dietary_restrictions
    - history (list of {role, content})  – if provided, overrides Redis memory for this call
    - clear_memory (bool)
    """
    from app.services.llm_service import LLMService

    data = event["data"]
    request_id = data["request_id"]
    user_id = data.get("user_id", "")
    payload = data.get("payload", {}) or {}

    logger.info(
        "Handling llm_recommendation request_id=%s user_id=%s",
        request_id,
        user_id,
    )

    _store_status_in_redis(request_id, "processing", user_id=user_id)

    prompt = payload.get("prompt")
    if not prompt or not isinstance(prompt, str) or not prompt.strip():
        error = {
            "code": "missing_prompt",
            "message": "payload.prompt is required and must be a non-empty string.",
        }
        failed = _build_failed_event(
            request_id, "llm_recommendation", user_id,
            error["code"], error["message"],
        )
        _publish_result(failed)
        _store_status_in_redis(request_id, "failed", error, user_id=user_id)
        return {"status": "failed", "error": error}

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
        )
    except Exception as exc:
        logger.exception("LLMService failed for request_id=%s", request_id)
        error = {
            "code": "llm_service_error",
            "message": f"{type(exc).__name__}: {exc}",
        }
        failed = _build_failed_event(
            request_id, "llm_recommendation", user_id,
            error["code"], error["message"],
        )
        _publish_result(failed)
        _store_status_in_redis(request_id, "failed", error, user_id=user_id)
        return {"status": "failed", "error": error}

    if not result.get("success"):
        error = result.get("error") or {
            "code": "llm_error",
            "message": "LLM processing failed.",
        }
        failed = _build_failed_event(
            request_id, "llm_recommendation", user_id,
            error.get("code", "llm_error"),
            error.get("message", "LLM processing failed."),
        )
        _publish_result(failed)
        _store_status_in_redis(request_id, "failed", error, user_id=user_id)
        return {"status": "failed", "error": error}
    completed = _build_completed_event(
        request_id, "llm_recommendation", user_id, result
    )
    _publish_result(completed)
    _store_status_in_redis(request_id, "completed", result, user_id=user_id)
    _try_store_ai_result(request_id, user_id, "llm_recommendation", result)

    logger.info(
        "llm_recommendation completed request_id=%s conversation_id=%s",
        request_id,
        result.get("conversation_id"),
    )
    return {"status": "completed", "result": result}


def _try_store_ai_result(request_id, user_id, operation, result):
    """Best-effort storage of AI results in the unstructured data service."""
    base_url = os.getenv("UNSTRUCTURED_DATA_SERVICE_URL", "").rstrip("/")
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
        response = requests.post(url, json=payload, timeout=5)
        if not response.ok:
            logger.warning(
                "Unstructured data store returned %s for request_id=%s",
                response.status_code,
                request_id,
            )
    except Exception:
        logger.warning(
            "Could not store AI result in unstructured service for request_id=%s",
            request_id,
            exc_info=True,
        )


class HandlerRegistry:
    def __init__(self):
        self._handlers = {}
        self.register("food_recognition", handle_food_recognition)
        self.register("llm_recommendation", handle_llm_recommendation)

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
        operation = event["data"]["operation"]
        handler = self.get_handler(operation)
        return handler(event)


class HandlerNotRegisteredError(Exception):
    pass
