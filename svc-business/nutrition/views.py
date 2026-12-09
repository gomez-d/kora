from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import (
    AllowAny,
    IsAuthenticated,
)

from django.db import IntegrityError, transaction

from nutrition.models import (
    NutritionalProfile,
    NutritionalGoal,
    Goal,
    Food,
    FoodCategory,
    ConsumptionRecord
)
from nutrition.serializers import (
    NutritionalProfileSerializer,
    NutritionalGoalProposalSerializer,
    NutritionalGoalSerializer,
    FoodCategorySerializer,
    FoodSerializer,
    FoodReadSerializer,
    ConsumptionRecordSerializer,
    ConsumptionHistorySerializer
)
from nutrition.pagination import ConsumptionPagination
from clients.identity_client import (
    user_exists,
    get_user_details,
)

from .permissions import (
    HasBusinessPermission,
    HasSelfBusinessPermission,
    HasOwnedBusinessPermission
)

from datetime import date
from uuid import UUID

from decimal import Decimal, ROUND_HALF_UP
from django.db.models import Sum

from django.utils import timezone

from activity.event_catalog import (
    NUTRITIONAL_PROFILE_CREATED,
    NUTRITIONAL_PROFILE_UPDATED,
    FOOD_CATEGORY_CREATED,
    FOOD_CREATED,
    FOOD_UPDATED,
    FOOD_DELETED,
    CONSUMPTION_CREATED,
    CONSUMPTION_UPDATED,
)
from activity.event_service import record_activity_event


class HealthCheckView(APIView):
    """
    Expose the Business service health status without requiring
    authentication.
    """

    # Health checks must remain publicly accessible so infrastructure
    # components can verify service availability without a user session.
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            "status": "ok",
            "service": "business"
        })


class NutritionalProfileView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasSelfBusinessPermission
    ]

    required_permissions = {
        "GET": "nutritional_profiles.read_self",
        "POST": "nutritional_profiles.create_self",
    }

    ACTIVITY_TRACKED_FIELDS = (
        "consumed_at",
        "notes",
    )

    ACTIVITY_TRACKED_FIELDS = (
        "category_id",
        "name",
        "description",
        "serving_size",
        "serving_unit",
        "nutrients",
    )

    def get(self, request):
        user_id = request.user.user_id

        try:
            profile = NutritionalProfile.objects.prefetch_related(
                "medical_conditions",
                "dietary_preferences",
                "restrictions__restriction"
            ).get(user_id=user_id)
        except NutritionalProfile.DoesNotExist:
            return Response(
                {"detail": "Nutritional profile not found."},
                status=404
            )

        serializer = NutritionalProfileSerializer(profile)

        return Response(
            serializer.data,
            status=200
        )

        
    def post(self, request):
        if "user_id" in request.data:
            raise ValidationError({
                "user_id": "The user_id field is assigned automatically."
            })

        user_id = request.user.user_id
        authorization = request.headers.get("Authorization")

        exists = user_exists(user_id, authorization)

        if exists is False:
            raise ValidationError({
                "user_id": "The authenticated user does not exist."
            })

        if exists is None:
            return Response(
                {"detail": "Unable to verify the user with Identity service."},
                status=503
            )

        if NutritionalProfile.objects.filter(user_id=user_id).exists():
            return Response(
                {"detail": "The authenticated user already has a nutritional profile."},
                status=409
            )

        serializer = NutritionalProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            # Usar el identificador del usuario autenticado.
            profile = serializer.save(user_id=user_id)

            record_activity_event(
                event=NUTRITIONAL_PROFILE_CREATED,
                actor_id=request.user.user_id,
                data={
                    "user_id": profile.user_id,
                    "profile_id": profile.id,
                },
                after_commit=True,
            )

            return Response(
                serializer.data,
                status=201
            )



class NutritionalProfileDetailView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasOwnedBusinessPermission
    ]

    ACTIVITY_TRACKED_FIELDS = (
        "sex",
        "weight",
        "height",
        "activity_level",
    )

    # Updating a nutritional profile is allowed only through the
    # self-scoped update permission.
    required_permissions = {
        "PATCH": "nutritional_profiles.update_self",
    }

    @transaction.atomic
    def patch(self, request, profile_id):
        """
        Partially update an existing nutritional profile only when
        the authenticated identity owns the stored resource.
        """

        # Retrieve and lock the persisted nutritional profile.
        try:
            profile = (
                NutritionalProfile.objects.select_for_update().get(
                    id=profile_id
                )
            )

        except NutritionalProfile.DoesNotExist:
            return Response(
                {"detail": "Nutritional profile not found."},
                status=404
            )

        # Execute the object-level permission check.
        self.check_object_permissions(
            request,
            profile
        )

        # The owner of the resource must remain immutable.
        if "user_id" in request.data:
            return Response(
                {
                    "detail": "The user_id field cannot be modified."
                },
                status=400
            )

        serializer = NutritionalProfileSerializer(
            profile,
            data=request.data,
            partial=True
        )

        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(
            serializer.data,
            status=200
        )


