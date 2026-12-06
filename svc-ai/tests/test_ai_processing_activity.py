
"""Test activity integration in synchronous and asynchronous AI processing."""

import unittest

from unittest.mock import Mock, patch
from uuid import UUID, uuid4

import redis

from app.services.ai_service import AIService
from app.messaging import handlers


class ProcessingActivityAssertions:
    """Shared assertions for AI processing activity."""

    def assert_lifecycle(
        self,
        activity,
        operation,
        status,
        mode,
        user_id,
        request_id=None,
        error_code=None,
        source_event_id=None,
    ):
        self.assertEqual(activity.call_count, 2)

        started, terminal = [
            call.kwargs
            for call in activity.call_args_list
        ]

        self.assertEqual(
            started["event"],
            f"{operation}_started",
        )

        self.assertEqual(
            terminal["event"],
            f"{operation}_{status}",
        )

        generated_request_id = started["data"]["request_id"]

        UUID(generated_request_id)

        if request_id is not None:
            self.assertEqual(
                generated_request_id,
                request_id,
            )

        expected_actor = user_id if mode == "sync" else None

        for document in (started, terminal):
            self.assertEqual(
                document["actor_id"],
                expected_actor,
            )

            self.assertEqual(
                document["data"]["request_id"],
                generated_request_id,
            )

            self.assertEqual(
                document["data"]["processing_mode"],
                mode,
            )

            self.assertEqual(
                document["data"]["user_id"],
                user_id,
            )

            if source_event_id is not None:
                self.assertEqual(
                    document["metadata"]["source_event_id"],
                    source_event_id,
                )

        self.assertNotIn(
            "duration_ms",
            started["metadata"],
        )

        self.assertIs(
            type(terminal["metadata"]["duration_ms"]),
            int,
        )

        self.assertGreaterEqual(
            terminal["metadata"]["duration_ms"],
            0,
        )

        expected_fields = {
            "request_id",
            "processing_mode",
            "user_id",
        }

        self.assertEqual(
            set(started["data"]),
            expected_fields,
        )

        if error_code is not None:
            expected_fields.add("error_code")

            self.assertEqual(
                terminal["data"]["error_code"],
                error_code,
            )

        self.assertEqual(
            set(terminal["data"]),
            expected_fields,
        )

        return generated_request_id


