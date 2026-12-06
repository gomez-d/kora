
from unittest.mock import patch
from uuid import uuid4

from rest_framework import status
from rest_framework.test import APITestCase

from nutrition.models import (
    NutritionalProfile,
    MedicalCondition,
    DietaryPreference,
    Restriction,
    RestrictionType,
)
from nutrition.tests.utils import authenticate_test_client


class NutritionalProfileComplementaryDataTests(APITestCase):

    def setUp(self):
        self.url = "/api/nutritional-profiles/"
        self.user_id = uuid4()
        self.other_user_id = uuid4()

        authenticate_test_client(
            self.client,
            user_id=self.user_id,
            permissions=[
                "nutritional_profiles.create_self",
                "nutritional_profiles.read_self",
                "nutritional_profiles.update_self",
            ],
        )

        self.profile_payload = {
            "sex": "MALE",
            "weight": "75.50",
            "height": "1.75",
            "activity_level": "MODERATE",
        }

        self.allergy_type = RestrictionType.objects.get(
            type="ALLERGY"
        )

        self.dislike_type = RestrictionType.objects.get(
            type="DISLIKE"
        )

    def create_profile(self, user_id=None):
        return NutritionalProfile.objects.create(
            user_id=user_id or self.user_id,
            sex="MALE",
            weight="75.50",
            height="1.75",
            activity_level="MODERATE",
        )

    def create_profile_url(self, profile):
        return f"{self.url}{profile.id}/"

    def test_create_profile_with_all_complementary_data(self):
        payload = {
            **self.profile_payload,
            "medical_conditions": [
                {
                    "name": "Diabetes",
                    "description": "Type 2 diabetes",
                }
            ],
            "dietary_preferences": [
                {
                    "name": "Vegetarian",
                    "description": "Vegetarian diet",
                }
            ],
            "restrictions": [
                {
                    "type": "ALLERGY",
                    "name": "Peanuts",
                    "description": "Peanut allergy",
                }
            ],
        }

        with patch(
            "nutrition.views.user_exists",
            return_value=True,
        ):
            response = self.client.post(
                self.url,
                payload,
                format="json",
            )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        profile = NutritionalProfile.objects.get(
            user_id=self.user_id
        )

        self.assertEqual(
            profile.medical_conditions.count(),
            1,
        )
        self.assertEqual(
            profile.dietary_preferences.count(),
            1,
        )
        self.assertEqual(
            profile.restrictions.count(),
            1,
        )

        self.assertEqual(
            response.data["restrictions"][0]["type"],
            "ALLERGY",
        )

    def test_get_profile_returns_all_complementary_data(self):
        profile = self.create_profile()

        MedicalCondition.objects.create(
            profile=profile,
            name="Hypertension",
            description="High blood pressure",
        )

        DietaryPreference.objects.create(
            profile=profile,
            name="Vegetarian",
            description="Vegetarian diet",
        )

        Restriction.objects.create(
            profile=profile,
            restriction=self.allergy_type,
            name="Milk",
            description="Milk allergy",
        )

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            len(response.data["medical_conditions"]),
            1,
        )
        self.assertEqual(
            len(response.data["dietary_preferences"]),
            1,
        )
        self.assertEqual(
            len(response.data["restrictions"]),
            1,
        )

        self.assertEqual(
            response.data["medical_conditions"][0]["name"],
            "Hypertension",
        )
        self.assertEqual(
            response.data["dietary_preferences"][0]["name"],
            "Vegetarian",
        )
        self.assertEqual(
            response.data["restrictions"][0]["type"],
            "ALLERGY",
        )

    def test_patch_updates_existing_and_creates_new_records(self):
        profile = self.create_profile()

        existing_condition = MedicalCondition.objects.create(
            profile=profile,
            name="Hypertension",
            description="Old description",
        )

        omitted_condition = MedicalCondition.objects.create(
            profile=profile,
            name="Diabetes",
            description="Type 2 diabetes",
        )

        payload = {
            "medical_conditions": [
                {
                    "id": str(existing_condition.id),
                    "name": "Hypertension",
                    "description": "Updated description",
                },
                {
                    "name": "Asthma",
                    "description": "New condition",
                },
            ]
        }

        response = self.client.patch(
            self.create_profile_url(profile),
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        existing_condition.refresh_from_db()

        self.assertEqual(
            existing_condition.description,
            "Updated description",
        )

        self.assertFalse(
            MedicalCondition.objects.filter(
                id=omitted_condition.id
            ).exists()
        )

        self.assertTrue(
            MedicalCondition.objects.filter(
                profile=profile,
                name="Asthma",
            ).exists()
        )

        self.assertEqual(
            MedicalCondition.objects.filter(
                profile=profile
            ).count(),
            2,
        )

    def test_patch_preserves_categories_not_included(self):
        profile = self.create_profile()

        condition = MedicalCondition.objects.create(
            profile=profile,
            name="Diabetes",
            description="Type 2 diabetes",
        )

        preference = DietaryPreference.objects.create(
            profile=profile,
            name="Vegetarian",
            description="Vegetarian diet",
        )

        restriction = Restriction.objects.create(
            profile=profile,
            restriction=self.allergy_type,
            name="Peanuts",
            description="Peanut allergy",
        )

        response = self.client.patch(
            self.create_profile_url(profile),
            {
                "weight": "80.00",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertTrue(
            MedicalCondition.objects.filter(
                id=condition.id
            ).exists()
        )

        self.assertTrue(
            DietaryPreference.objects.filter(
                id=preference.id
            ).exists()
        )

        self.assertTrue(
            Restriction.objects.filter(
                id=restriction.id
            ).exists()
        )

    def test_patch_empty_list_deletes_category_records(self):
        profile = self.create_profile()

        MedicalCondition.objects.create(
            profile=profile,
            name="Diabetes",
            description="Type 2 diabetes",
        )

        MedicalCondition.objects.create(
            profile=profile,
            name="Hypertension",
            description="High blood pressure",
        )

        response = self.client.patch(
            self.create_profile_url(profile),
            {
                "medical_conditions": [],
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            MedicalCondition.objects.filter(
                profile=profile
            ).count(),
            0,
        )

    def test_patch_rejects_id_from_another_profile(self):
        profile = self.create_profile()

        other_profile = self.create_profile(
            user_id=self.other_user_id
        )

        other_condition = MedicalCondition.objects.create(
            profile=other_profile,
            name="Diabetes",
            description="Other user's condition",
        )

        response = self.client.patch(
            self.create_profile_url(profile),
            {
                "medical_conditions": [
                    {
                        "id": str(other_condition.id),
                        "name": "Diabetes",
                        "description": "Modified condition",
                    }
                ]
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        other_condition.refresh_from_db()

        self.assertEqual(
            other_condition.description,
            "Other user's condition",
        )

    def test_create_rejects_nested_ids(self):
        other_profile = self.create_profile(
            user_id=self.other_user_id
        )

        other_condition = MedicalCondition.objects.create(
            profile=other_profile,
            name="Diabetes",
            description="Existing condition",
        )

        payload = {
            **self.profile_payload,
            "medical_conditions": [
                {
                    "id": str(other_condition.id),
                    "name": "Diabetes",
                    "description": "Existing condition",
                }
            ],
        }

        with patch(
            "nutrition.views.user_exists",
            return_value=True,
        ):
            response = self.client.post(
                self.url,
                payload,
                format="json",
            )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertFalse(
            NutritionalProfile.objects.filter(
                user_id=self.user_id
            ).exists()
        )

    def test_patch_rejects_duplicate_nested_ids(self):
        profile = self.create_profile()

        condition = MedicalCondition.objects.create(
            profile=profile,
            name="Diabetes",
            description="Type 2 diabetes",
        )

        condition_data = {
            "id": str(condition.id),
            "name": "Diabetes",
            "description": "Updated description",
        }

        response = self.client.patch(
            self.create_profile_url(profile),
            {
                "medical_conditions": [
                    condition_data,
                    condition_data,
                ]
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        condition.refresh_from_db()

        self.assertEqual(
            condition.description,
            "Type 2 diabetes",
        )

    def test_create_rejects_invalid_restriction_type(self):
        payload = {
            **self.profile_payload,
            "restrictions": [
                {
                    "type": "INVALID_TYPE",
                    "name": "Peanuts",
                    "description": "Peanut allergy",
                }
            ],
        }

        with patch(
            "nutrition.views.user_exists",
            return_value=True,
        ):
            response = self.client.post(
                self.url,
                payload,
                format="json",
            )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertFalse(
            NutritionalProfile.objects.filter(
                user_id=self.user_id
            ).exists()
        )

    def test_patch_updates_restriction_type(self):
        profile = self.create_profile()

        restriction = Restriction.objects.create(
            profile=profile,
            restriction=self.allergy_type,
            name="Peanuts",
            description="Peanut allergy",
        )

        response = self.client.patch(
            self.create_profile_url(profile),
            {
                "restrictions": [
                    {
                        "id": str(restriction.id),
                        "type": "DISLIKE",
                        "name": "Peanuts",
                        "description": "Disliked food",
                    }
                ]
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        restriction.refresh_from_db()

        self.assertEqual(
            restriction.restriction.type,
            "DISLIKE",
        )