class FoodCategoryView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasBusinessPermission
    ]

    required_permissions = {
        "GET": "food_categories.read",
        "POST": "food_categories.create",
    }

    def get(self, request):
        categories = FoodCategory.objects.all().order_by("name")
        serializer = FoodCategorySerializer(categories, many=True)
        return Response(serializer.data)

    @transaction.atomic
    def post(self, request):
        serializer = FoodCategorySerializer(data=request.data)

        if serializer.is_valid():
            category = serializer.save()

            # Record successful food category creation.
            record_activity_event(
                event=FOOD_CATEGORY_CREATED,
                actor_id=request.user.user_id,
                data={
                    "category_id": category.id,
                },
                after_commit=True,
            )

            return Response(
                serializer.data,
                status=201
            )

        return Response(
            serializer.errors,
            status=400
        )


class FoodView(APIView):

    # Require a valid authenticated identity before checking
    # the permissions associated with food catalog operations.
    permission_classes = [
        IsAuthenticated,
        HasBusinessPermission
    ]

    # Define the permission required for each supported HTTP method.
    # Reading the catalog is available to authorized users,
    # while creating foods is restricted to administrative permissions.
    required_permissions = {
        "GET": "foods.read",
        "POST": "foods.create",
    }

    def get(self, request):
        foods = Food.objects.select_related(
            "category"
        ).prefetch_related(
            "nutrients"
        )

        search = request.query_params.get("search")
        category_id = request.query_params.get("category_id")

        if search:
            foods = foods.filter(name__icontains=search)

        if category_id:
            foods = foods.filter(category_id=category_id)

        ordering = request.query_params.get("ordering", "name")

        allowed_orderings = {
            "name",
            "-name",
            "created_at",
            "-created_at"
        }

        if ordering not in allowed_orderings:
            ordering = "name"

        foods = foods.order_by(ordering)

        paginator = ConsumptionPagination()
        page = paginator.paginate_queryset(foods, request, view=self)

        serializer = FoodReadSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    @transaction.atomic
    def post(self, request):
        serializer = FoodSerializer(
            data=request.data
        )

        serializer.is_valid(raise_exception=True)
        food = serializer.save()

        # Record successful food creation.
        record_activity_event(
            event=FOOD_CREATED,
            actor_id=request.user.user_id,
            data={
                "food_id": food.id,
            },
            after_commit=True,
        )

        return Response(
            serializer.data,
            status=201
        )


class FoodDetailView(APIView):

    # Require an authenticated identity before evaluating
    # permissions for individual food resources.
    permission_classes = [
        IsAuthenticated,
        HasBusinessPermission
    ]

    # Associate each HTTP operation with its corresponding
    # RBAC permission.
    required_permissions = {
        "GET": "foods.read",
        "PUT": "foods.update",
        "PATCH": "foods.update",
        "DELETE": "foods.delete",
    }

    ACTIVITY_TRACKED_FIELDS = (
        "category_id",
        "name",
        "description",
        "serving_size",
        "serving_unit",
        "nutrients",
    )

    def get(self, request, food_id):
        try:
            food = Food.objects.select_related(
                "category").prefetch_related("nutrients").get(id=food_id)
        except Food.DoesNotExist:
            return Response(
                {"detail": "Food not found."},
                status=404
            )

        serializer = FoodReadSerializer(food)
        return Response(serializer.data)

    def _get_food_activity_snapshot(self, food):
        """
        Capture the persisted food attributes and nutritional values
        used to identify effective modifications.
        """

        snapshot = {
            field: getattr(food, field)
            for field in self.ACTIVITY_TRACKED_FIELDS
            if field != "nutrients"
        }

        snapshot["nutrients"] = tuple(
            food.nutrients.order_by("nutrient_type").values_list(
                "nutrient_type",
                "amount",
                "unit",
            )
        )

        return snapshot

    @transaction.atomic
    def _update_food(self, request, food_id, partial=False):
        """
        Update a food and record its effective modifications
        after successful transaction commit.
        """

        # Retrieve and lock the persisted food.
        try:
            food = Food.objects.select_for_update().get(
                id=food_id
            )

        except Food.DoesNotExist:
            return Response(
                {"detail": "Food not found."},
                status=404
            )

        serializer = FoodSerializer(
            food,
            data=request.data,
            partial=partial
        )

        serializer.is_valid(raise_exception=True)

        # Capture the original persisted state.
        original_values = self._get_food_activity_snapshot(food)

        # Persist the food and its associated nutrients.
        serializer.save()

        # Retrieve the updated persisted state.
        updated_food = Food.objects.select_related(
            "category"
        ).prefetch_related(
            "nutrients"
        ).get(id=food_id)

        updated_values = self._get_food_activity_snapshot(
            updated_food
        )

        # Identify effective modifications.
        modified_fields = [
            field
            for field in self.ACTIVITY_TRACKED_FIELDS
            if original_values[field] != updated_values[field]
        ]

        # Record activity only when effective changes exist.
        if modified_fields:
            record_activity_event(
                event=FOOD_UPDATED,
                actor_id=request.user.user_id,
                data={
                    "food_id": updated_food.id,
                    "modified_fields": modified_fields,
                },
                after_commit=True,
            )

        response_serializer = FoodReadSerializer(updated_food)

        return Response(
            response_serializer.data,
            status=200
        )

    def put(self, request, food_id):
        return self._update_food(
            request,
            food_id,
            partial=False
        )

    def patch(self, request, food_id):
        return self._update_food(
            request,
            food_id,
            partial=True
        )

    @transaction.atomic
    def delete(self, request, food_id):
        # Retrieve and lock the persisted food.
        try:
            food = Food.objects.select_for_update().get(
                id=food_id
            )

        except Food.DoesNotExist:
            return Response(
                {"detail": "Food not found."},
                status=404
            )

        # Preserve the identifier before deleting the food.
        deleted_food_id = food.id

        try:
            with transaction.atomic():
                food.delete()

        except IntegrityError:
            return Response(
                {
                    "detail": (
                        "Food cannot be deleted because "
                        "it is referenced by consumption records."
                    )
                },
                status=409
            )

        # Record successful food deletion.
        record_activity_event(
            event=FOOD_DELETED,
            actor_id=request.user.user_id,
            data={
                "food_id": deleted_food_id,
            },
            after_commit=True,
        )

        return Response(status=204)


