"""
Seed the Kora food catalog from the vision/ingredient vocabulary.

Usage (inside svc-business container or local venv):
    python manage.py seed_food_catalog
    python manage.py seed_food_catalog --force   # recreate missing only; never deletes

Creates categories if needed, then foods with serving_size=100 and all
required nutrients (approximate values per 100 g / 100 ml).
"""

from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from nutrition.models import Food, FoodCategory, FoodNutrient


# Approximate macros per 100 g (or 100 ml for liquids). Good enough for catalog + consumption.
# Keys: calories (kcal), protein, carbs, fat, fiber, sugar (g), sodium (mg)
DEFAULTS = {
    "calories": 100,
    "protein": 5,
    "carbs": 15,
    "fat": 2,
    "fiber": 2,
    "sugar": 3,
    "sodium": 50,
}

# ingredient_name_lower -> nutrition overrides (optional)
NUTRIENTS = {
    "rice": {"calories": 130, "protein": 2.7, "carbs": 28, "fat": 0.3, "fiber": 0.4, "sugar": 0.1, "sodium": 1},
    "beans": {"calories": 127, "protein": 8.7, "carbs": 22.8, "fat": 0.5, "fiber": 6.4, "sugar": 0.3, "sodium": 2},
    "grilled beef": {"calories": 250, "protein": 26, "carbs": 0, "fat": 15, "fiber": 0, "sugar": 0, "sodium": 55},
    "chicken": {"calories": 165, "protein": 31, "carbs": 0, "fat": 3.6, "fiber": 0, "sugar": 0, "sodium": 74},
    "pork": {"calories": 242, "protein": 27, "carbs": 0, "fat": 14, "fiber": 0, "sugar": 0, "sodium": 62},
    "turkey": {"calories": 135, "protein": 29, "carbs": 0, "fat": 1.5, "fiber": 0, "sugar": 0, "sodium": 50},
    "fish": {"calories": 120, "protein": 22, "carbs": 0, "fat": 3, "fiber": 0, "sugar": 0, "sodium": 60},
    "salmon": {"calories": 208, "protein": 20, "carbs": 0, "fat": 13, "fiber": 0, "sugar": 0, "sodium": 59},
    "tuna": {"calories": 132, "protein": 28, "carbs": 0, "fat": 1.3, "fiber": 0, "sugar": 0, "sodium": 40},
    "shrimp": {"calories": 99, "protein": 24, "carbs": 0.2, "fat": 0.3, "fiber": 0, "sugar": 0, "sodium": 111},
    "egg": {"calories": 155, "protein": 13, "carbs": 1.1, "fat": 11, "fiber": 0, "sugar": 1.1, "sodium": 124},
    "cheese": {"calories": 350, "protein": 22, "carbs": 2.4, "fat": 28, "fiber": 0, "sugar": 0.5, "sodium": 620},
    "milk": {"calories": 61, "protein": 3.2, "carbs": 4.8, "fat": 3.3, "fiber": 0, "sugar": 4.8, "sodium": 44},
    "yogurt": {"calories": 59, "protein": 10, "carbs": 3.6, "fat": 0.4, "fiber": 0, "sugar": 3.2, "sodium": 36},
    "bread": {"calories": 265, "protein": 9, "carbs": 49, "fat": 3.2, "fiber": 2.7, "sugar": 5, "sodium": 491},
    "tortilla": {"calories": 237, "protein": 6.3, "carbs": 40, "fat": 5.8, "fiber": 2.5, "sugar": 1, "sodium": 420},
    "pasta": {"calories": 131, "protein": 5, "carbs": 25, "fat": 1.1, "fiber": 1.8, "sugar": 0.6, "sodium": 1},
    "noodles": {"calories": 138, "protein": 4.5, "carbs": 25, "fat": 2.1, "fiber": 1.2, "sugar": 0.4, "sodium": 5},
    "oatmeal": {"calories": 68, "protein": 2.4, "carbs": 12, "fat": 1.4, "fiber": 1.7, "sugar": 0.3, "sodium": 4},
    "cereal": {"calories": 360, "protein": 8, "carbs": 80, "fat": 2, "fiber": 5, "sugar": 20, "sodium": 400},
    "potato": {"calories": 77, "protein": 2, "carbs": 17, "fat": 0.1, "fiber": 2.2, "sugar": 0.8, "sodium": 6},
    "sweet potato": {"calories": 86, "protein": 1.6, "carbs": 20, "fat": 0.1, "fiber": 3, "sugar": 4.2, "sodium": 55},
    "french fries": {"calories": 312, "protein": 3.4, "carbs": 41, "fat": 15, "fiber": 3.8, "sugar": 0.3, "sodium": 210},
    "mashed potatoes": {"calories": 83, "protein": 1.9, "carbs": 15, "fat": 2, "fiber": 1.3, "sugar": 1.2, "sodium": 250},
    "carrot": {"calories": 41, "protein": 0.9, "carbs": 10, "fat": 0.2, "fiber": 2.8, "sugar": 4.7, "sodium": 69},
    "broccoli": {"calories": 34, "protein": 2.8, "carbs": 7, "fat": 0.4, "fiber": 2.6, "sugar": 1.7, "sodium": 33},
    "cauliflower": {"calories": 25, "protein": 1.9, "carbs": 5, "fat": 0.3, "fiber": 2, "sugar": 1.9, "sodium": 30},
    "spinach": {"calories": 23, "protein": 2.9, "carbs": 3.6, "fat": 0.4, "fiber": 2.2, "sugar": 0.4, "sodium": 79},
    "lettuce": {"calories": 15, "protein": 1.4, "carbs": 2.9, "fat": 0.2, "fiber": 1.3, "sugar": 0.8, "sodium": 28},
    "cabbage": {"calories": 25, "protein": 1.3, "carbs": 6, "fat": 0.1, "fiber": 2.5, "sugar": 3.2, "sodium": 18},
    "cucumber": {"calories": 16, "protein": 0.7, "carbs": 3.6, "fat": 0.1, "fiber": 0.5, "sugar": 1.7, "sodium": 2},
    "tomato": {"calories": 18, "protein": 0.9, "carbs": 3.9, "fat": 0.2, "fiber": 1.2, "sugar": 2.6, "sodium": 5},
    "onion": {"calories": 40, "protein": 1.1, "carbs": 9.3, "fat": 0.1, "fiber": 1.7, "sugar": 4.2, "sodium": 4},
    "garlic": {"calories": 149, "protein": 6.4, "carbs": 33, "fat": 0.5, "fiber": 2.1, "sugar": 1, "sodium": 17},
    "bell pepper": {"calories": 31, "protein": 1, "carbs": 6, "fat": 0.3, "fiber": 2.1, "sugar": 4.2, "sodium": 4},
    "jalapeno": {"calories": 29, "protein": 0.9, "carbs": 6.5, "fat": 0.4, "fiber": 2.8, "sugar": 4.1, "sodium": 3},
    "corn": {"calories": 86, "protein": 3.3, "carbs": 19, "fat": 1.2, "fiber": 2.7, "sugar": 3.2, "sodium": 15},
    "peas": {"calories": 81, "protein": 5.4, "carbs": 14, "fat": 0.4, "fiber": 5.1, "sugar": 5.7, "sodium": 5},
    "green beans": {"calories": 31, "protein": 1.8, "carbs": 7, "fat": 0.1, "fiber": 2.7, "sugar": 3.3, "sodium": 6},
    "zucchini": {"calories": 17, "protein": 1.2, "carbs": 3.1, "fat": 0.3, "fiber": 1, "sugar": 2.5, "sodium": 8},
    "eggplant": {"calories": 25, "protein": 1, "carbs": 6, "fat": 0.2, "fiber": 3, "sugar": 3.5, "sodium": 2},
    "mushroom": {"calories": 22, "protein": 3.1, "carbs": 3.3, "fat": 0.3, "fiber": 1, "sugar": 2, "sodium": 5},
    "avocado": {"calories": 160, "protein": 2, "carbs": 8.5, "fat": 15, "fiber": 6.7, "sugar": 0.7, "sodium": 7},
    "pumpkin": {"calories": 26, "protein": 1, "carbs": 6.5, "fat": 0.1, "fiber": 0.5, "sugar": 2.8, "sodium": 1},
    "beetroot": {"calories": 43, "protein": 1.6, "carbs": 10, "fat": 0.2, "fiber": 2.8, "sugar": 7, "sodium": 78},
    "celery": {"calories": 16, "protein": 0.7, "carbs": 3, "fat": 0.2, "fiber": 1.6, "sugar": 1.3, "sodium": 80},
    "asparagus": {"calories": 20, "protein": 2.2, "carbs": 3.9, "fat": 0.1, "fiber": 2.1, "sugar": 1.9, "sodium": 2},
    "radish": {"calories": 16, "protein": 0.7, "carbs": 3.4, "fat": 0.1, "fiber": 1.6, "sugar": 1.9, "sodium": 39},
    "chickpeas": {"calories": 164, "protein": 8.9, "carbs": 27, "fat": 2.6, "fiber": 7.6, "sugar": 4.8, "sodium": 7},
    "lentils": {"calories": 116, "protein": 9, "carbs": 20, "fat": 0.4, "fiber": 7.9, "sugar": 1.8, "sodium": 2},
    "apple": {"calories": 52, "protein": 0.3, "carbs": 14, "fat": 0.2, "fiber": 2.4, "sugar": 10, "sodium": 1},
    "banana": {"calories": 89, "protein": 1.1, "carbs": 23, "fat": 0.3, "fiber": 2.6, "sugar": 12, "sodium": 1},
    "orange": {"calories": 47, "protein": 0.9, "carbs": 12, "fat": 0.1, "fiber": 2.4, "sugar": 9, "sodium": 0},
    "lemon": {"calories": 29, "protein": 1.1, "carbs": 9, "fat": 0.3, "fiber": 2.8, "sugar": 2.5, "sodium": 2},
    "lime": {"calories": 30, "protein": 0.7, "carbs": 11, "fat": 0.2, "fiber": 2.8, "sugar": 1.7, "sodium": 2},
    "strawberry": {"calories": 32, "protein": 0.7, "carbs": 7.7, "fat": 0.3, "fiber": 2, "sugar": 4.9, "sodium": 1},
    "blueberry": {"calories": 57, "protein": 0.7, "carbs": 14, "fat": 0.3, "fiber": 2.4, "sugar": 10, "sodium": 1},
    "raspberry": {"calories": 52, "protein": 1.2, "carbs": 12, "fat": 0.7, "fiber": 6.5, "sugar": 4.4, "sodium": 1},
    "blackberry": {"calories": 43, "protein": 1.4, "carbs": 10, "fat": 0.5, "fiber": 5.3, "sugar": 4.9, "sodium": 1},
    "grape": {"calories": 69, "protein": 0.7, "carbs": 18, "fat": 0.2, "fiber": 0.9, "sugar": 16, "sodium": 2},
    "watermelon": {"calories": 30, "protein": 0.6, "carbs": 8, "fat": 0.2, "fiber": 0.4, "sugar": 6, "sodium": 1},
    "melon": {"calories": 34, "protein": 0.8, "carbs": 8, "fat": 0.2, "fiber": 0.9, "sugar": 8, "sodium": 16},
    "pineapple": {"calories": 50, "protein": 0.5, "carbs": 13, "fat": 0.1, "fiber": 1.4, "sugar": 10, "sodium": 1},
    "mango": {"calories": 60, "protein": 0.8, "carbs": 15, "fat": 0.4, "fiber": 1.6, "sugar": 14, "sodium": 1},
    "papaya": {"calories": 43, "protein": 0.5, "carbs": 11, "fat": 0.3, "fiber": 1.7, "sugar": 8, "sodium": 8},
    "kiwi": {"calories": 61, "protein": 1.1, "carbs": 15, "fat": 0.5, "fiber": 3, "sugar": 9, "sodium": 3},
    "peach": {"calories": 39, "protein": 0.9, "carbs": 10, "fat": 0.3, "fiber": 1.5, "sugar": 8, "sodium": 0},
    "pear": {"calories": 57, "protein": 0.4, "carbs": 15, "fat": 0.1, "fiber": 3.1, "sugar": 10, "sodium": 1},
    "plum": {"calories": 46, "protein": 0.7, "carbs": 11, "fat": 0.3, "fiber": 1.4, "sugar": 10, "sodium": 0},
    "cherry": {"calories": 50, "protein": 1, "carbs": 12, "fat": 0.3, "fiber": 1.6, "sugar": 8, "sodium": 0},
    "coconut": {"calories": 354, "protein": 3.3, "carbs": 15, "fat": 33, "fiber": 9, "sugar": 6, "sodium": 20},
    "pomegranate": {"calories": 83, "protein": 1.7, "carbs": 19, "fat": 1.2, "fiber": 4, "sugar": 14, "sodium": 3},
    "walnut": {"calories": 654, "protein": 15, "carbs": 14, "fat": 65, "fiber": 6.7, "sugar": 2.6, "sodium": 2},
    "almond": {"calories": 579, "protein": 21, "carbs": 22, "fat": 50, "fiber": 12.5, "sugar": 4.4, "sodium": 1},
    "peanut": {"calories": 567, "protein": 26, "carbs": 16, "fat": 49, "fiber": 8.5, "sugar": 4.7, "sodium": 18},
    "cashew": {"calories": 553, "protein": 18, "carbs": 30, "fat": 44, "fiber": 3.3, "sugar": 5.9, "sodium": 12},
    "pistachio": {"calories": 560, "protein": 20, "carbs": 28, "fat": 45, "fiber": 10, "sugar": 7.7, "sodium": 1},
    "chia seeds": {"calories": 486, "protein": 17, "carbs": 42, "fat": 31, "fiber": 34, "sugar": 0, "sodium": 16},
    "flax seeds": {"calories": 534, "protein": 18, "carbs": 29, "fat": 42, "fiber": 27, "sugar": 1.6, "sodium": 30},
    "sunflower seeds": {"calories": 584, "protein": 21, "carbs": 20, "fat": 51, "fiber": 8.6, "sugar": 2.6, "sodium": 9},
    "peanut butter": {"calories": 588, "protein": 25, "carbs": 20, "fat": 50, "fiber": 6, "sugar": 9, "sodium": 376},
    "olive oil": {"calories": 884, "protein": 0, "carbs": 0, "fat": 100, "fiber": 0, "sugar": 0, "sodium": 2},
    "butter": {"calories": 717, "protein": 0.9, "carbs": 0.1, "fat": 81, "fiber": 0, "sugar": 0.1, "sodium": 11},
    "honey": {"calories": 304, "protein": 0.3, "carbs": 82, "fat": 0, "fiber": 0.2, "sugar": 82, "sodium": 4},
    "sugar": {"calories": 387, "protein": 0, "carbs": 100, "fat": 0, "fiber": 0, "sugar": 100, "sodium": 1},
    "salt": {"calories": 0, "protein": 0, "carbs": 0, "fat": 0, "fiber": 0, "sugar": 0, "sodium": 38758},
    "tomato sauce": {"calories": 29, "protein": 1.3, "carbs": 5.3, "fat": 0.2, "fiber": 1.5, "sugar": 3.5, "sodium": 420},
    "mayonnaise": {"calories": 680, "protein": 1, "carbs": 0.6, "fat": 75, "fiber": 0, "sugar": 0.6, "sodium": 635},
    "mustard": {"calories": 66, "protein": 4, "carbs": 5, "fat": 4, "fiber": 3, "sugar": 1, "sodium": 1135},
    "ketchup": {"calories": 112, "protein": 1.3, "carbs": 26, "fat": 0.2, "fiber": 0.3, "sugar": 22, "sodium": 907},
    "guacamole": {"calories": 150, "protein": 2, "carbs": 8, "fat": 13, "fiber": 5, "sugar": 1, "sodium": 250},
    "hummus": {"calories": 166, "protein": 8, "carbs": 14, "fat": 10, "fiber": 6, "sugar": 0.3, "sodium": 379},
    "salsa": {"calories": 36, "protein": 1.5, "carbs": 7, "fat": 0.2, "fiber": 1.4, "sugar": 4, "sodium": 430},
    "chocolate": {"calories": 546, "protein": 4.9, "carbs": 61, "fat": 31, "fiber": 7, "sugar": 48, "sodium": 24},
    "tofu": {"calories": 76, "protein": 8, "carbs": 1.9, "fat": 4.8, "fiber": 0.3, "sugar": 0.6, "sodium": 7},
    "tempeh": {"calories": 192, "protein": 20, "carbs": 7.6, "fat": 11, "fiber": 0, "sugar": 0, "sodium": 9},
    "granola": {"calories": 471, "protein": 10, "carbs": 64, "fat": 20, "fiber": 7, "sugar": 20, "sodium": 25},
}

# Group ingredients into categories (name, description)
CATEGORIES = {
    "CEREALS AND GRAINS": {
        "description": "RICE, PASTA, BREADS AND GRAIN PRODUCTS",
        "items": [
            "rice", "bread", "tortilla", "pasta", "noodles", "oatmeal", "cereal", "granola",
        ],
    },
    "PROTEINS": {
        "description": "MEAT, FISH, EGGS AND PLANT PROTEINS",
        "items": [
            "grilled beef", "chicken", "pork", "turkey", "fish", "salmon", "tuna", "shrimp",
            "egg", "tofu", "tempeh",
        ],
    },
    "LEGUMES": {
        "description": "BEANS, LENTILS AND RELATED",
        "items": ["beans", "chickpeas", "lentils"],
    },
    "DAIRY": {
        "description": "MILK, YOGURT AND CHEESE",
        "items": ["cheese", "milk", "yogurt"],
    },
    "VEGETABLES": {
        "description": "FRESH AND COOKED VEGETABLES",
        "items": [
            "potato", "sweet potato", "french fries", "mashed potatoes", "carrot", "broccoli",
            "cauliflower", "spinach", "lettuce", "cabbage", "cucumber", "tomato", "onion",
            "garlic", "bell pepper", "jalapeno", "corn", "peas", "green beans", "zucchini",
            "eggplant", "mushroom", "avocado", "pumpkin", "beetroot", "celery", "asparagus",
            "radish",
        ],
    },
    "FRUITS": {
        "description": "FRESH FRUITS",
        "items": [
            "apple", "banana", "orange", "lemon", "lime", "strawberry", "blueberry",
            "raspberry", "blackberry", "grape", "watermelon", "melon", "pineapple", "mango",
            "papaya", "kiwi", "peach", "pear", "plum", "cherry", "coconut", "pomegranate",
        ],
    },
    "NUTS AND SEEDS": {
        "description": "NUTS, SEEDS AND BUTTERS",
        "items": [
            "walnut", "almond", "peanut", "cashew", "pistachio", "chia seeds",
            "flax seeds", "sunflower seeds", "peanut butter",
        ],
    },
    "CONDIMENTS AND OILS": {
        "description": "OILS, SAUCES AND CONDIMENTS",
        "items": [
            "olive oil", "butter", "honey", "sugar", "salt", "tomato sauce", "mayonnaise",
            "mustard", "ketchup", "guacamole", "hummus", "salsa", "chocolate",
        ],
    },
}

