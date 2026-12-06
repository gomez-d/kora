"""Authorized activity events produced by the AI service."""

SERVICE_NAME = "svc-ai"


# Activity categories

AI_PROCESSING = "ai_processing"
CONVERSATION_MANAGEMENT = "conversation_management"
WORKER_OPERATIONS = "worker_operations"


# AI processing events

FOOD_RECOGNITION_STARTED = "food_recognition_started"
FOOD_RECOGNITION_COMPLETED = "food_recognition_completed"
FOOD_RECOGNITION_FAILED = "food_recognition_failed"

LLM_RECOMMENDATION_STARTED = "llm_recommendation_started"
LLM_RECOMMENDATION_COMPLETED = "llm_recommendation_completed"
LLM_RECOMMENDATION_FAILED = "llm_recommendation_failed"


# Conversation management events

CONVERSATION_MEMORY_CLEARED = "conversation_memory_cleared"
LLM_GUARDRAIL_TRIGGERED = "llm_guardrail_triggered"


# Worker operation events

AI_PROCESSING_RETRIED = "ai_processing_retried"
AI_MESSAGE_DEAD_LETTERED = "ai_message_dead_lettered"


# Mapping between events and their authorized categories

EVENT_CATEGORIES = {
    FOOD_RECOGNITION_STARTED: AI_PROCESSING,
    FOOD_RECOGNITION_COMPLETED: AI_PROCESSING,
    FOOD_RECOGNITION_FAILED: AI_PROCESSING,

    LLM_RECOMMENDATION_STARTED: AI_PROCESSING,
    LLM_RECOMMENDATION_COMPLETED: AI_PROCESSING,
    LLM_RECOMMENDATION_FAILED: AI_PROCESSING,

    CONVERSATION_MEMORY_CLEARED: CONVERSATION_MANAGEMENT,
    LLM_GUARDRAIL_TRIGGERED: CONVERSATION_MANAGEMENT,

    AI_PROCESSING_RETRIED: WORKER_OPERATIONS,
    AI_MESSAGE_DEAD_LETTERED: WORKER_OPERATIONS,
}


# Immutable collection of authorized events

ALLOWED_EVENTS = frozenset(EVENT_CATEGORIES)