class ConsumptionRecordView(APIView):

    # Require a valid authenticated identity before evaluating
    # any business authorization rule.
    permission_classes = [
        IsAuthenticated,
        HasSelfBusinessPermission
    ]

    # Define the specific permission required for each HTTP method.
    #
    # GET:
    # The authenticated user may only read their own consumption history.
    #
    # POST:
    # The authenticated user may only create consumption records
    # associated with their own identity.
    required_permissions = {
        "GET": "consumptions.read_self",
        "POST": "consumptions.create_self",
    }

    def get(self, request):
        consumptions = ConsumptionRecord.objects.prefetch_related(
            "consumption_items__food"
        )

        user_id = request.query_params.get("user_id")

        if not user_id:
            raise ValidationError({
                "user_id": "The user_id parameter is required.",
            })

        try:
            user_id = UUID(user_id)
        except ValueError:
            raise ValidationError({
                "user_id": "Invalid user_id format.",
            })

        consumptions = consumptions.filter(user_id=user_id)

        start_date = request.query_params.get("start_date")
        end_date = request.query_params.get("end_date")

        try:
            if start_date:
                start_date = date.fromisoformat(start_date)
                consumptions = consumptions.filter(
                    consumed_at__date__gte=start_date
                )

            if end_date:
                end_date = date.fromisoformat(end_date)
                consumptions = consumptions.filter(
                    consumed_at__date__lte=end_date
                )
        except ValueError:
            raise ValidationError({
                "date": "Dates must use YYYY-MM-DD format.",
            })

        if start_date and end_date and start_date > end_date:
            raise ValidationError({
                "date_range": "start_date cannot be after end_date.",
            })

        ordering = request.query_params.get(
            "ordering",
            "-consumed_at"
        )

        allowed_orderings = {
            "consumed_at",
            "-consumed_at"
        }

        if ordering not in allowed_orderings:
            ordering = "-consumed_at"

        consumptions = consumptions.order_by(ordering)

        paginator = ConsumptionPagination()
        page = paginator.paginate_queryset(
            consumptions,
            request,
            view=self
        )

        serializer = ConsumptionHistorySerializer(page, many=True)

        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        user_id = request.data.get("user_id")

        if not user_id:
            raise ValidationError({
                "user_id": "The user_id field is required.",
            })

        try:
            user_uuid = UUID(str(user_id))
        except (ValueError, TypeError, AttributeError):
            raise ValidationError({
                "user_id": "The user_id field must be a valid UUID.",
            })

        authorization = request.headers.get("Authorization")
        exists = user_exists(user_uuid, authorization)

        if exists is False:
            raise ValidationError({
                "user_id": "The specified user does not exist.",
            })

        if exists is None:
            return Response(
                {"detail": "Unable to verify the user with Identity Service."},
                status=503
            )

        # HU-045: AI-origin consumption must reference a confirmed recognition.
        recognition_request_id = request.data.get("recognition_request_id")

        if recognition_request_id:
            validation_error = self._validate_ai_confirmation(
                recognition_request_id,
                request.user.user_id,
            )

            if validation_error is not None:
                return validation_error

        payload = {
            k: v
            for k, v in request.data.items()
            if k != "recognition_request_id"
        }

        serializer = ConsumptionRecordSerializer(data=payload)

        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            consumption = serializer.save(user_id=user_uuid)

            # Record successful consumption creation.
            record_activity_event(
                event=CONSUMPTION_CREATED,
                actor_id=request.user.user_id,
                data={
                    "user_id": consumption.user_id,
                    "consumption_id": consumption.id,
                },
                after_commit=True,
            )

            return Response(
                serializer.data,
                status=201
            )

    def _validate_ai_confirmation(self, request_id, user_id):
        """Ensure the AI recognition was confirmed by the same user (HU-045)."""
        import json
        import logging

        import redis
        from clients.redis_client import redis_client

        logger = logging.getLogger(__name__)
        key = f"ai:status:{request_id}"

        try:
            raw = redis_client.get(key)
        except redis.RedisError:
            logger.exception(
                "Redis error while validating AI confirmation for consumption."
            )
            return Response(
                {
                    "success": False,
                    "code": "status_unavailable",
                    "message": "Unable to verify AI recognition confirmation.",
                },
                status=503,
            )

        if raw is None:
            return Response(
                {
                    "success": False,
                    "code": "recognition_not_found",
                    "message": "No AI recognition found for the given recognition_request_id.",
                },
                status=400,
            )

        try:
            data = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return Response(
                {
                    "success": False,
                    "code": "invalid_status_payload",
                    "message": "Stored AI recognition status is corrupted.",
                },
                status=500,
            )

        if data.get("user_id") != str(user_id):
            return Response(
                {
                    "success": False,
                    "code": "recognition_forbidden",
                    "message": "The AI recognition does not belong to the authenticated user.",
                },
                status=403,
            )

        if data.get("status") != "completed":
            return Response(
                {
                    "success": False,
                    "code": "recognition_not_ready",
                    "message": "AI recognition is not completed yet.",
                    "current_status": data.get("status"),
                },
                status=400,
            )

        result = data.get("result") or {}
        if not isinstance(result, dict):
            return Response(
                {
                    "success": False,
                    "code": "invalid_result",
                    "message": "Stored AI recognition result is invalid.",
                },
                status=500,
            )

        if result.get("user_action") == "rejected" or result.get("confirmed") is False:
            return Response(
                {
                    "success": False,
                    "code": "recognition_rejected",
                    "message": "This AI recognition was rejected and cannot be used to register consumption.",
                },
                status=400,
            )

        if not result.get("confirmed"):
            return Response(
                {
                    "success": False,
                    "code": "recognition_not_confirmed",
                    "message": (
                        "AI recognition results must be confirmed before "
                        "they can be used to register consumption."
                    ),
                },
                status=400,
            )

        confirmed_foods = result.get("confirmed_foods") or []
        if not isinstance(confirmed_foods, list) or len(confirmed_foods) == 0:
            return Response(
                {
                    "success": False,
                    "code": "no_confirmed_foods",
                    "message": "The confirmed recognition has no foods available for consumption.",
                },
                status=400,
            )

        return None


