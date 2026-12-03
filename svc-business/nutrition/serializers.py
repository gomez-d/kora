from rest_framework import serializers
from rest_framework.validators import UniqueValidator
from django.utils import timezone
from decimal import Decimal, ROUND_HALF_UP
from django.db import transaction
from datetime import date

from .models import (
    NutritionalProfile,
    Goal,
    NutritionalGoal,
    Food,
    FoodCategory,
    FoodNutrient,
    ConsumptionRecord,
    ConsumptionItem
)


class StrictFieldsMixin:
    """
    Reject input fields that are not part of the serializer contract.
    """

    def to_internal_value(self, data):
        if hasattr(data, "keys"):
            unexpected_fields = set(data.keys()) - set(self.fields.keys())

            if unexpected_fields:
                raise serializers.ValidationError({
                    "unexpected_fields": (
                        "Unexpected field(s): "
                        f"{', '.join(sorted(unexpected_fields))}."
                    )
                })
        return super().to_internal_value(data)


class NutritionalProfileSerializer(StrictFieldsMixin, serializers.ModelSerializer):
    class Meta:
        model = NutritionalProfile
        fields = [
            "id",
            "user_id",
            "sex",
            "weight",
            "height",
            "activity_level",
            "created_at",
            "updated_at"
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at"
        ]

    def validate_weight(self, value):
        """
        Validate weight within the accepted range.
        """

        if value < Decimal("1.00") or value > Decimal("500"):
            raise serializers.ValidationError(
                "Weight must be between 1 and 500 kg."
            )
        return value

    def validate_height(self, value):
        """
        Validate height within the accepted range.
        """

        if value < Decimal("0.30") or value > Decimal("2.50"):
            raise serializers.ValidationError(
                "Height must be between 0.30 and 2.50 meters."
            )
        return value


class FoodCategorySerializer(StrictFieldsMixin, serializers.ModelSerializer):
    name = serializers.CharField(
        allow_blank=True,
        validators=[
            UniqueValidator(
                queryset=FoodCategory.objects.all(),
                lookup="iexact",
                message="A category with this name already exists."
            )
        ]
    )

    description = serializers.CharField(
        allow_blank=True
    )

    class Meta:
        model = FoodCategory
        fields = [
            "id",
            "name",
            "description"
        ]
        read_only_fields = [
            "id"
        ]

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "The category name cannot be empty."
            )

        return value.strip().upper()

    def validate_description(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "The description of a category cannot be empty."
            )

        return value.strip().upper()


class FoodNutrientSerializer(StrictFieldsMixin, serializers.ModelSerializer):
    class Meta:
        model = FoodNutrient
        fields = [
            "id",
            "nutrient_type",
            "amount",
            "unit"
        ]
        read_only_fields = [
            "id"
        ]

    def validate(self, attrs):
        """
        Validate that each nutrient uses the expected unit.
        """

        expected_units = {
            "CALORIES": "KCAL",
            "PROTEIN": "G",
            "CARBOHYDRATES": "G",
            "FAT": "G",
            "FIBER": "G",
            "SUGAR": "G",
            "SODIUM": "MG",
        }

        nutrient_type = attrs.get("nutrient_type")
        unit = attrs.get("unit")

        expected_unit = expected_units.get(nutrient_type)

        if expected_unit and unit != expected_unit:
            raise serializers.ValidationError({
                "unit": (
                    f"Invalid unit for {nutrient_type}. "
                    f"Expected {expected_unit}."
                )
            })

        return attrs

    def validate_amount(self, value):
        if value < 0:
            raise serializers.ValidationError(
                "La cantidad del nutriente no puede ser negativa."
            )

        return value


class FoodSerializer(StrictFieldsMixin, serializers.ModelSerializer):
    # Expose the foreign key as category_id in the API
    category_id = serializers.PrimaryKeyRelatedField(
        source="category",
        queryset=FoodCategory.objects.all()
    )

    name = serializers.CharField(
        allow_blank=True,
        validators=[
            UniqueValidator(
                queryset=Food.objects.all(),
                lookup="iexact",
                message="There is already a food product with this name."
            )
        ]
    )

    description = serializers.CharField(
        allow_blank=True
    )

    nutrients = FoodNutrientSerializer(
        many=True,
        allow_empty=False
    )

    class Meta:
        model = Food
        fields = [
            "id",
            "category_id",
            "name",
            "description",
            "serving_size",
            "serving_unit",
            "nutrients",
            "created_at",
            "updated_at"
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at"
        ]

    def validate_nutrients(self, value):
        """
        Validate uniqueness and completeness of the nutrient set.
        """

        required_nutrients = {
            "CALORIES",
            "PROTEIN",
            "CARBOHYDRATES",
            "FAT",
            "FIBER",
            "SUGAR",
            "SODIUM",
        }

        nutrient_types = [
            nutrient["nutrient_type"]
            for nutrient in value
        ]

        if len(nutrient_types) != len(set(nutrient_types)):
            raise serializers.ValidationError(
                "Repeating the type of nutrient in a food item is not permitted."
            )

        provided_nutrients = set(nutrient_types)

        missing_nutrients = required_nutrients - provided_nutrients

        if missing_nutrients:
            raise serializers.ValidationError(
                "Missing required nutrient(s): "
                f"{', '.join(sorted(missing_nutrients))}."
            )

        return value

    def validate_name(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "El nombre del alimento no puede estar vacío."
            )

        return value.strip().upper()

    def validate_description(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "The description cannot be empty."
            )

        return value.strip().upper()

    def validate_serving_size(self, value):
        if value != 100:
            raise serializers.ValidationError(
                "The serving size must be exactly 100."
            )

        return value

    def create(self, validated_data):
        # Extract nutrients because they belong to FoodNutrient, not Food.
        nutrients_data = validated_data.pop("nutrients")

        # Create the food before creating its related nutrinets.
        food = Food.objects.create(**validated_data)

        # Associate each nutrient with the newly created food.
        for nutrient_data in nutrients_data:
            FoodNutrient.objects.create(
                food=food,
                **nutrient_data
            )

        return food

    def update(self, instance, validated_data):
        nutrients_data = validated_data.pop("nutrients", None)

        # Update the food fields.
        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        instance.save()

        # Replace the existing nutrients when provided.
        if nutrients_data is not None:
            instance.nutrients.all().delete()

            for nutrient_data in nutrients_data:
                FoodNutrient.objects.create(
                    food=instance,
                    **nutrient_data
                )

        return instance


class FoodReadSerializer(serializers.ModelSerializer):
    category = FoodCategorySerializer(read_only=True)
    nutrients = FoodNutrientSerializer(
        many=True,
        read_only=True
    )

    class Meta:
        model = Food
        fields = [
            "id",
            "category",
            "name",
            "description",
            "serving_size",
            "serving_unit",
            "nutrients",
            "created_at",
            "updated_at"
        ]


class ConsumptionItemSerializer(StrictFieldsMixin, serializers.ModelSerializer):
    food_id = serializers.PrimaryKeyRelatedField(
        source="food",
        queryset=Food.objects.all()
    )

    class Meta:
        model = ConsumptionItem
        fields = [
            "id",
            "food_id",
            "quantity",
            "calories",
            "protein",
            "carbohydrates",
            "fat",
            "fiber",
            "sugar",
            "sodium"
        ]

        read_only_fields = [
            "id",
            "calories",
            "protein",
            "carbohydrates",
            "fat",
            "fiber",
            "sugar",
            "sodium"
        ]

    def get_fields(self):
        fields = super().get_fields()

        for field_name in [
            "calories",
            "protein",
            "carbohydrates",
            "fat",
            "fiber",
            "sugar",
            "sodium"
        ]:
            fields[field_name].required = False

        return fields

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError(
                "Quantity must be greater than zero."
            )

        return value


