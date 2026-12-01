
"""
Tests for asynchronous food recognition and LLM flows (HU-041 to HU-045).
"""

import json
import os
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.test import APIClient


class FakeUser:
    def __init__(self):
        self.user_id = "user-test-1"
        self.is_authenticated = True
        self.permissions = [
            "food_recognition.create_self",
        ]


@override_settings(
    AI_IMAGES_DIR="/tmp/kora-test-images",
    REDIS_URL="redis://localhost:6379/15",
)
class FoodRecognitionAsyncTests(TestCase):

    def setUp(self):
        self.client = APIClient()
        self.user = FakeUser()
        self.client.force_authenticate(user=self.user)

    @patch("nutrition.recognition.publish_event")
    @patch("nutrition.recognition.redis_client")
    def test_food_recognition_accepts_image_and_returns_202(
        self, mock_redis, mock_publish
    ):
        os.makedirs("/tmp/kora-test-images", exist_ok=True)

        image = SimpleUploadedFile(
            "apple.jpg",
            b"\xff\xd8\xff\xe0" + b"fakejpegdata",
            content_type="image/jpeg",
        )

        mock_publish.return_value = "1-0"

        response = self.client.post(
            reverse("food-recognition"),
            {"image": image},
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_202_ACCEPTED,
            response.content.decode(),
        )

        data = response.json()

        self.assertIn("request_id", data)
        self.assertEqual(data["status"], "processing")
        mock_publish.assert_called_once()

    
    @patch("nutrition.recognition.redis_client")
    def test_status_endpoint_returns_completed(self, mock_redis):
        request_id = "req-abc"

        mock_redis.get.return_value = json.dumps(
            {
                "request_id": request_id,
                "user_id": self.user.user_id,
                "status": "completed",
                "updated_at": "2026-11-30T12:00:00Z",
                "result": {
                    "success": True,
                    "detections": [
                        {"food": "apple", "confidence": 0.9}
                    ],
                    "confirmed": False,
                },
                "error": None,
            }
        )

        response = self.client.get(
            reverse(
                "ai-request-status",
                kwargs={"request_id": request_id},
            )
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.content.decode(),
        )

        data = response.json()

        self.assertTrue(data["success"])
        self.assertEqual(data["status"], "completed")
        self.assertEqual(len(data["result"]["detections"]), 1)



    @patch("nutrition.recognition.redis_client")
    def test_confirm_foods(self, mock_redis):
        request_id = "req-confirm"

        stored = {
            "request_id": request_id,
            "user_id": self.user.user_id,
            "status": "completed",
            "updated_at": "2026-11-30T12:00:00Z",
            "result": {
                "success": True,
                "detections": [
                    {"food": "apple", "confidence": 0.9},
                    {"food": "orange", "confidence": 0.7},
                ],
                "confirmed": False,
            },
            "error": None,
        }

        mock_redis.get.return_value = json.dumps(stored)

        response = self.client.post(
            reverse(
                "food-recognition-confirm",
                kwargs={"request_id": request_id},
            ),
            {
                "action": "confirm",
                "confirmed_foods": [
                    {"food": "apple", "confidence": 0.9}
                ],
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.content.decode(),
        )

        data = response.json()

        self.assertTrue(data["success"])
        self.assertTrue(data["confirmed"])
        self.assertEqual(len(data["confirmed_foods"]), 1)


    @patch("nutrition.recognition.publish_event")
    @patch("nutrition.recognition.redis_client")
    def test_llm_async_request(self, mock_redis, mock_publish):
        mock_publish.return_value = "2-0"

        response = self.client.post(
            reverse("llm-recommendation-async"),
            {"prompt": "Suggest a healthy dinner"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_202_ACCEPTED,
            response.content.decode(),
        )

        data = response.json()

        self.assertIn("request_id", data)
        self.assertEqual(data["status"], "processing")
        mock_publish.assert_called_once()

    @patch("nutrition.recognition.redis_client")
    def test_user_cannot_access_another_users_request_status(
        self, mock_redis
    ):
        request_id = "req-other-user"

        mock_redis.get.return_value = json.dumps({
            "request_id": request_id,
            "user_id": "another-user-123",
            "status": "completed",
            "updated_at": "2026-11-30T12:00:00Z",
            "result": {
                "detections": [
                    {"food": "apple", "confidence": 0.9}
                ]
            },
            "error": None,
        })

        response = self.client.get(
            reverse(
                "ai-request-status",
                kwargs={"request_id": request_id},
            )
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    @patch("nutrition.recognition.redis_client")
    def test_user_cannot_confirm_another_users_foods(
        self, mock_redis
    ):
        request_id = "req-other-user"

        mock_redis.get.return_value = json.dumps({
            "request_id": request_id,
            "user_id": "another-user-123",
            "status": "completed",
            "updated_at": "2026-11-30T12:00:00Z",
            "result": {
                "detections": [
                    {"food": "apple", "confidence": 0.9}
                ],
                "confirmed": False,
            },
            "error": None,
        })

        response = self.client.post(
            reverse(
                "food-recognition-confirm",
                kwargs={"request_id": request_id},
            ),
            {
                "action": "confirm",
                "confirmed_foods": [
                    {"food": "apple", "confidence": 0.9}
                ],
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        mock_redis.setex.assert_not_called()