class ConsumptionRecordDetailView(APIView):
    """
    Manage an existing consumption record while enforcing
    permission and resource ownership rules.
    """

    # Require authentication and verify the permission associated
    # with the requested operation.
    permission_classes = [
        IsAuthenticated,
        HasOwnedBusinessPermission
    ]

    # A user may update only consumption records that belong
    # to their own authenticated identity.
    required_permissions = {
        "PATCH": "consumptions.update_self",
    }

    ACTIVITY_TRACKED_FIELDS = (
        "consumed_at",
        "notes",
    )

    @transaction.atomic
    def patch(self, request, consumption_id):
        """
        Partially update an existing consumption record only when
        the authenticated identity owns the stored resource.
        """

        # Retrieve and lock the persisted consumption record.
        try:
            consumption = (
                ConsumptionRecord.objects.select_for_update().get(
                    id=consumption_id
                )
            )

        except ConsumptionRecord.DoesNotExist:
            return Response(
                {"detail": "Consumption record not found."},
                status=404
            )

        # Execute the object-level permission check.
        self.check_object_permissions(
            request,
            consumption
        )

        # Resource ownership must remain immutable.
        if "user_id" in request.data:
            return Response(
                {
                    "detail": (
                        "The user_id field cannot be modified."
                    )
                },
                status=400
            )

        serializer = ConsumptionRecordSerializer(
            consumption,
            data=request.data,
            partial=True
        )

        if serializer.is_valid():
            # Capture the original values of tracked fields.
            original_values = {
                field: getattr(consumption, field)
                for field in self.ACTIVITY_TRACKED_FIELDS
            }

            # Persist the validated consumption information.
            consumption = serializer.save()

            # Retrieve the effective persisted values.
            consumption.refresh_from_db(
                fields=self.ACTIVITY_TRACKED_FIELDS
            )

            # Identify fields that actually changed.
            modified_fields = [
                field
                for field in self.ACTIVITY_TRACKED_FIELDS
                if original_values[field] != getattr(consumption, field)
            ]

            # Record activity only when effective changes exist.
            if modified_fields:
                record_activity_event(
                    event=CONSUMPTION_UPDATED,
                    actor_id=request.user.user_id,
                    data={
                        "user_id": consumption.user_id,
                        "consumption_id": consumption.id,
                        "modified_fields": modified_fields,
                    },
                    after_commit=True,
                )

            return Response(
                serializer.data,
                status=200
            )

        return Response(
            serializer.errors,
            status=400
        )


class NutritionalProgressView(APIView):
    """
    Compare a user's accumulated nutritional consumption
    against their nutritional goals within a date range.
    """

    permission_classes = [
        IsAuthenticated,
        HasSelfBusinessPermission
    ]

    required_permissions = {
        "GET": "consumptions.read_self",
    }

    NUTRIENTS = [
        "calories",
        "protein",
        "carbohydrates",
        "fat",
        "fiber",
        "sugar",
        "sodium",
    ]

    ZERO = Decimal("0.00")
    TWO_DECIMALS = Decimal("0.01")

    def get(self, request):
        # Validate required dates.
        start_date = request.query_params.get("start_date")
        end_date = request.query_params.get("end_date")

        if not start_date or not end_date:
            raise ValidationError({
                "date": "Both start_date and end_date are required."
            })

        try:
            start_date = date.fromisoformat(start_date)
            end_date = date.fromisoformat(end_date)
        except (ValueError, TypeError):
            raise ValidationError({
                "date": "Dates must use YYYY-MM-DD format."
            })

        if start_date > end_date:
            raise ValidationError({
                "date_range": "start_date cannot be after end_date."
            })

        # Always use the authenticated identity from the JWT.
        user_id = request.user.user_id

        # Retrieve the user's unique nutritional profile.
        profiles = NutritionalProfile.objects.filter(
            user_id=user_id
        )

        profile_count = profiles.count()

        if profile_count == 0:
            return Response(
                {"detail": "Nutritional profile not found."},
                status=404
            )

        if profile_count > 1:
            return Response(
                {"detail": "Multiple nutritional profiles found for this user."},
                status=409
            )

        profile = profiles.first()

        # Retrieve all goals that overlap the requested period.
        # Inactive goals are included for historical calculations.
        goals = NutritionalGoal.objects.filter(
            profile=profile,
            start_date__lte=end_date,
            end_date__gte=start_date
        ).order_by("start_date")

        if not goals.exists():
            return Response(
                {
                    "detail": (
                        "No nutritional goals were found "
                        "for the requested period."
                    )
                },
                status=404
            )

        # Initialize accumulated nutritional values.
        consumed = {
            nutrient: self.ZERO
            for nutrient in self.NUTRIENTS
        }

        # Sum stored nutritional values from consumption items.
        consumption_totals = ConsumptionRecord.objects.filter(
            user_id=user_id,
            consumed_at__date__gte=start_date,
            consumed_at__date__lte=end_date
        ).aggregate(
            **{
                nutrient: Sum(
                    f"consumption_items__{nutrient}"
                )
                for nutrient in self.NUTRIENTS
            }
        )

        for nutrient in self.NUTRIENTS:
            value = consumption_totals[nutrient]

            consumed[nutrient] = (
                Decimal(str(value))
                if value is not None
                else self.ZERO
            )

        # Calculate accumulated targets according to each goal's
        # effective dates within the requested period.
        target = {
            nutrient: self.ZERO
            for nutrient in self.NUTRIENTS
        }

        for goal in goals:
            effective_start = max(
                goal.start_date,
                start_date
            )

            effective_end = min(
                goal.end_date,
                end_date
            )

            effective_days = (
                effective_end - effective_start
            ).days + 1

            for nutrient in self.NUTRIENTS:
                daily_value = getattr(goal, nutrient)

                target[nutrient] += (
                    daily_value * effective_days
                )

        # Calculate differences and completion percentages.
        progress = {}

        for nutrient in self.NUTRIENTS:
            accumulated_target = target[nutrient]
            accumulated_consumed = consumed[nutrient]

            difference = (
                accumulated_target - accumulated_consumed
            )

            if accumulated_target > self.ZERO:
                percentage = (
                    accumulated_consumed
                    / accumulated_target
                    * Decimal("100")
                ).quantize(
                    self.TWO_DECIMALS,
                    rounding=ROUND_HALF_UP
                )
            else:
                percentage = None

            progress[nutrient] = {
                "difference": str(
                    difference.quantize(
                        self.TWO_DECIMALS,
                        rounding=ROUND_HALF_UP
                    )
                ),
                "percentage": (
                    str(percentage)
                    if percentage is not None
                    else None
                )
            }

        # Format accumulated values consistently.
        consumed_response = {
            nutrient: str(
                consumed[nutrient].quantize(
                    self.TWO_DECIMALS,
                    rounding=ROUND_HALF_UP
                )
            )
            for nutrient in self.NUTRIENTS
        }

        target_response = {
            nutrient: str(
                target[nutrient].quantize(
                    self.TWO_DECIMALS,
                    rounding=ROUND_HALF_UP
                )
            )
            for nutrient in self.NUTRIENTS
        }

        return Response({
            "period": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "days": (end_date - start_date).days + 1
            },
            "consumed": consumed_response,
            "target": target_response,
            "progress": progress
        }, status=200)


class NutritionalRequirementsView(APIView):
    """
    Calculate the authenticated user's estimated energy requirements
    using the Mifflin-St Jeor equation.
    """

    permission_classes = [
        IsAuthenticated,
        HasSelfBusinessPermission
    ]

    required_permissions = {
        "GET": "nutritional_requirements.read_self",
    }

    ACTIVITY_FACTORS = {
        "NONE": Decimal("1.200"),
        "LOW": Decimal("1.375"),
        "MODERATE": Decimal("1.550"),
        "HIGH": Decimal("1.725"),
        "VERY_HIGH": Decimal("1.900"),
    }

    TWO_DECIMALS = Decimal("0.01")

    @classmethod
    def calculate_energy_requirements(cls, profile, age):
        """
        Calculate REE and TDEE using Mifflin-St Jeor.
        """

        activity_factor = cls.ACTIVITY_FACTORS.get(
            profile.activity_level
        )

        if activity_factor is None:
            return None, "activity_level"

        weight = profile.weight
        height_cm = profile.height * Decimal("100")
        age_decimal = Decimal(age)

        if profile.sex == "MALE":
            ree = (
                Decimal("10") * weight
                + Decimal("6.25") * height_cm
                - Decimal("5") * age_decimal
                + Decimal("5")
            )
        elif profile.sex == "FEMALE":
            ree = (
                Decimal("10") * weight
                + Decimal("6.25") * height_cm
                - Decimal("5") * age_decimal
                - Decimal("161")
            )
        else:
            return None, "sex"

        tdee = ree * activity_factor

        ree = ree.quantize(
            cls.TWO_DECIMALS,
            rounding=ROUND_HALF_UP
        )

        tdee = tdee.quantize(
            cls.TWO_DECIMALS,
            rounding=ROUND_HALF_UP
        )

        return {
            "weight": weight,
            "height": profile.height,
            "activity_factor": activity_factor,
            "ree": ree,
            "tdee": tdee,
        }, None

    def get(self, request):
        # Always use the authenticated identity from the JWT.
        user_id = request.user.user_id

        # Retrieve the user's nutritional profile.
        try:
            profile = NutritionalProfile.objects.get(
                user_id=user_id
            )
        except NutritionalProfile.DoesNotExist:
            return Response(
                {
                    "detail": (
                        "Nutritional profile not found. "
                        "Please complete your nutritional profile."
                    )
                },
                status=404
            )
        except NutritionalProfile.MultipleObjectsReturned:
            return Response(
                {
                    "detail": (
                        "Multiple nutritional profiles found "
                        "for this user."
                    )
                },
                status=409
            )

        # Retrieve the user's date of birth from Identity.
        authorization = request.headers.get("Authorization")

        user_data = get_user_details(
            user_id,
            authorization
        )

        if user_data is False:
            return Response(
                {"detail": "User not found in Identity service."},
                status=404
            )

        if user_data is None:
            return Response(
                {
                    "detail": (
                        "Identity service is unavailable. "
                        "User information could not be retrieved."
                    )
                },
                status=503
            )

        date_of_birth = user_data.get("date_of_birth")

        if not date_of_birth:
            return Response(
                {
                    "detail": (
                        "Date of birth is missing. "
                        "Please complete your personal information."
                    ),
                    "missing_fields": ["date_of_birth"]
                },
                status=400
            )

        # Validate the date of birth.
        try:
            date_of_birth = date.fromisoformat(
                str(date_of_birth)
            )
        except (ValueError, TypeError):
            return Response(
                {
                    "detail": "Date of birth has an invalid format."
                },
                status=400
            )

        today = timezone.localdate()

        if date_of_birth > today:
            return Response(
                {
                    "detail": (
                        "Date of birth cannot be in the future."
                    )
                },
                status=400
            )

        # Calculate age considering whether the birthday has passed.
        age = (
            today.year
            - date_of_birth.year
            - (
                (today.month, today.day)
                < (date_of_birth.month, date_of_birth.day)
            )
        )

        if age < 19 or age > 78:
            return Response(
                {
                    "detail": (
                        "Age must be between 19 and 78 years "
                        "to calculate energy requirements."
                    )
                },
                status=400
            )

        # Calculate energy requirements using the shared method.
        energy_data, error = self.calculate_energy_requirements(
            profile,
            age
        )

        if error == "activity_level":
            return Response(
                {
                    "detail": (
                        "The nutritional profile contains "
                        "an invalid activity level."
                    )
                },
                status=400
            )

        if error == "sex":
            return Response(
                {
                    "detail": (
                        "The nutritional profile contains "
                        "an invalid sex value."
                    )
                },
                status=400
            )

        weight = energy_data["weight"]
        activity_factor = energy_data["activity_factor"]
        ree = energy_data["ree"]
        tdee = energy_data["tdee"]

        return Response(
            {
                "age": age,
                "sex": profile.sex,
                "weight_kg": str(weight),
                "height_m": str(profile.height),
                "activity_level": profile.activity_level,
                "activity_factor": str(activity_factor),
                "energy_requirements": {
                    "formula": "Mifflin-St Jeor",
                    "ree_kcal_per_day": str(ree),
                    "tdee_kcal_per_day": str(tdee)
                }
            },
            status=200
        )


