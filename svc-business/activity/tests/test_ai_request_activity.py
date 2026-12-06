"""Integration tests for Business AI request activity events."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import redis

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings

from rest_framework.test import (
    APIRequestFactory,
    force_authenticate,
)

from nutrition.recognition import (
    FoodRecognitionView,
    FoodRecognitionConfirmView,
    LLMRecommendationAsyncView,
    AIRequestStatusView,
)


class AIRequestActivityTests(SimpleTestCase):

    def setUp(self):
        self.factory = APIRequestFactory()
        self.user_id = str(uuid4())
        self.request_id = str(uuid4())

        self.user = SimpleNamespace(
            user_id=self.user_id,
            roles=["USER"],
            permissions=[
                "food_recognition.create_self",
            ],
            is_authenticated=True,
        )

        self.temporary_directory = TemporaryDirectory()

        self.addCleanup(
            self.temporary_directory.cleanup
        )

        settings_override = override_settings(
            AI_IMAGES_DIR=Path(
                self.temporary_directory.name
            )
        )

        settings_override.enable()
        self.addCleanup(settings_override.disable)

        redis_patcher = patch(
            "nutrition.recognition.redis_client"
        )

        self.mock_redis = redis_patcher.start()
        self.addCleanup(redis_patcher.stop)

        self.mock_redis.setex.return_value = True

        self.pipeline = (
            self.mock_redis.pipeline.return_value
            .__enter__.return_value
        )

        self.pipeline.execute.return_value = [True]

        publisher_patcher = patch(
            "nutrition.recognition.publish_event",
            return_value="1730000000000-0",
        )

        self.mock_publisher = publisher_patcher.start()
        self.addCleanup(publisher_patcher.stop)

        delivery_patcher = patch(
            "activity.event_service.send_activity_event",
            return_value={
                "success": True,
                "code": "activity_event_created",
                "status_code": 201,
            },
        )

        self.mock_delivery = delivery_patcher.start()
        self.addCleanup(delivery_patcher.stop)

    def execute_request(
        self,
        view,
        data=None,
        method="post",
        request_format="json",
        authenticated=True,
        **kwargs,
    ):
        """Execute a view while preserving permission checks."""

        request_method = getattr(
            self.factory,
            method,
        )

        request = request_method(
            "/",
            data=data or {},
            format=request_format,
        )

        if authenticated:
            force_authenticate(
                request,
                user=self.user,
            )

        return view.as_view()(request, **kwargs)

    def image_payload(self, content_type="image/jpeg"):
        """Create a synthetic uploaded image."""

        return {
            "image": SimpleUploadedFile(
                "food.jpg",
                b"synthetic-image-content",
                content_type=content_type,
            ),
        }

    def recognition_status(
        self,
        previous_action=None,
        owner=None,
        current_status="completed",
    ):
        """Build a synthetic recognition status document."""

        result = {
            "detections": [
                {
                    "food": "APPLE",
                    "confidence": 0.95,
                }
            ],
        }

        if previous_action is not None:
            result["user_action"] = previous_action

            result["confirmed"] = (
                previous_action == "confirmed"
            )

            result["confirmed_foods"] = (
                result["detections"]
                if previous_action == "confirmed"
                else []
            )

        return json.dumps({
            "request_id": self.request_id,
            "user_id": (
                owner
                if owner is not None
                else self.user_id
            ),
            "status": current_status,
            "result": result,
            "error": None,
        })

    def prepare_recognition(self, **kwargs):
        self.pipeline.get.return_value = (
            self.recognition_status(**kwargs)
        )

    def assert_activity_event(
        self,
        event,
        request_id,
    ):
        """Verify the generated activity document."""

        self.mock_delivery.assert_called_once()

        document = self.mock_delivery.call_args.args[0]

        self.assertEqual(document["event"], event)

        self.assertEqual(
            document["category"],
            "ai_request_activity",
        )

        self.assertEqual(
            document["service"],
            "svc-business",
        )

        self.assertEqual(
            document["actor_id"],
            self.user_id,
        )

        self.assertEqual(
            document["data"],
            {
                "user_id": self.user_id,
                "request_id": str(request_id),
            },
        )

    # Food recognition request activity

    def test_food_recognition_requested(self):
        response = self.execute_request(
            FoodRecognitionView,
            self.image_payload(),
            request_format="multipart",
        )

        self.assertEqual(response.status_code, 202)
        self.mock_publisher.assert_called_once()

        published_event = (
            self.mock_publisher.call_args.args[0]
        )

        request_id = response.data["request_id"]

        self.assertEqual(
            published_event["data"]["request_id"],
            request_id,
        )

        self.assert_activity_event(
            "food_recognition_requested",
            request_id,
        )

    def test_missing_image_does_not_generate_event(self):
        response = self.execute_request(
            FoodRecognitionView,
            request_format="multipart",
        )

        self.assertEqual(response.status_code, 400)
        self.mock_publisher.assert_not_called()
        self.mock_delivery.assert_not_called()

    def test_unsupported_image_does_not_generate_event(self):
        response = self.execute_request(
            FoodRecognitionView,
            self.image_payload("application/pdf"),
            request_format="multipart",
        )

        self.assertEqual(response.status_code, 400)
        self.mock_publisher.assert_not_called()
        self.mock_delivery.assert_not_called()

    def test_failed_recognition_publication_does_not_generate_event(self):
        self.mock_publisher.side_effect = (
            redis.ConnectionError("Synthetic Redis failure")
        )

        response = self.execute_request(
            FoodRecognitionView,
            self.image_payload(),
            request_format="multipart",
        )

        self.assertEqual(response.status_code, 503)
        self.mock_delivery.assert_not_called()

    def test_recognition_initial_status_failure_allows_activity(self):
        self.mock_redis.setex.side_effect = (
            redis.ConnectionError("Synthetic Redis failure")
        )

        response = self.execute_request(
            FoodRecognitionView,
            self.image_payload(),
            request_format="multipart",
        )

        self.assertEqual(response.status_code, 202)
        self.mock_publisher.assert_called_once()

        self.assert_activity_event(
            "food_recognition_requested",
            response.data["request_id"],
        )

    # Food recognition confirmation activity

    def test_food_recognition_confirmed(self):
        self.prepare_recognition()

        response = self.execute_request(
            FoodRecognitionConfirmView,
            {"action": "confirm"},
            request_id=self.request_id,
        )

        self.assertEqual(response.status_code, 200)

        self.pipeline.watch.assert_called_once_with(
            f"ai:status:{self.request_id}"
        )

        self.pipeline.multi.assert_called_once()
        self.pipeline.execute.assert_called_once()

        self.assertTrue(response.data["confirmed"])

        self.assert_activity_event(
            "food_recognition_confirmed",
            self.request_id,
        )

    def test_food_recognition_rejected(self):
        self.prepare_recognition()

        response = self.execute_request(
            FoodRecognitionConfirmView,
            {"action": "reject"},
            request_id=self.request_id,
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["confirmed"])

        self.pipeline.execute.assert_called_once()

        self.assert_activity_event(
            "food_recognition_rejected",
            self.request_id,
        )

    def test_rejection_after_confirmation(self):
        self.prepare_recognition(
            previous_action="confirmed"
        )

        response = self.execute_request(
            FoodRecognitionConfirmView,
            {"action": "reject"},
            request_id=self.request_id,
        )

        self.assertEqual(response.status_code, 200)

        self.assert_activity_event(
            "food_recognition_rejected",
            self.request_id,
        )

    def test_repeated_confirmation_does_not_generate_event(self):
        self.prepare_recognition(
            previous_action="confirmed"
        )

        response = self.execute_request(
            FoodRecognitionConfirmView,
            {"action": "confirm"},
            request_id=self.request_id,
        )

        self.assertEqual(response.status_code, 409)
        self.pipeline.execute.assert_not_called()
        self.mock_delivery.assert_not_called()

    def test_previously_rejected_recognition_does_not_generate_event(self):
        self.prepare_recognition(
            previous_action="rejected"
        )

        response = self.execute_request(
            FoodRecognitionConfirmView,
            {"action": "confirm"},
            request_id=self.request_id,
        )

        self.assertEqual(response.status_code, 409)
        self.pipeline.execute.assert_not_called()
        self.mock_delivery.assert_not_called()

    def test_recognition_ownership_is_enforced(self):
        self.prepare_recognition(
            owner=str(uuid4())
        )

        response = self.execute_request(
            FoodRecognitionConfirmView,
            {"action": "confirm"},
            request_id=self.request_id,
        )

        self.assertEqual(response.status_code, 403)
        self.pipeline.execute.assert_not_called()
        self.mock_delivery.assert_not_called()

    def test_unfinished_recognition_does_not_generate_event(self):
        self.prepare_recognition(
            current_status="processing"
        )

        response = self.execute_request(
            FoodRecognitionConfirmView,
            {"action": "confirm"},
            request_id=self.request_id,
        )

        self.assertEqual(response.status_code, 409)
        self.pipeline.execute.assert_not_called()
        self.mock_delivery.assert_not_called()

    def test_invalid_confirmation_action_does_not_generate_event(self):
        self.prepare_recognition()

        response = self.execute_request(
            FoodRecognitionConfirmView,
            {"action": "invalid"},
            request_id=self.request_id,
        )

        self.assertEqual(response.status_code, 400)
        self.pipeline.execute.assert_not_called()
        self.mock_delivery.assert_not_called()

    def test_empty_confirmed_foods_does_not_generate_event(self):
        self.prepare_recognition()

        response = self.execute_request(
            FoodRecognitionConfirmView,
            {
                "action": "confirm",
                "confirmed_foods": [],
            },
            request_id=self.request_id,
        )

        self.assertEqual(response.status_code, 400)
        self.pipeline.execute.assert_not_called()
        self.mock_delivery.assert_not_called()

    def test_concurrent_update_does_not_generate_event(self):
        self.prepare_recognition()

        self.pipeline.execute.side_effect = (
            redis.WatchError(
                "Synthetic concurrent modification"
            )
        )

        response = self.execute_request(
            FoodRecognitionConfirmView,
            {"action": "confirm"},
            request_id=self.request_id,
        )

        self.assertEqual(response.status_code, 409)

        self.assertEqual(
            response.data["code"],
            "concurrent_status_update",
        )

        self.mock_delivery.assert_not_called()

    def test_failed_status_update_does_not_generate_event(self):
        self.prepare_recognition()

        self.pipeline.execute.side_effect = (
            redis.ConnectionError(
                "Synthetic Redis failure"
            )
        )

        response = self.execute_request(
            FoodRecognitionConfirmView,
            {"action": "reject"},
            request_id=self.request_id,
        )

        self.assertEqual(response.status_code, 503)
        self.mock_delivery.assert_not_called()

    def test_unconfirmed_redis_write_does_not_generate_event(self):
        self.prepare_recognition()

        self.pipeline.execute.return_value = [False]

        response = self.execute_request(
            FoodRecognitionConfirmView,
            {"action": "confirm"},
            request_id=self.request_id,
        )

        self.assertEqual(response.status_code, 503)
        self.mock_delivery.assert_not_called()

    def test_activity_delivery_occurs_after_redis_write(self):
        self.prepare_recognition()

        def execute_transaction():
            self.mock_delivery.assert_not_called()
            return [True]

        self.pipeline.execute.side_effect = (
            execute_transaction
        )

        response = self.execute_request(
            FoodRecognitionConfirmView,
            {"action": "confirm"},
            request_id=self.request_id,
        )

        self.assertEqual(response.status_code, 200)

        self.assert_activity_event(
            "food_recognition_confirmed",
            self.request_id,
        )

    # LLM recommendation activity

    def test_llm_recommendation_requested(self):
        response = self.execute_request(
            LLMRecommendationAsyncView,
            {
                "prompt": "Synthetic nutritional question",
                "user_context": {
                    "weight_kg": 65,
                },
            },
        )

        self.assertEqual(response.status_code, 202)
        self.mock_publisher.assert_called_once()

        published_event = (
            self.mock_publisher.call_args.args[0]
        )

        request_id = response.data["request_id"]

        self.assertEqual(
            published_event["data"]["request_id"],
            request_id,
        )

        self.assert_activity_event(
            "llm_recommendation_requested",
            request_id,
        )

    def test_empty_prompt_does_not_generate_event(self):
        response = self.execute_request(
            LLMRecommendationAsyncView,
            {"prompt": "   "},
        )

        self.assertEqual(response.status_code, 400)
        self.mock_publisher.assert_not_called()
        self.mock_delivery.assert_not_called()

    def test_failed_llm_publication_does_not_generate_event(self):
        self.mock_publisher.side_effect = (
            redis.ConnectionError(
                "Synthetic Redis failure"
            )
        )

        response = self.execute_request(
            LLMRecommendationAsyncView,
            {"prompt": "Synthetic question"},
        )

        self.assertEqual(response.status_code, 503)
        self.mock_delivery.assert_not_called()

    def test_llm_initial_status_failure_allows_activity(self):
        self.mock_redis.setex.side_effect = (
            redis.ConnectionError(
                "Synthetic Redis failure"
            )
        )

        response = self.execute_request(
            LLMRecommendationAsyncView,
            {"prompt": "Synthetic question"},
        )

        self.assertEqual(response.status_code, 202)

        self.assert_activity_event(
            "llm_recommendation_requested",
            response.data["request_id"],
        )

    # Authorization, read-only operations and delivery failure

    def test_unauthenticated_request_does_not_generate_event(self):
        response = self.execute_request(
            LLMRecommendationAsyncView,
            {"prompt": "Synthetic question"},
            authenticated=False,
        )

        self.assertEqual(response.status_code, 401)
        self.mock_publisher.assert_not_called()
        self.mock_delivery.assert_not_called()

    def test_missing_permission_does_not_generate_event(self):
        self.user.permissions = []

        response = self.execute_request(
            LLMRecommendationAsyncView,
            {"prompt": "Synthetic question"},
        )

        self.assertEqual(response.status_code, 403)
        self.mock_publisher.assert_not_called()
        self.mock_delivery.assert_not_called()

    def test_status_query_does_not_generate_event(self):
        self.mock_redis.get.return_value = (
            self.recognition_status()
        )

        response = self.execute_request(
            AIRequestStatusView,
            method="get",
            request_id=self.request_id,
        )

        self.assertEqual(response.status_code, 200)
        self.mock_delivery.assert_not_called()

    def test_activity_delivery_failure_preserves_published_request(self):
        self.mock_delivery.return_value = {
            "success": False,
            "error": "service_unavailable",
        }

        response = self.execute_request(
            LLMRecommendationAsyncView,
            {"prompt": "Synthetic question"},
        )

        self.assertEqual(response.status_code, 202)
        self.mock_publisher.assert_called_once()
        self.mock_delivery.assert_called_once()

    def test_activity_delivery_failure_preserves_confirmation(self):
        self.prepare_recognition()

        self.mock_delivery.return_value = {
            "success": False,
            "error": "service_unavailable",
        }

        response = self.execute_request(
            FoodRecognitionConfirmView,
            {"action": "confirm"},
            request_id=self.request_id,
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["confirmed"])

        self.pipeline.execute.assert_called_once()
        self.mock_delivery.assert_called_once()