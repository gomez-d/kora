"""Integration tests for Business activity events."""

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase
from django.utils import timezone

from rest_framework.test import (
    APIRequestFactory,
    force_authenticate,
)

from nutrition.models import (
    NutritionalProfile,
    FoodCategory,
    Food,
    FoodNutrient,
    ConsumptionRecord,
)

from nutrition.views import (
    NutritionalProfileView,
    NutritionalProfileDetailView,
    FoodCategoryView,
    FoodView,
    FoodDetailView,
    ConsumptionRecordView,
    ConsumptionRecordDetailView,
)


class BusinessActivityTests(TestCase):

    def setUp(self):
        self.factory = APIRequestFactory()
        self.user_id = uuid4()

        self.user = SimpleNamespace(
            user_id=str(self.user_id),
            roles=["USER"],
            permissions=[
                "nutritional_profiles.create_self",
                "nutritional_profiles.update_self",
                "food_categories.create",
                "foods.create",
                "foods.update",
                "foods.delete",
                "consumptions.create_self",
                "consumptions.update_self",
            ],
            is_authenticated=True,
        )

        self.category = FoodCategory.objects.create(
            name="FRUITS",
            description="FRUIT PRODUCTS",
        )

        self.food = Food.objects.create(
            category=self.category,
            name="APPLE",
            description="FRESH APPLE",
            serving_size=Decimal("100.00"),
            serving_unit="G",
        )

        self.nutrients = [
            {
                "nutrient_type": nutrient_type,
                "amount": "10.00",
                "unit": unit,
            }
            for nutrient_type, unit in (
                ("CALORIES", "KCAL"),
                ("PROTEIN", "G"),
                ("CARBOHYDRATES", "G"),
                ("FAT", "G"),
                ("FIBER", "G"),
                ("SUGAR", "G"),
                ("SODIUM", "MG"),
            )
        ]

        for nutrient in self.nutrients:
            FoodNutrient.objects.create(
                food=self.food,
                **nutrient,
            )

        self.profile = NutritionalProfile.objects.create(
            user_id=self.user_id,
            sex="FEMALE",
            weight=Decimal("65.00"),
            height=Decimal("1.65"),
            activity_level="MODERATE",
        )

        self.consumption = ConsumptionRecord.objects.create(
            user_id=self.user_id,
            consumed_at=timezone.now(),
            notes="INITIAL NOTES",
        )

        identity_patcher = patch(
            "nutrition.views.user_exists",
            return_value=True,
        )

        self.mock_user_exists = identity_patcher.start()
        self.addCleanup(identity_patcher.stop)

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
        method,
        data=None,
        user=None,
        authenticated=True,
        **kwargs,
    ):
        """Execute a view while preserving its permission checks."""

        request_method = getattr(self.factory, method)

        request = request_method(
            "/",
            data=data or {},
            format="json",
        )

        if authenticated:
            force_authenticate(
                request,
                user=user if user is not None else self.user,
            )

        with self.captureOnCommitCallbacks(
            execute=True
        ) as callbacks:
            response = view.as_view()(request, **kwargs)

            # Activity must not be delivered before commit.
            self.mock_delivery.assert_not_called()

        return response, callbacks

    def assert_activity_event(
        self,
        event,
        expected_data,
    ):
        """Verify the generated activity document."""

        self.mock_delivery.assert_called_once()

        document = self.mock_delivery.call_args.args[0]

        self.assertEqual(document["event"], event)
        self.assertEqual(
            document["category"],
            "business_activity",
        )
        self.assertEqual(
            document["service"],
            "svc-business",
        )
        self.assertEqual(
            document["actor_id"],
            str(self.user_id),
        )
        self.assertEqual(
            document["data"],
            expected_data,
        )

    def profile_payload(self):
        return {
            "user_id": str(self.user_id),
            "sex": "FEMALE",
            "weight": "65.00",
            "height": "1.65",
            "activity_level": "MODERATE",
        }

    def food_payload(self):
        return {
            "category_id": str(self.category.id),
            "name": "BANANA",
            "description": "FRESH BANANA",
            "serving_size": "100.00",
            "serving_unit": "G",
            "nutrients": [
                dict(nutrient)
                for nutrient in self.nutrients
            ],
        }

    def consumption_payload(self):
        return {
            "user_id": str(self.user_id),
            "consumed_at": timezone.now().isoformat(),
            "notes": "MANUAL CONSUMPTION",
            "consumption_items": [
                {
                    "food_id": str(self.food.id),
                    "quantity": "100.00",
                }
            ],
        }

    # Nutritional profile activity

    def test_nutritional_profile_created(self):
        response, callbacks = self.execute_request(
            NutritionalProfileView,
            "post",
            self.profile_payload(),
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(callbacks), 1)

        profile_id = response.data["id"]

        self.assertTrue(
            NutritionalProfile.objects.filter(
                id=profile_id,
                user_id=self.user_id,
            ).exists()
        )

        self.assert_activity_event(
            "nutritional_profile_created",
            {
                "user_id": str(self.user_id),
                "profile_id": str(profile_id),
            },
        )

    def test_invalid_profile_does_not_generate_event(self):
        payload = self.profile_payload()
        payload["weight"] = "-10.00"

        response, callbacks = self.execute_request(
            NutritionalProfileView,
            "post",
            payload,
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(len(callbacks), 0)
        self.mock_delivery.assert_not_called()

    def test_nonexistent_user_does_not_generate_event(self):
        self.mock_user_exists.return_value = False

        response, callbacks = self.execute_request(
            NutritionalProfileView,
            "post",
            self.profile_payload(),
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(len(callbacks), 0)
        self.mock_delivery.assert_not_called()

    def test_nutritional_profile_updated(self):
        response, callbacks = self.execute_request(
            NutritionalProfileDetailView,
            "patch",
            {
                "weight": "67.00",
                "height": "1.70",
            },
            profile_id=self.profile.id,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(callbacks), 1)

        self.profile.refresh_from_db()

        self.assertEqual(
            self.profile.weight,
            Decimal("67.00"),
        )

        self.assert_activity_event(
            "nutritional_profile_updated",
            {
                "user_id": str(self.user_id),
                "profile_id": str(self.profile.id),
                "modified_fields": [
                    "height",
                    "weight",
                ],
            },
        )

    def test_unchanged_profile_does_not_generate_event(self):
        response, callbacks = self.execute_request(
            NutritionalProfileDetailView,
            "patch",
            {"weight": "65.0"},
            profile_id=self.profile.id,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(callbacks), 0)
        self.mock_delivery.assert_not_called()

    def test_profile_ownership_is_enforced(self):
        self.profile.user_id = uuid4()
        self.profile.save()

        response, callbacks = self.execute_request(
            NutritionalProfileDetailView,
            "patch",
            {"weight": "70.00"},
            profile_id=self.profile.id,
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(callbacks), 0)
        self.mock_delivery.assert_not_called()

    # Food category activity

    def test_food_category_created(self):
        response, callbacks = self.execute_request(
            FoodCategoryView,
            "post",
            {
                "name": "VEGETABLES",
                "description": "VEGETABLE PRODUCTS",
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(callbacks), 1)

        self.assert_activity_event(
            "food_category_created",
            {
                "category_id": str(response.data["id"]),
            },
        )

    def test_duplicate_category_does_not_generate_event(self):
        response, callbacks = self.execute_request(
            FoodCategoryView,
            "post",
            {
                "name": "FRUITS",
                "description": "DUPLICATE CATEGORY",
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(len(callbacks), 0)
        self.mock_delivery.assert_not_called()

    # Food activity

    def test_food_created(self):
        response, callbacks = self.execute_request(
            FoodView,
            "post",
            self.food_payload(),
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(callbacks), 1)

        food_id = response.data["id"]
        food = Food.objects.get(id=food_id)

        self.assertEqual(food.nutrients.count(), 7)

        self.assert_activity_event(
            "food_created",
            {
                "food_id": str(food_id),
            },
        )

    def test_invalid_food_does_not_generate_event(self):
        payload = self.food_payload()
        payload["nutrients"] = []

        response, callbacks = self.execute_request(
            FoodView,
            "post",
            payload,
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(len(callbacks), 0)

        self.assertFalse(
            Food.objects.filter(name="BANANA").exists()
        )

        self.mock_delivery.assert_not_called()

    def test_food_updated_using_patch(self):
        response, callbacks = self.execute_request(
            FoodDetailView,
            "patch",
            {"name": "GREEN APPLE"},
            food_id=self.food.id,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(callbacks), 1)

        self.food.refresh_from_db()

        self.assertEqual(
            self.food.name,
            "GREEN APPLE",
        )

        self.assert_activity_event(
            "food_updated",
            {
                "food_id": str(self.food.id),
                "modified_fields": ["name"],
            },
        )

    def test_food_updated_using_put(self):
        payload = self.food_payload()

        response, callbacks = self.execute_request(
            FoodDetailView,
            "put",
            payload,
            food_id=self.food.id,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(callbacks), 1)

        self.assert_activity_event(
            "food_updated",
            {
                "food_id": str(self.food.id),
                "modified_fields": [
                    "description",
                    "name",
                ],
            },
        )

    def test_food_nutrients_updated(self):
        nutrients = [
            dict(nutrient)
            for nutrient in self.nutrients
        ]

        nutrients[0]["amount"] = "20.00"

        response, callbacks = self.execute_request(
            FoodDetailView,
            "patch",
            {"nutrients": nutrients},
            food_id=self.food.id,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(callbacks), 1)

        self.assert_activity_event(
            "food_updated",
            {
                "food_id": str(self.food.id),
                "modified_fields": ["nutrients"],
            },
        )

    def test_identical_nutrients_do_not_generate_event(self):
        response, callbacks = self.execute_request(
            FoodDetailView,
            "patch",
            {
                "nutrients": list(
                    reversed(self.nutrients)
                ),
            },
            food_id=self.food.id,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(callbacks), 0)
        self.mock_delivery.assert_not_called()

    def test_unchanged_food_does_not_generate_event(self):
        response, callbacks = self.execute_request(
            FoodDetailView,
            "patch",
            {"name": "APPLE"},
            food_id=self.food.id,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(callbacks), 0)
        self.mock_delivery.assert_not_called()

    def test_food_deleted(self):
        food_id = self.food.id

        response, callbacks = self.execute_request(
            FoodDetailView,
            "delete",
            food_id=food_id,
        )

        self.assertEqual(response.status_code, 204)
        self.assertEqual(len(callbacks), 1)

        self.assertFalse(
            Food.objects.filter(id=food_id).exists()
        )

        self.assert_activity_event(
            "food_deleted",
            {
                "food_id": str(food_id),
            },
        )

    def test_nonexistent_food_does_not_generate_event(self):
        response, callbacks = self.execute_request(
            FoodDetailView,
            "delete",
            food_id=uuid4(),
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(len(callbacks), 0)
        self.mock_delivery.assert_not_called()

    # Consumption activity

    def test_consumption_created(self):
        response, callbacks = self.execute_request(
            ConsumptionRecordView,
            "post",
            self.consumption_payload(),
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(callbacks), 1)

        consumption_id = response.data["id"]

        consumption = ConsumptionRecord.objects.get(
            id=consumption_id,
        )

        self.assertEqual(
            consumption.consumption_items.count(),
            1,
        )

        self.assert_activity_event(
            "consumption_created",
            {
                "user_id": str(self.user_id),
                "consumption_id": str(consumption_id),
            },
        )

    def test_invalid_consumption_does_not_generate_event(self):
        payload = self.consumption_payload()
        payload["consumption_items"][0]["quantity"] = "0.00"

        response, callbacks = self.execute_request(
            ConsumptionRecordView,
            "post",
            payload,
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(len(callbacks), 0)
        self.mock_delivery.assert_not_called()

    def test_consumption_updated(self):
        response, callbacks = self.execute_request(
            ConsumptionRecordDetailView,
            "patch",
            {"notes": "UPDATED NOTES"},
            consumption_id=self.consumption.id,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(callbacks), 1)

        self.consumption.refresh_from_db()

        self.assertEqual(
            self.consumption.notes,
            "UPDATED NOTES",
        )

        self.assert_activity_event(
            "consumption_updated",
            {
                "user_id": str(self.user_id),
                "consumption_id": str(
                    self.consumption.id
                ),
                "modified_fields": ["notes"],
            },
        )

    def test_unchanged_consumption_does_not_generate_event(self):
        response, callbacks = self.execute_request(
            ConsumptionRecordDetailView,
            "patch",
            {"notes": "  initial notes  "},
            consumption_id=self.consumption.id,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(callbacks), 0)
        self.mock_delivery.assert_not_called()

    def test_consumption_ownership_is_enforced(self):
        self.consumption.user_id = uuid4()
        self.consumption.save()

        response, callbacks = self.execute_request(
            ConsumptionRecordDetailView,
            "patch",
            {"notes": "UNAUTHORIZED UPDATE"},
            consumption_id=self.consumption.id,
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(callbacks), 0)
        self.mock_delivery.assert_not_called()

    # Authorization and delivery failure

    def test_unauthenticated_request_does_not_generate_event(self):
        response, callbacks = self.execute_request(
            FoodCategoryView,
            "post",
            {
                "name": "VEGETABLES",
                "description": "VEGETABLE PRODUCTS",
            },
            authenticated=False,
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(len(callbacks), 0)
        self.mock_delivery.assert_not_called()

    def test_missing_permission_does_not_generate_event(self):
        self.user.permissions = []

        response, callbacks = self.execute_request(
            FoodView,
            "post",
            self.food_payload(),
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(callbacks), 0)
        self.mock_delivery.assert_not_called()

    def test_delivery_failure_does_not_rollback_operation(self):
        self.mock_delivery.return_value = {
            "success": False,
            "error": "service_unavailable",
        }

        response, callbacks = self.execute_request(
            FoodCategoryView,
            "post",
            {
                "name": "VEGETABLES",
                "description": "VEGETABLE PRODUCTS",
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(callbacks), 1)

        self.assertTrue(
            FoodCategory.objects.filter(
                name="VEGETABLES"
            ).exists()
        )

        self.mock_delivery.assert_called_once()