class SynchronousProcessingActivityTests(
    ProcessingActivityAssertions,
    unittest.TestCase,
):
    """Test activity emitted by the synchronous AI facade."""

    def setUp(self):
        self.user_id = str(uuid4())
        self.vision_client = Mock()
        self.llm_service = Mock()

        self.llm_service.llm.model = "test-model"

        client_patcher = patch(
            "app.services.ai_service.UnstructuredDataClient"
        )

        self.storage_client = client_patcher.start()
        self.addCleanup(client_patcher.stop)

        activity_patcher = patch(
            "app.services.ai_service.record_activity_event"
        )

        self.activity = activity_patcher.start()
        self.addCleanup(activity_patcher.stop)

        self.service = AIService(
            vision_client=self.vision_client,
            llm_service=self.llm_service,
        )

        self.storage = self.storage_client.return_value

        self.storage.create_document.return_value = {
            "success": True,
        }

        self.storage.update_processing_status.return_value = {
            "success": True,
        }

        self.vision_client.analyze.return_value = {
            "success": True,
            "detections": [
                {
                    "food": "apple",
                    "confidence": 0.95,
                },
            ],
        }

        self.llm_service.process.return_value = {
            "success": True,
            "type": "llm",
            "response": "Synthetic nutritional response.",
            "conversation_id": str(uuid4()),
        }

    def test_vision_success(self):
        result = self.service.process_vision(
            b"synthetic-image",
            user_id=self.user_id,
        )

        self.assertTrue(result["success"])

        request_id = self.assert_lifecycle(
            self.activity,
            "food_recognition",
            "completed",
            "sync",
            self.user_id,
        )

        document = self.storage.create_document.call_args.args[1]

        self.assertEqual(
            document["request_id"],
            request_id,
        )

    def test_vision_failure(self):
        self.vision_client.analyze.side_effect = RuntimeError(
            "Synthetic model error."
        )

        result = self.service.process_vision(
            b"synthetic-image",
            user_id=self.user_id,
        )

        self.assertFalse(result["success"])

        self.assert_lifecycle(
            self.activity,
            "food_recognition",
            "failed",
            "sync",
            self.user_id,
            error_code="model_error",
        )

    def test_invalid_vision_detections(self):
        self.vision_client.analyze.return_value = {
            "success": True,
            "detections": [
                {
                    "food": "apple",
                    "confidence": 2.0,
                },
            ],
        }

        result = self.service.process_vision(
            b"synthetic-image",
            user_id=self.user_id,
        )

        self.assertFalse(result["success"])

        self.assert_lifecycle(
            self.activity,
            "food_recognition",
            "failed",
            "sync",
            self.user_id,
            error_code="unexpected_error",
        )

    def test_vision_activity_can_be_disabled(self):
        result = self.service.process_vision(
            b"synthetic-image",
            track_activity=False,
        )

        self.assertTrue(result["success"])
        self.activity.assert_not_called()

    def test_llm_success(self):
        result = self.service.process_llm(
            "Suggest a healthy breakfast.",
            user_id=self.user_id,
        )

        self.assertTrue(result["success"])

        request_id = self.assert_lifecycle(
            self.activity,
            "llm_recommendation",
            "completed",
            "sync",
            self.user_id,
        )

        arguments = self.llm_service.process.call_args.kwargs

        self.assertEqual(
            arguments["request_id"],
            request_id,
        )

        self.assertEqual(
            arguments["processing_mode"],
            "sync",
        )

    def test_llm_failure(self):
        self.llm_service.process.side_effect = RuntimeError(
            "Synthetic LLM error."
        )

        result = self.service.process_llm(
            "Suggest a healthy breakfast.",
            user_id=self.user_id,
        )

        self.assertFalse(result["success"])

        self.assert_lifecycle(
            self.activity,
            "llm_recommendation",
            "failed",
            "sync",
            self.user_id,
            error_code="llm_service_error",
        )

    def test_invalid_llm_response(self):
        self.llm_service.process.return_value = {
            "success": True,
            "response": "",
        }

        result = self.service.process_llm(
            "Suggest a healthy breakfast.",
            user_id=self.user_id,
        )

        self.assertFalse(result["success"])

        self.assert_lifecycle(
            self.activity,
            "llm_recommendation",
            "failed",
            "sync",
            self.user_id,
            error_code="unexpected_error",
        )

    def test_activity_failure_does_not_interrupt_processing(self):
        self.activity.side_effect = RuntimeError(
            "Synthetic activity delivery error."
        )

        result = self.service.process_llm(
            "Suggest a healthy breakfast.",
            user_id=self.user_id,
        )

        self.assertTrue(result["success"])
        self.assertEqual(self.activity.call_count, 2)

    def test_persistence_failure_does_not_prevent_activity(self):
        self.storage.create_document.return_value = {
            "success": False,
        }

        result = self.service.process_llm(
            "Suggest a healthy breakfast.",
            user_id=self.user_id,
        )

        self.assertTrue(result["success"])

        self.assert_lifecycle(
            self.activity,
            "llm_recommendation",
            "completed",
            "sync",
            self.user_id,
        )

        self.storage.update_processing_status.assert_not_called()


