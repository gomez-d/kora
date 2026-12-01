
from datetime import date, datetime
from decimal import Decimal
import uuid

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from nutrition.models import (
    NutritionalProfile,
    Goal,
    NutritionalGoal,
    ConsumptionRecord,
    ConsumptionItem,
    Food,
    FoodCategory,
)
from nutrition.tests.utils import authenticate_test_client


class NutritionalProgressTests(APITestCase):

    def setUp(self):
        self.user_id = uuid.uuid4()
        self.other_user_id = uuid.uuid4()

        self.url = "/api/nutritional-progress/"

        self.start_date = date(2026, 11, 1)
        self.end_date = date(2026, 11, 4)

        self.profile = self.create_profile(self.user_id)

        self.goal_type = Goal.objects.create(
            name="WEIGHT_LOSS",
            description="Pérdida de peso",
        )

        self.category = FoodCategory.objects.create(
            name="FRUTAS",
            description="Frutas frescas",
        )

        self.food = Food.objects.create(
            category=self.category,
            name="MANZANA",
            description="Manzana fresca",
            serving_size=Decimal("100.00"),
            serving_unit="G",
        )

        authenticate_test_client(
            self.client,
            user_id=self.user_id,
            permissions=["consumptions.read_self"],
        )

    def create_profile(self, user_id):
        return NutritionalProfile.objects.create(
            user_id=user_id,
            sex="MALE",
            weight=Decimal("70.00"),
            height=Decimal("175.00"),
            activity_level="MODERATE",
        )

    def create_goal(
        self,
        start_date,
        end_date,
        calories,
        is_active=True,
    ):
        return NutritionalGoal.objects.create(
            profile=self.profile,
            goal=self.goal_type,
            calories=Decimal(str(calories)),
            protein=Decimal("100.00"),
            carbohydrates=Decimal("200.00"),
            fat=Decimal("50.00"),
            fiber=Decimal("30.00"),
            sugar=Decimal("40.00"),
            sodium=Decimal("2000.00"),
            start_date=start_date,
            end_date=end_date,
            is_active=is_active,
        )

    def create_consumption(
        self,
        user_id,
        consumed_date,
        calories,
    ):
        consumed_at = timezone.make_aware(
            datetime.combine(
                consumed_date,
                datetime.min.time(),
            )
        )

        record = ConsumptionRecord.objects.create(
            user_id=user_id,
            consumed_at=consumed_at,
            notes="Test consumption",
        )

        return ConsumptionItem.objects.create(
            consumption=record,
            food=self.food,
            quantity=Decimal("100.00"),
            calories=Decimal(str(calories)),
            protein=Decimal("20.00"),
            carbohydrates=Decimal("30.00"),
            fat=Decimal("10.00"),
            fiber=Decimal("5.00"),
            sugar=Decimal("8.00"),
            sodium=Decimal("100.00"),
        )

    def get_progress(self, start_date=None, end_date=None):
        return self.client.get(
            self.url,
            {
                "start_date": start_date or self.start_date.isoformat(),
                "end_date": end_date or self.end_date.isoformat(),
            },
        )

    def test_calculate_progress_with_historical_goals(self):
        """Historical inactive goals must be included in the calculation."""

        self.create_goal(
            date(2026, 11, 1),
            date(2026, 11, 2),
            "100.00",
            is_active=False,
        )

        self.create_goal(
            date(2026, 11, 3),
            date(2026, 11, 4),
            "200.00",
            is_active=True,
        )

        self.create_consumption(
            self.user_id,
            date(2026, 11, 1),
            "650.00",
        )

        response = self.get_progress()

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["target"]["calories"],
            "600.00",
        )

        self.assertEqual(
            response.data["consumed"]["calories"],
            "650.00",
        )

        self.assertEqual(
            response.data["progress"]["calories"]["difference"],
            "-50.00",
        )

        self.assertEqual(
            response.data["progress"]["calories"]["percentage"],
            "108.33",
        )

    def test_accumulate_consumption_records(self):
        """All consumption records within the period must be summed."""

        self.create_goal(
            self.start_date,
            self.end_date,
            "100.00",
        )

        self.create_consumption(
            self.user_id,
            date(2026, 11, 1),
            "100.00",
        )

        self.create_consumption(
            self.user_id,
            date(2026, 11, 2),
            "150.00",
        )

        response = self.get_progress()

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["consumed"]["calories"],
            "250.00",
        )

    def test_ignore_consumption_from_other_users(self):
        """Consumption belonging to another user must not be included."""

        self.create_goal(
            self.start_date,
            self.end_date,
            "100.00",
        )

        self.create_consumption(
            self.user_id,
            date(2026, 11, 1),
            "100.00",
        )

        self.create_consumption(
            self.other_user_id,
            date(2026, 11, 1),
            "900.00",
        )

        response = self.get_progress()

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["consumed"]["calories"],
            "100.00",
        )

    def test_user_without_consumptions(self):
        """A user without consumption records must receive zero totals."""

        self.create_goal(
            self.start_date,
            self.end_date,
            "100.00",
        )

        response = self.get_progress()

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["consumed"]["calories"],
            "0.00",
        )

    def test_user_without_profile(self):
        """A user without a nutritional profile must receive 404."""

        self.profile.delete()

        response = self.get_progress()

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_user_with_multiple_profiles(self):
        """Multiple profiles must be treated as an inconsistent state."""

        self.create_profile(self.user_id)

        response = self.get_progress()

        self.assertEqual(
            response.status_code,
            status.HTTP_409_CONFLICT,
        )

    def test_user_without_goals(self):
        """A period without nutritional goals must return 404."""

        response = self.get_progress()

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_invalid_date_format(self):
        """Dates must follow YYYY-MM-DD format."""

        response = self.get_progress(
            start_date="01-11-2026",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_start_date_after_end_date(self):
        """The start date cannot be later than the end date."""

        response = self.get_progress(
            start_date="2026-11-04",
            end_date="2026-11-01",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_missing_date_parameters(self):
        """Both date parameters are mandatory."""

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
