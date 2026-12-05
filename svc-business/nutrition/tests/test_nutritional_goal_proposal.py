
from datetime import date
from decimal import Decimal
import uuid
from unittest.mock import patch

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from nutrition.models import (
    Goal,
    NutritionalGoal,
    NutritionalProfile,
)
from nutrition.tests.utils import authenticate_test_client


class NutritionalGoalProposalTests(APITestCase):

    def setUp(self):
        self.user_id = uuid.uuid4()
        self.url = "/api/nutritional-goals/proposal/"

        self.profile = NutritionalProfile.objects.create(
            user_id=self.user_id,
            sex="MALE",
            weight=Decimal("70.00"),
            height=Decimal("1.75"),
            activity_level="MODERATE",
        )

        self.goals = {
            "WEIGHT_LOSS": Goal.objects.get(
                name="WEIGHT_LOSS"
            ),
            "WEIGHT_MAINTENANCE": Goal.objects.get(
                name="WEIGHT_MAINTENANCE"
            ),
            "WEIGHT_GAIN": Goal.objects.get(
                name="WEIGHT_GAIN"
            ),
            "HEALTHY_EATING": Goal.objects.get(
                name="HEALTHY_EATING"
            ),
        }

        authenticate_test_client(
            self.client,
            user_id=self.user_id,
            permissions=[
                "nutritional_goals.propose_self",
                "users.read_self",
            ],
        )

    def post_proposal(self, goal_name, date_of_birth=None):
        if date_of_birth is None:
            date_of_birth = date(
                timezone.localdate().year - 30,
                1,
                1,
            ).isoformat()

        with patch(
            "nutrition.views.get_user_details",
            return_value={
                "date_of_birth": date_of_birth,
            },
        ):
            return self.client.post(
                self.url,
                {
                    "goal_id": str(self.goals[goal_name].id),
                },
                format="json",
            )

    def test_weight_loss_proposal(self):
        response = self.post_proposal("WEIGHT_LOSS")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(response.data["goal"], "WEIGHT_LOSS")
        self.assertEqual(response.data["calories"], "2172.23")

    def test_weight_maintenance_proposal(self):
        response = self.post_proposal("WEIGHT_MAINTENANCE")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(response.data["calories"], "2555.56")

    def test_weight_gain_proposal(self):
        response = self.post_proposal("WEIGHT_GAIN")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(response.data["calories"], "2811.12")

    def test_healthy_eating_proposal(self):
        response = self.post_proposal("HEALTHY_EATING")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(response.data["calories"], "2555.56")

    def test_proposal_does_not_create_nutritional_goal(self):
        initial_count = NutritionalGoal.objects.count()

        response = self.post_proposal("WEIGHT_LOSS")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            NutritionalGoal.objects.count(),
            initial_count,
        )

    def test_proposal_returns_generated_nutrients(self):
        response = self.post_proposal("WEIGHT_MAINTENANCE")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        for field in (
            "calories",
            "protein",
            "carbohydrates",
            "fat",
            "fiber",
            "sodium",
        ):
            self.assertIn(field, response.data)

        self.assertIsNone(response.data["sugar"])

    def test_missing_goal_id(self):
        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_invalid_goal_id(self):
        response = self.client.post(
            self.url,
            {"goal_id": str(uuid.uuid4())},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_invalid_goal_id_format(self):
        response = self.client.post(
            self.url,
            {"goal_id": "invalid-uuid"},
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

        response = self.post_proposal("WEIGHT_LOSS")

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_missing_date_of_birth(self):
        response = self.post_proposal(
            "WEIGHT_LOSS",
            date_of_birth="",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_identity_service_unavailable(self):
        with patch(
            "nutrition.views.get_user_details",
            return_value=None,
        ):
            response = self.client.post(
                self.url,
                {
                    "goal_id": str(
                        self.goals["WEIGHT_LOSS"].id
                    ),
                },
                format="json",
            )

        self.assertEqual(
            response.status_code,
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    def test_user_without_profile(self):
        self.profile.delete()

        response = self.post_proposal("WEIGHT_LOSS")

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )
