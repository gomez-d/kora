"""Activity event catalog for the Business microservice."""

# Service identifier.
SERVICE_NAME = "svc-business"


# Activity categories.
BUSINESS_ACTIVITY = "business_activity"
AI_REQUEST_ACTIVITY = "ai_request_activity"


# Business activity events.
NUTRITIONAL_PROFILE_CREATED = "nutritional_profile_created"
NUTRITIONAL_PROFILE_UPDATED = "nutritional_profile_updated"

FOOD_CATEGORY_CREATED = "food_category_created"

FOOD_CREATED = "food_created"
FOOD_UPDATED = "food_updated"
FOOD_DELETED = "food_deleted"

CONSUMPTION_CREATED = "consumption_created"
CONSUMPTION_UPDATED = "consumption_updated"


# AI request activity events.
FOOD_RECOGNITION_REQUESTED = "food_recognition_requested"
FOOD_RECOGNITION_CONFIRMED = "food_recognition_confirmed"
FOOD_RECOGNITION_REJECTED = "food_recognition_rejected"

LLM_RECOMMENDATION_REQUESTED = "llm_recommendation_requested"


# Event-to-category mapping.
EVENT_CATEGORIES = {
    NUTRITIONAL_PROFILE_CREATED: BUSINESS_ACTIVITY,
    NUTRITIONAL_PROFILE_UPDATED: BUSINESS_ACTIVITY,
    FOOD_CATEGORY_CREATED: BUSINESS_ACTIVITY,
    FOOD_CREATED: BUSINESS_ACTIVITY,
    FOOD_UPDATED: BUSINESS_ACTIVITY,
    FOOD_DELETED: BUSINESS_ACTIVITY,
    CONSUMPTION_CREATED: BUSINESS_ACTIVITY,
    CONSUMPTION_UPDATED: BUSINESS_ACTIVITY,

    FOOD_RECOGNITION_REQUESTED: AI_REQUEST_ACTIVITY,
    FOOD_RECOGNITION_CONFIRMED: AI_REQUEST_ACTIVITY,
    FOOD_RECOGNITION_REJECTED: AI_REQUEST_ACTIVITY,
    LLM_RECOMMENDATION_REQUESTED: AI_REQUEST_ACTIVITY,
}


# Events authorized for the Business microservice.
ALLOWED_EVENTS = frozenset(EVENT_CATEGORIES)