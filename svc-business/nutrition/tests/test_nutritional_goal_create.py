from datetime import date
from decimal import Decimal
import uuid

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from nutrition.models import (
    Goal,
    NutritionalGoal,
    NutritionalProfile,
)
from nutrition.tests.utils import authenticate_test_client


class NutritionalGoalCreateTests(APITestCase):

    def setUp(self):
        self.user_id = uuid.uuid4()
        self.url = "/api/nutritional-goals/"

        self.profile = NutritionalProfile.objects.create(
            user_id=self.user_id,
            sex="MALE",
            weight=Decimal("70.00"),
            height=Decimal("1.75"),
            activity_level="MODERATE",
        )

        self.goal = Goal.objects.get(
            name="WEIGHT_LOSS"
        )

        authenticate_test_client(
            self.client,
            user_id=self.user_id,
            permissions=[
                "nutritional_goals.create_self",
            ],
        )

    def valid_payload(self):
        return {
            "goal_id": str(self.goal.id),
            "calories": "2172.23",
            "protein": "135.76",
            "carbohydrates": "244.38",
            "fat": "72.41",
            "fiber": "30.41",
            "sugar": "25.00",
            "sodium": "2000.00",
            "end_date": (
                timezone.localdate()
                + timezone.timedelta(days=30)
            ).isoformat(),
        }

    def test_create_nutritional_goal(self):
        response = self.client.post(
            self.url,
            self.valid_payload(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        nutritional_goal = NutritionalGoal.objects.get(
            profile=self.profile
        )

        self.assertEqual(
            nutritional_goal.goal,
            self.goal,
        )
        self.assertEqual(
            nutritional_goal.start_date,
            timezone.localdate(),
        )
        self.assertTrue(nutritional_goal.is_active)

        self.assertEqual(
            response.data["start_date"],
            timezone.localdate().isoformat(),
        )

    def test_create_deactivates_previous_goal(self):
        previous_goal = NutritionalGoal.objects.create(
            profile=self.profile,
            goal=self.goal,
            calories=Decimal("2000.00"),
            protein=Decimal("100.00"),
            carbohydrates=Decimal("200.00"),
            fat=Decimal("66.00"),
            fiber=Decimal("28.00"),
            sugar=Decimal("25.00"),
            sodium=Decimal("2000.00"),
            start_date=timezone.localdate() - timezone.timedelta(days=10),
            end_date=timezone.localdate() + timezone.timedelta(days=20),
            is_active=True,
        )

        response = self.client.post(
            self.url,
            self.valid_payload(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        previous_goal.refresh_from_db()

        self.assertFalse(previous_goal.is_active)

        new_goal = NutritionalGoal.objects.get(
            profile=self.profile,
            is_active=True,
        )

        self.assertNotEqual(
            previous_goal.id,
            new_goal.id,
        )

    def test_start_date_is_read_only(self):
        payload = self.valid_payload()
        payload["start_date"] = (
            timezone.localdate() - timezone.timedelta(days=5)
        ).isoformat()

        response = self.client.post(
            self.url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertIn("start_date", response.data["errors"])

    def test_end_date_in_the_past(self):
        payload = self.valid_payload()
        payload["end_date"] = (
            timezone.localdate() - timezone.timedelta(days=1)
        ).isoformat()

        response = self.client.post(
            self.url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_negative_sugar(self):
        payload = self.valid_payload()
        payload["sugar"] = "-1.00"

        response = self.client.post(
            self.url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_zero_calories(self):
        payload = self.valid_payload()
        payload["calories"] = "0.00"

        response = self.client.post(
            self.url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_missing_sugar(self):
        payload = self.valid_payload()
        del payload["sugar"]

        response = self.client.post(
            self.url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_missing_permission(self):
        authenticate_test_client(
            self.client,
            user_id=self.user_id,
            permissions=[],
        )

        response = self.client.post(
            self.url,
            self.valid_payload(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_user_without_profile(self):
        self.profile.delete()

        response = self.client.post(
            self.url,
            self.valid_payload(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )
