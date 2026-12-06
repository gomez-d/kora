from .activity_schema_validator import InvalidActivityEventError


SELF_ACTOR_EVENTS = frozenset({
    "login_succeeded",
    "user_updated",
    "nutritional_profile_created",
    "nutritional_profile_updated",
    "consumption_created",
    "consumption_updated",
    "food_recognition_requested",
    "food_recognition_confirmed",
    "food_recognition_rejected",
    "llm_recommendation_requested",
})

OPTIONAL_SELF_ACTOR_EVENTS = frozenset({
    "food_recognition_started",
    "food_recognition_completed",
    "food_recognition_failed",
    "llm_recommendation_started",
    "llm_recommendation_completed",
    "llm_recommendation_failed",
    "conversation_memory_cleared",
})

ALLOWED_MODIFIED_FIELDS = {
    "user_updated": frozenset({
        "email",
        "first_name",
        "last_name",
        "date_of_birth",
    }),
    "role_updated": frozenset({
        "name",
        "description",
    }),
    "permission_updated": frozenset({
        "name",
        "resource",
        "action",
        "description",
    }),
    "nutritional_profile_updated": frozenset({
        "sex",
        "weight",
        "height",
        "activity_level",
    }),
    "food_updated": frozenset({
        "category_id",
        "name",
        "description",
        "serving_size",
        "serving_unit",
        "nutrients",
    }),
    "consumption_updated": frozenset({
        "consumed_at",
        "notes",
    }),
}


def validate_actor_consistency(document):
    """Validate actor and subject consistency when required."""

    event = document["event"]
    actor_id = document["actor_id"]
    user_id = document["data"].get("user_id")

    if event in SELF_ACTOR_EVENTS:
        if actor_id is None or actor_id != user_id:
            raise InvalidActivityEventError(
                "The event actor does not match the related user."
            )

    elif event in OPTIONAL_SELF_ACTOR_EVENTS:
        if (
            actor_id is not None
            and user_id is not None
            and actor_id != user_id
        ):
            raise InvalidActivityEventError(
                "The event actor does not match the related user."
            )


def validate_modified_fields(document):
    """Validate event-specific modified field names."""

    event = document["event"]
    allowed_fields = ALLOWED_MODIFIED_FIELDS.get(event)

    if allowed_fields is None:
        return

    modified_fields = set(
        document["data"]["modified_fields"]
    )

    if not modified_fields.issubset(allowed_fields):
        raise InvalidActivityEventError(
            "The activity event contains unauthorized modified fields."
        )


def validate_activity_semantics(document):
    """Validate semantic rules of a schema-validated activity event."""

    validate_actor_consistency(document)
    validate_modified_fields(document)

    return document