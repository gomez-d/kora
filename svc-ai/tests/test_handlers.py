
"""
Tests for AI messaging handlers (HU-041, HU-042, HU-043, HU-044).
"""

import json
from unittest.mock import MagicMock, patch

import pytest

from app.messaging.handlers import (
    HandlerRegistry,
    handle_food_recognition,
    handle_llm_recommendation,
    HandlerNotRegisteredError,
)
from app.messaging.contracts import (
    AI_PROCESSING_REQUESTED,
    AI_PROCESSING_COMPLETED,
    AI_PROCESSING_FAILED,
)


def build_event(
    operation="food_recognition",
    payload=None,
    request_id="req-123",
    user_id="user-1",
):
    return {
        "event_id": "evt-1",
        "event_type": AI_PROCESSING_REQUESTED,
        "timestamp": "2026-11-30T12:00:00Z",
        "data": {
            "request_id": request_id,
            "user_id": user_id,
            "operation": operation,
            "payload": payload or {},
        },
    }


class TestHandlerRegistry:

    def test_default_handlers_registered(self):
        registry = HandlerRegistry()

        assert registry.get_handler("food_recognition") is not None
        assert registry.get_handler("llm_recommendation") is not None

    def test_unknown_operation_raises(self):
        registry = HandlerRegistry()

        with pytest.raises(HandlerNotRegisteredError):
            registry.get_handler("unknown_op")

    def test_dispatch_calls_handler(self):
        registry = HandlerRegistry()

        event = build_event(
            payload={
                "image_reference": "storage://images/x.jpg"
            }
        )

        with patch(
            "app.messaging.handlers.handle_food_recognition",
            return_value={"status": "completed"},
        ) as mock_handler:

            registry._handlers["food_recognition"] = mock_handler

            result = registry.dispatch(event)

            mock_handler.assert_called_once_with(event)
            assert result["status"] == "completed"


class TestFoodRecognitionHandler:

    @patch("app.messaging.handlers._try_store_ai_result")
    @patch("app.messaging.handlers._store_status_in_redis")
    @patch("app.messaging.handlers._publish_result")
    @patch("app.messaging.handlers._get_ai_service")
    def test_successful_recognition(
        self,
        mock_get_service,
        mock_publish,
        mock_store,
        mock_try_store,
    ):
        mock_ai_service = MagicMock()

        mock_ai_service.process_vision.return_value = {
            "success": True,
            "type": "food_recognition",
            "detections": [
                {
                    "food": "apple",
                    "confidence": 0.92,
                },
                {
                    "food": "banana",
                    "confidence": 0.85,
                },
            ],
        }

        mock_get_service.return_value = mock_ai_service

        event = build_event(
            payload={
                "image_reference": "storage://images/test.jpg"
            }
        )

        with patch(
            "app.messaging.handlers._resolve_image_path"
        ) as mock_path:

            mock_path.return_value.read_bytes.return_value = (
                b"fake-image-bytes"
            )

            result = handle_food_recognition(event)

        assert result["status"] == "completed"

        assert len(result["result"]["detections"]) == 2

        assert result["result"]["confirmed"] is False

        mock_ai_service.process_vision.assert_called_once_with(
            b"fake-image-bytes"
        )

        mock_publish.assert_called_once()

        published_event = mock_publish.call_args[0][0]

        assert published_event["event_type"] == AI_PROCESSING_COMPLETED

        assert published_event["data"]["status"] == "completed"

        mock_try_store.assert_called_once()

    @patch("app.messaging.handlers._store_status_in_redis")
    @patch("app.messaging.handlers._publish_result")
    def test_missing_image_reference(
        self,
        mock_publish,
        mock_store,
    ):
        event = build_event(payload={})

        result = handle_food_recognition(event)

        assert result["status"] == "failed"

        assert result["error"]["code"] == "missing_image_reference"

        published = mock_publish.call_args[0][0]

        assert published["event_type"] == AI_PROCESSING_FAILED

    @patch("app.messaging.handlers._store_status_in_redis")
    @patch("app.messaging.handlers._publish_result")
    def test_image_not_found(
        self,
        mock_publish,
        mock_store,
    ):
        event = build_event(
            payload={
                "image_reference": "storage://images/missing.jpg"
            }
        )

        with patch(
            "app.messaging.handlers._resolve_image_path",
            side_effect=FileNotFoundError("Image not found"),
        ):
            result = handle_food_recognition(event)

        assert result["status"] == "failed"

        assert result["error"]["code"] == "image_load_failed"

        published = mock_publish.call_args[0][0]

        assert published["event_type"] == AI_PROCESSING_FAILED

    @patch("app.messaging.handlers._store_status_in_redis")
    @patch("app.messaging.handlers._publish_result")
    @patch("app.messaging.handlers._get_ai_service")
    def test_vision_failure_publishes_failed_event(
        self,
        mock_get_service,
        mock_publish,
        mock_store,
    ):
        mock_ai_service = MagicMock()

        mock_ai_service.process_vision.return_value = {
            "success": False,
            "type": "food_recognition",
            "detections": [],
            "error": {
                "message": "Vision processing failed"
            },
        }

        mock_get_service.return_value = mock_ai_service

        event = build_event(
            payload={
                "image_reference": "storage://images/test.jpg"
            }
        )

        with patch(
            "app.messaging.handlers._resolve_image_path"
        ) as mock_path:

            mock_path.return_value.read_bytes.return_value = (
                b"fake-image-bytes"
            )

            result = handle_food_recognition(event)

        assert result["status"] == "failed"

        assert result["error"]["code"] == "model_error"

        published = mock_publish.call_args[0][0]

        assert published["event_type"] == AI_PROCESSING_FAILED

        assert published["data"]["status"] == "failed"