# Liquids use ML serving unit
ML_ITEMS = {"milk", "olive oil", "yogurt"}


def nutrients_for(name: str):
    base = dict(DEFAULTS)
    base.update(NUTRIENTS.get(name.lower(), {}))
    return [
        {"nutrient_type": "CALORIES", "amount": Decimal(str(base["calories"])), "unit": "KCAL"},
        {"nutrient_type": "PROTEIN", "amount": Decimal(str(base["protein"])), "unit": "G"},
        {"nutrient_type": "CARBOHYDRATES", "amount": Decimal(str(base["carbs"])), "unit": "G"},
        {"nutrient_type": "FAT", "amount": Decimal(str(base["fat"])), "unit": "G"},
        {"nutrient_type": "FIBER", "amount": Decimal(str(base["fiber"])), "unit": "G"},
        {"nutrient_type": "SUGAR", "amount": Decimal(str(base["sugar"])), "unit": "G"},
        {"nutrient_type": "SODIUM", "amount": Decimal(str(base["sodium"])), "unit": "MG"},
    ]


class Command(BaseCommand):
    help = "Seed food categories and foods from the vision ingredient vocabulary."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Skip foods that already exist (default). Does not delete data.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        created_categories = 0
        created_foods = 0
        skipped_foods = 0

        for cat_name, meta in CATEGORIES.items():
            category, was_created = FoodCategory.objects.get_or_create(
                name=cat_name,
                defaults={"description": meta["description"]},
            )
            if was_created:
                created_categories += 1
                self.stdout.write(self.style.SUCCESS(f"Category: {cat_name}"))

            for item in meta["items"]:
                food_name = item.strip().upper()
                if Food.objects.filter(name__iexact=food_name).exists():
                    skipped_foods += 1
                    continue

                unit = "ML" if item.lower() in ML_ITEMS else "G"
                food = Food.objects.create(
                    category=category,
                    name=food_name,
                    description=f"STANDARD PORTION OF {food_name} (PER 100 {unit}).",
                    serving_size=Decimal("100.00"),
                    serving_unit=unit,
                )
                for n in nutrients_for(item):
                    FoodNutrient.objects.create(food=food, **n)
                created_foods += 1
                self.stdout.write(f"  + {food_name}")

        self.stdout.write(
            self.style.SUCCESS(
                f"Done. categories_created={created_categories} "
                f"foods_created={created_foods} foods_skipped={skipped_foods}"
            )
        )