class NutritionalGoalProposalView(APIView):
    """
    Generate a temporary nutritional goal proposal
    for the authenticated user.
    """

    permission_classes = [
        IsAuthenticated,
        HasSelfBusinessPermission
    ]

    required_permissions = {
        "POST": "nutritional_goals.propose_self"
    }

    TWO_DECIMALS = Decimal("0.01")

    CALORIE_FACTORS = {
        "WEIGHT_LOSS": Decimal("0.85"),
        "WEIGHT_MAINTENANCE": Decimal("1.00"),
        "WEIGHT_GAIN": Decimal("1.10"),
        "HEALTHY_EATING": Decimal("1.00"),
    }

    def post(self, request):
        serializer = NutritionalGoalProposalSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        goal_id = serializer.validated_data["goal_id"]
        user_id = request.user.user_id

        # Retrieve the authenticated user's profile.
        try:
            profile = NutritionalProfile.objects.get(
                user_id=user_id
            )
        except NutritionalProfile.DoesNotExist:
            return Response(
                {"detail": "Nutritional profile not found."},
                status=404
            )
        except NutritionalProfile.MultipleObjectsReturned:
            return Response(
                {"detail": "Multiple nutritional profiles found."},
                status=409
            )

        # Retrieve date of birth from Identity.
        authorization = request.headers.get("Authorization")

        user_data = get_user_details(
            user_id,
            authorization
        )

        if user_data is False:
            return Response(
                {"detail": "User not found in Identity service."},
                status=404
            )

        if user_data is None:
            return Response(
                {
                    "detail": (
                        "Identity service is unavailable. "
                        "User information could not be retrieved."
                    )
                },
                status=503
            )

        date_of_birth = user_data.get("date_of_birth")

        if not date_of_birth:
            return Response(
                {
                    "detail": "Date of birth is missing.",
                    "missing_fields": ["date_of_birth"]
                },
                status=400
            )

        try:
            date_of_birth = date.fromisoformat(
                str(date_of_birth)
            )
        except (ValueError, TypeError):
            return Response(
                {"detail": "Date of birth has an invalid format."},
                status=400
            )

        today = timezone.localdate()

        if date_of_birth > today:
            return Response(
                {"detail": "Date of birth cannot be in the future."},
                status=400
            )

        age = (
            today.year
            - date_of_birth.year
            - (
                (today.month, today.day)
                < (date_of_birth.month, date_of_birth.day)
            )
        )

        if age < 19 or age > 78:
            return Response(
                {
                    "detail": (
                        "Age must be between 19 and 78 years "
                        "to calculate energy requirements."
                    )
                },
                status=400
            )

        # Reuse the existing energy calculation.
        energy_data, error = (
            NutritionalRequirementsView.calculate_energy_requirements(
                profile,
                age
            )
        )

        if error == "activity_level":
            return Response(
                {
                    "detail": (
                        "The nutritional profile contains "
                        "an invalid activity level."
                    )
                },
                status=400
            )

        if error == "sex":
            return Response(
                {
                    "detail": (
                        "The nutritional profile contains "
                        "an invalid sex value."
                    )
                },
                status=400
            )

        # Retrieve the selected goal.
        goal = Goal.objects.get(id=goal_id)

        calorie_factor = self.CALORIE_FACTORS.get(goal.name)

        if calorie_factor is None:
            return Response(
                {"detail": "Unsupported nutritional goal."},
                status=400
            )

        tdee = energy_data["tdee"]

        calories = (
            tdee * calorie_factor
        ).quantize(
            self.TWO_DECIMALS,
            rounding=ROUND_HALF_UP
        )

        protein = (
            calories * Decimal("0.25") / Decimal("4")
        ).quantize(
            self.TWO_DECIMALS,
            rounding=ROUND_HALF_UP
        )

        carbohydrates = (
            calories * Decimal("0.45") / Decimal("4")
        ).quantize(
            self.TWO_DECIMALS,
            rounding=ROUND_HALF_UP
        )

        fat = (
            calories * Decimal("0.30") / Decimal("9")
        ).quantize(
            self.TWO_DECIMALS,
            rounding=ROUND_HALF_UP
        )

        fiber = (
            calories * Decimal("14") / Decimal("1000")
        ).quantize(
            self.TWO_DECIMALS,
            rounding=ROUND_HALF_UP
        )

        return Response(
            {
                "goal_id": str(goal.id),
                "goal": goal.name,
                "age": age,
                "energy_requirements": {
                    "formula": "Mifflin-St Jeor",
                    "ree_kcal_per_day": str(energy_data["ree"]),
                    "tdee_kcal_per_day": str(tdee)
                },
                "calories": str(calories),
                "protein": str(protein),
                "carbohydrates": str(carbohydrates),
                "fat": str(fat),
                "fiber": str(fiber),
                "sugar": None,
                "sodium": "2000.00",
                "calculation_basis": {
                    "calorie_factor": str(calorie_factor),
                    "macro_distribution": {
                        "protein": "25%",
                        "carbohydrates": "45%",
                        "fat": "30%"
                    },
                    "fiber_rule": "14 g per 1000 kcal",
                    "sodium_limit_mg": "2000.00"
                }
            },
            status=200
        )


class NutritionalGoalCreateView(APIView):
    """
    List and create nutritional goals for the authenticated user.

    GET  — user's goals (active first). Query ?active=true filters active only.
    POST — confirm a new goal; deactivates the previous active one.
    """

    permission_classes = [
        IsAuthenticated,
        HasSelfBusinessPermission
    ]

    required_permissions = {
    "GET": "nutritional_goals.create_self",
    "POST": "nutritional_goals.create_self",
    }

    def _get_profile(self, user_id):
        try:
            return NutritionalProfile.objects.get(user_id=user_id)
        except NutritionalProfile.DoesNotExist:
            return None
        except NutritionalProfile.MultipleObjectsReturned:
            return "multiple"

    def get(self, request):
        profile = self._get_profile(request.user.user_id)

        if profile is None:
            return Response(
                {"detail": "Nutritional profile not found."},
                status=404
            )
        if profile == "multiple":
            return Response(
                {"detail": "Multiple nutritional profiles found."},
                status=409
            )

        qs = (
            NutritionalGoal.objects.filter(profile=profile)
            .select_related("goal")
            .order_by("-is_active", "-created_at")
        )

        only_active = request.query_params.get("active")
        if only_active in ("1", "true", "True"):
            qs = qs.filter(is_active=True)

        serializer = NutritionalGoalSerializer(qs, many=True)
        return Response(serializer.data, status=200)

    def post(self, request):
        serializer = NutritionalGoalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        profile = self._get_profile(request.user.user_id)

        if profile is None:
            return Response(
                {"detail": "Nutritional profile not found."},
                status=404
            )
        if profile == "multiple":
            return Response(
                {"detail": "Multiple nutritional profiles found."},
                status=409
            )

        end_date = serializer.validated_data["end_date"]
        start_date = timezone.localdate()

        if end_date < start_date:
            raise ValidationError({
                "end_date": "End date cannot be in the past."
            })

        with transaction.atomic():
            NutritionalGoal.objects.filter(
                profile=profile,
                is_active=True
            ).update(is_active=False)

            nutritional_goal = serializer.save(
                profile=profile,
                start_date=start_date,
                is_active=True
            )

        response_serializer = NutritionalGoalSerializer(
            nutritional_goal
        )

        return Response(
            response_serializer.data,
            status=201
        )


class GoalCatalogView(APIView):
    """
    List the seeded nutritional goal catalog entries (id, name, description).
    Used by the frontend to populate the goal selector for HU-049.
    """

    permission_classes = [
        IsAuthenticated,
        HasSelfBusinessPermission
    ]

    required_permissions = {
        "GET": "nutritional_goals.propose_self",
    }

    def get(self, request):
        goals = Goal.objects.all().order_by("name")
        data = [
            {
                "id": str(g.id),
                "name": g.name,
                "description": g.description,
            }
            for g in goals
        ]
        return Response(data)