class TestLLMRecommendationHandler:

    @patch("app.messaging.handlers._try_store_ai_result")
    @patch("app.messaging.handlers._store_status_in_redis")
    @patch("app.messaging.handlers._publish_result")
    @patch("app.services.llm_service.LLMService")
    def test_successful_llm(
        self,
        mock_service_cls,
        mock_publish,
        mock_store,
        mock_try_store,
    ):
        mock_service = MagicMock()

        mock_service.process.return_value = {
            "success": True,
            "type": "llm",
            "conversation_id": "conv-xyz",
            "response": "Una opción sencilla es avena con fruta.",
            "disclaimer": "Esta información es solo orientativa...",
            "meta": {
                "model_called": True
            },
        }

        mock_service_cls.return_value = mock_service

        event = build_event(
            operation="llm_recommendation",
            payload={
                "prompt": "Suggest a healthy breakfast"
            },
        )

        result = handle_llm_recommendation(event)

        assert result["status"] == "completed"

        assert result["result"]["success"] is True

        assert "disclaimer" in result["result"]

        assert result["result"]["conversation_id"] == "conv-xyz"

        published = mock_publish.call_args[0][0]

        assert published["event_type"] == AI_PROCESSING_COMPLETED

    @patch("app.messaging.handlers._store_status_in_redis")
    @patch("app.messaging.handlers._publish_result")
    def test_missing_prompt(
        self,
        mock_publish,
        mock_store,
    ):
        event = build_event(
            operation="llm_recommendation",
            payload={},
        )

        result = handle_llm_recommendation(event)

        assert result["status"] == "failed"

        assert result["error"]["code"] == "missing_prompt"

    def test_food_recognition_status_preserves_user_id(self):
        from app.messaging.handlers import _store_status_in_redis

        with patch(
            "app.messaging.handlers.redis_client"
        ) as mock_redis:

            _store_status_in_redis(
                "req-123",
                "completed",
                {"detections": []},
                user_id="user-123",
            )

        saved_data = json.loads(
            mock_redis.setex.call_args.args[2]
        )

        assert saved_data["user_id"] == "user-123"

        assert saved_data["status"] == "completed"