class ConsumptionRecordSerializer(StrictFieldsMixin, serializers.ModelSerializer):
    consumption_items = ConsumptionItemSerializer(
        many=True,
        allow_empty=False
    )
    notes = serializers.CharField(
        allow_blank=True
    )

    class Meta:
        model = ConsumptionRecord
        fields = [
            "id",
            "user_id",
            "consumed_at",
            "notes",
            "consumption_items",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "created_at"
        ]

    def validate_consumed_at(self, value):
        if value > timezone.now():
            raise serializers.ValidationError(
                "Consumption date and time cannot be in the future"
            )

        return value

    def validate_notes(self, value):
        return value.strip().upper()

    def create(self, validated_data):
        items_data = validated_data.pop("consumption_items")

        with transaction.atomic():
            record = ConsumptionRecord.objects.create(**validated_data)

            for item_data in items_data:
                food = item_data["food"]
                quantity = item_data["quantity"]

                nutrients = {
                    nutrient.nutrient_type: nutrient
                    for nutrient in food.nutrients.all()
                }

                def calculate_nutrient(nutrient_type):
                    nutrient = nutrients.get(nutrient_type)

                    if nutrient is None:
                        raise serializers.ValidationError({
                            "consumption_items": (
                                f"Food '{food.name}' is missing "
                                f"the nutrient '{nutrient_type}'"
                            )
                        })

                    expected_unit = (
                        "KCAL" if nutrient_type == "CALORIES"
                        else "MG" if nutrient_type == "SODIUM"
                        else "G"
                    )

                    if nutrient.unit != expected_unit:
                        raise serializers.ValidationError({
                            "consumption_items": (
                                f"Food '{food.name}' has an invalid unit "
                                f"for nutrient '{nutrient_type}'. "
                                f"Expected '{expected_unit}'."
                            )
                        })

                    return (
                        (nutrient.amount * quantity / Decimal("100"))
                        .quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    )

                nutrition_data = {
                    "calories": calculate_nutrient("CALORIES"),
                    "protein": calculate_nutrient("PROTEIN"),
                    "carbohydrates": calculate_nutrient("CARBOHYDRATES"),
                    "fat": calculate_nutrient("FAT"),
                    "fiber": calculate_nutrient("FIBER"),
                    "sugar": calculate_nutrient("SUGAR"),
                    "sodium": calculate_nutrient("SODIUM")
                }

                ConsumptionItem.objects.create(
                    consumption=record,
                    food=food,
                    quantity=quantity,
                    **nutrition_data
                )

        return record


class ConsumptionItemReadSerializer(serializers.ModelSerializer):
    food = serializers.CharField(
        source="food.name",
        read_only=True
    )

    serving_unit = serializers.CharField(
        source="food.serving_unit",
        read_only=True
    )

    class Meta:
        model = ConsumptionItem
        fields = [
            "id",
            "food",
            "quantity",
            "serving_unit",
            "calories",
            "protein",
            "carbohydrates",
            "fat",
            "fiber",
            "sugar",
            "sodium"
        ]


class ConsumptionHistorySerializer(serializers.ModelSerializer):
    consumption_items = ConsumptionItemReadSerializer(
        many=True,
        read_only=True
    )

    class Meta:
        model = ConsumptionRecord
        fields = [
            "id",
            "consumed_at",
            "notes",
            "consumption_items",
            "created_at"
        ]


class NutritionalGoalProposalSerializer(
    StrictFieldsMixin,
    serializers.Serializer
):
    goal_id = serializers.UUIDField()

    def validate_goal_id(self, value):
        if not Goal.objects.filter(id=value).exists():
            raise serializers.ValidationError(
                "The selected nutritional goal does not exist."
            )

        return value


class NutritionalGoalSerializer(
    StrictFieldsMixin,
    serializers.ModelSerializer
):
    goal_id = serializers.PrimaryKeyRelatedField(
        queryset=Goal.objects.all(),
        source="goal"
    )

    class Meta:
        model = NutritionalGoal
        fields = [
            "id",
            "goal_id",
            "calories",
            "protein",
            "carbohydrates",
            "fat",
            "fiber",
            "sugar",
            "sodium",
            "start_date",
            "end_date",
            "is_active",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "start_date",
            "is_active",
            "created_at",
        ]

    def validate(self, attrs):
        # Reject fields controlled by the backend.
        read_only_input_fields = [
            "start_date",
            "is_active",
            "created_at",
        ]

        for field in read_only_input_fields:
            if field in self.initial_data:
                raise serializers.ValidationError({
                    field: "This field is assigned automatically."
                })

        end_date = attrs.get("end_date")

        if end_date and end_date < timezone.localdate():
            raise serializers.ValidationError({
                "end_date": "End date cannot be in the past."
            })

        positive_fields = [
            "calories",
            "protein",
            "carbohydrates",
            "fat",
            "fiber",
            "sodium",
        ]

        for field in positive_fields:
            value = attrs.get(field)

            if value is not None and value <= Decimal("0"):
                raise serializers.ValidationError({
                    field: "This value must be greater than zero."
                })

        sugar = attrs.get("sugar")

        if sugar is not None and sugar < Decimal("0"):
            raise serializers.ValidationError({
                "sugar": "Sugar cannot be negative."
            })

        return attrs