class AsynchronousProcessingActivityTests(
    ProcessingActivityAssertions,
    unittest.TestCase,
):
    """Test activity emitted by asynchronous processing handlers."""

    def setUp(self):
        self.user_id = str(uuid4())
        self.request_id = str(uuid4())
        self.source_event_id = str(uuid4())

        self.activity = self.start_patch(
            "app.messaging.handlers.record_activity_event"
        )

        self.publish_result = self.start_patch(
            "app.messaging.handlers._publish_result"
        )

        self.start_patch(
            "app.messaging.handlers._store_status_in_redis"
        )

        self.start_patch(
            "app.messaging.handlers._try_store_ai_result"
        )

        self.ai_service = self.start_patch(
            "app.messaging.handlers._get_ai_service"
        ).return_value

        self.llm_service = self.start_patch(
            "app.services.llm_service.LLMService"
        ).return_value

        image_path = self.start_patch(
            "app.messaging.handlers._resolve_image_path"
        ).return_value

        image_path.read_bytes.return_value = b"synthetic-image"

        self.ai_service.process_vision.return_value = {
            "success": True,
            "detections": [
                {
                    "food": "apple",
                    "confidence": 0.95,
                },
            ],
        }

        self.llm_service.process.return_value = {
            "success": True,
            "type": "llm",
            "response": "Synthetic nutritional response.",
            "conversation_id": str(uuid4()),
        }

    def start_patch(self, target):
        patcher = patch(target)

        result = patcher.start()

        self.addCleanup(patcher.stop)

        return result

    def build_event(self, operation, payload):
        return {
            "event_id": self.source_event_id,
            "data": {
                "request_id": self.request_id,
                "user_id": self.user_id,
                "operation": operation,
                "payload": payload,
            },
        }

    def assert_async_lifecycle(
        self,
        operation,
        status,
        error_code=None,
    ):
        return self.assert_lifecycle(
            self.activity,
            operation,
            status,
            "async",
            self.user_id,
            request_id=self.request_id,
            error_code=error_code,
            source_event_id=self.source_event_id,
        )

    def test_food_recognition_success(self):
        event = self.build_event(
            "food_recognition",
            {
                "image_reference": "storage://images/test.jpg",
            },
        )

        result = handlers.handle_food_recognition(event)

        self.assertEqual(result["status"], "completed")

        self.assert_async_lifecycle(
            "food_recognition",
            "completed",
        )

        self.ai_service.process_vision.assert_called_once_with(
            b"synthetic-image",
            track_activity=False,
        )

        self.publish_result.assert_called_once()

    def test_food_recognition_missing_image(self):
        event = self.build_event(
            "food_recognition",
            {},
        )

        result = handlers.handle_food_recognition(event)

        self.assertEqual(result["status"], "failed")

        self.assert_async_lifecycle(
            "food_recognition",
            "failed",
            error_code="missing_image_reference",
        )

        self.ai_service.process_vision.assert_not_called()

    def test_llm_recommendation_success(self):
        event = self.build_event(
            "llm_recommendation",
            {
                "prompt": "Suggest a healthy breakfast.",
            },
        )

        result = handlers.handle_llm_recommendation(event)

        self.assertEqual(result["status"], "completed")

        self.assert_async_lifecycle(
            "llm_recommendation",
            "completed",
        )

        arguments = self.llm_service.process.call_args.kwargs

        self.assertEqual(
            arguments["request_id"],
            self.request_id,
        )

        self.assertEqual(
            arguments["processing_mode"],
            "async",
        )

    def test_llm_recommendation_missing_prompt(self):
        event = self.build_event(
            "llm_recommendation",
            {},
        )

        result = handlers.handle_llm_recommendation(event)

        self.assertEqual(result["status"], "failed")

        self.assert_async_lifecycle(
            "llm_recommendation",
            "failed",
            error_code="missing_prompt",
        )

        self.llm_service.process.assert_not_called()

    def test_publication_failure_does_not_emit_terminal_activity(self):
        self.publish_result.side_effect = redis.RedisError(
            "Synthetic Redis error."
        )

        event = self.build_event(
            "llm_recommendation",
            {
                "prompt": "Suggest a healthy breakfast.",
            },
        )

        with self.assertRaises(redis.RedisError):
            handlers.handle_llm_recommendation(event)

        self.activity.assert_called_once()

        self.assertEqual(
            self.activity.call_args.kwargs["event"],
            "llm_recommendation_started",
        )

    def test_activity_failure_does_not_interrupt_handler(self):
        self.activity.side_effect = RuntimeError(
            "Synthetic activity delivery error."
        )

        event = self.build_event(
            "llm_recommendation",
            {
                "prompt": "Suggest a healthy breakfast.",
            },
        )

        result = handlers.handle_llm_recommendation(event)

        self.assertEqual(result["status"], "completed")
        self.assertEqual(self.activity.call_count, 2)
        self.publish_result.assert_called_once()


if __name__ == "__main__":
    unittest.main()