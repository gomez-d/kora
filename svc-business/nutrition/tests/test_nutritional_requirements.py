
from datetime import date
from decimal import Decimal
import uuid
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from nutrition.models import NutritionalProfile
from nutrition.tests.utils import authenticate_test_client


class NutritionalRequirementsTests(APITestCase):

    def setUp(self):
        self.user_id = uuid.uuid4()
        self.other_user_id = uuid.uuid4()

        self.url = "/api/nutritional-requirements/"

        self.profile = self.create_profile(self.user_id)

        authenticate_test_client(
            self.client,
            user_id=self.user_id,
            permissions=[
                "nutritional_requirements.read_self",
                "users.read_self",
            ],
        )

    def create_profile(
        self,
        user_id,
        sex="MALE",
        weight="70.00",
        height="1.75",
        activity_level="MODERATE",
    ):
        return NutritionalProfile.objects.create(
            user_id=user_id,
            sex=sex,
            weight=Decimal(weight),
            height=Decimal(height),
            activity_level=activity_level,
        )

    def get_requirements(self, date_of_birth=None):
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
            return self.client.get(self.url)

    def test_calculate_male_energy_requirements(self):
        response = self.get_requirements()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["sex"], "MALE")
        self.assertEqual(
            response.data["energy_requirements"]["formula"],
            "Mifflin-St Jeor",
        )
        self.assertEqual(
            response.data["energy_requirements"]["ree_kcal_per_day"],
            "1648.75",
        )
        self.assertIn(
            "tdee_kcal_per_day",
            response.data["energy_requirements"],
        )

    def test_calculate_female_energy_requirements(self):
        self.profile.sex = "FEMALE"
        self.profile.save()

        response = self.get_requirements()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["sex"], "FEMALE")
        self.assertEqual(
            response.data["energy_requirements"]["ree_kcal_per_day"],
            "1482.75",
        )

    def test_calculate_all_activity_factors(self):
        factors = {
            "NONE": "1.200",
            "LOW": "1.375",
            "MODERATE": "1.550",
            "HIGH": "1.725",
            "VERY_HIGH": "1.900",
        }

        for activity_level, expected_factor in factors.items():
            with self.subTest(activity_level=activity_level):
                self.profile.activity_level = activity_level
                self.profile.save()

                response = self.get_requirements()

                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(
                    response.data["activity_factor"],
                    expected_factor,
                )

    def test_missing_date_of_birth(self):
        response = self.get_requirements(date_of_birth="")

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            response.data["missing_fields"],
            ["date_of_birth"],
        )

    def test_invalid_date_of_birth(self):
        response = self.get_requirements(
            date_of_birth="invalid-date",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_future_date_of_birth(self):
        future_date = (
            timezone.localdate().replace(
                year=timezone.localdate().year + 1
            ).isoformat()
        )

        response = self.get_requirements(
            date_of_birth=future_date,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_age_below_supported_range(self):
        today = timezone.localdate()
        birth_date = date(
            today.year - 18,
            today.month,
            today.day,
        )

        response = self.get_requirements(
            date_of_birth=birth_date.isoformat(),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_age_above_supported_range(self):
        today = timezone.localdate()
        birth_date = date(
            today.year - 79,
            today.month,
            today.day,
        )

        response = self.get_requirements(
            date_of_birth=birth_date.isoformat(),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    @patch(
        "nutrition.views.get_user_details",
        return_value=None,
    )
    def test_identity_service_unavailable(self, mock_identity):
        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    @patch(
        "nutrition.views.get_user_details",
        return_value=False,
    )
    def test_user_not_found_in_identity(self, mock_identity):
        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_user_without_nutritional_profile(self):
        self.profile.delete()

        response = self.get_requirements()

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_database_rejects_multiple_profiles_for_same_user(self):
        """The database must enforce one nutritional profile per user."""

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.create_profile(self.user_id)

        self.assertEqual(
            NutritionalProfile.objects.filter(user_id=self.user_id).count(),
            1,
        )

    def test_other_user_profile_is_not_used(self):
        self.profile.delete()

        self.create_profile(self.other_user_id)

        response = self.get_requirements()

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_missing_permission(self):
        authenticate_test_client(
            self.client,
            user_id=self.user_id,
            permissions=[],
        )

        response = self.get_requirements()

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )
