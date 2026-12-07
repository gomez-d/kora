"""Cross-service activity event contract checks for HU-047-T05."""

import importlib
import json
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
RECEIVER = ROOT / "svc-unstructured-data"
PRODUCERS = {
    "svc-identity": (14, "activity.event_builder"),
    "svc-business": (12, "activity.event_builder"),
    "svc-ai": (10, "app.activity.event_builder"),
}

MODIFIED_FIELDS = {
    "user_updated": ["email", "first_name", "last_name", "date_of_birth"],
    "role_updated": ["name", "description"],
    "permission_updated": ["name", "resource", "action", "description"],
    "nutritional_profile_updated": ["sex", "weight", "height", "activity_level"],
    "food_updated": ["category_id", "name", "description", "serving_size", "serving_unit", "nutrients"],
    "consumption_updated": ["consumed_at", "notes"],
}


def generate_documents(service):
    """Run each producer in an isolated Python process."""
    _, module_name = PRODUCERS[service]
    sys.path.insert(0, str(ROOT / service))
    builder = importlib.import_module(module_name)
    documents = []

    fields_by_event = getattr(builder, "EVENT_DATA_FIELDS", None)
    if fields_by_event is None:
        fields_by_event = builder.EVENT_REQUIRED_FIELDS

    if set(fields_by_event) != set(builder.ALLOWED_EVENTS):
        raise AssertionError(f"{service}: data fields and catalog differ")

    user_id = str(uuid4())
    request_id = str(uuid4())
    metadata = {
        "correlation_id": str(uuid4()),
        "source_event_id": str(uuid4()),
        "duration_ms": 150,
    }

    for event in sorted(builder.ALLOWED_EVENTS):
        data = {}
        for field in sorted(fields_by_event[event]):
            if field == "modified_fields":
                data[field] = MODIFIED_FIELDS[event]
            elif field == "user_id":
                data[field] = user_id
            elif field == "request_id":
                data[field] = request_id
            elif field == "conversation_id":
                data[field] = "conversation_001"
            elif field == "message_id":
                data[field] = "1796106240000-0"
            elif field == "attempt_number":
                data[field] = 2
            elif field == "attempt_count":
                data[field] = 0
            elif field == "processing_mode":
                data[field] = "sync"
            elif field == "guardrail_type":
                data[field] = "out_of_scope"
            elif field == "model_called":
                data[field] = False
            elif field == "error_code":
                data[field] = {
                    "food_recognition_failed": "model_error",
                    "llm_recommendation_failed": "llm_error",
                    "ai_message_dead_lettered": "invalid_message",
                }[event]
            elif field.endswith("_id"):
                data[field] = str(uuid4())
            else:
                raise AssertionError(f"Unknown fixture field: {field}")

        actor = None if event == "user_registered" else user_id
        if service == "svc-ai":
            if event in builder.WORKER_EVENTS:
                actor = None
            optional = builder.EVENT_OPTIONAL_FIELDS.get(event, set())
            if "user_id" in optional:
                data["user_id"] = user_id
            if "request_id" in optional:
                data["request_id"] = request_id

        variants = [(actor, data)]
        if service == "svc-ai" and event in builder.PROCESSING_EVENTS:
            variants.append((None, {**data, "processing_mode": "async"}))
        elif event in ("conversation_memory_cleared", "llm_guardrail_triggered"):
            variants.append((None, data))

        for event_actor, event_data in variants:
            documents.append(builder.build_activity_event(
                event=event,
                actor_id=event_actor,
                data=event_data,
                metadata=metadata,
            ))

    print(json.dumps({
        "catalog": builder.EVENT_CATEGORIES,
        "allowed": sorted(builder.ALLOWED_EVENTS),
        "documents": documents,
    }))


def verify():
    """Validate real producer documents with the receiver validators."""
    sys.path.insert(0, str(RECEIVER))
    from documents.activity_schema_validator import (
        ACTIVITY_SCHEMA_PATH,
        validate_activity_event,
    )
    from documents.activity_semantic_validator import (
        validate_activity_semantics,
    )

    schema = json.loads(ACTIVITY_SCHEMA_PATH.read_text(encoding="utf-8"))
    expected = {}
    for branch in schema["oneOf"]:
        props = branch["properties"]
        event = props["event"]["const"]
        if event in expected:
            raise AssertionError(f"Duplicate schema branch: {event}")
        expected[event] = (props["service"]["const"], props["category"]["const"])

    if len(expected) != 36 or set(expected) != set(schema["properties"]["event"]["enum"]):
        raise AssertionError("Unexpected receiver catalog")

    covered = set()
    total = 0
    for service, (expected_count, _) in PRODUCERS.items():
        result = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "--producer", service],
            check=True,
            capture_output=True,
            text=True,
        )
        payload = json.loads(result.stdout)
        catalog = {
            event: category
            for event, (source, category) in expected.items()
            if source == service
        }
        if len(catalog) != expected_count or payload["catalog"] != catalog:
            raise AssertionError(f"{service}: catalog mismatch")
        if set(payload["allowed"]) != set(catalog):
            raise AssertionError(f"{service}: allowed events mismatch")

        documents = payload["documents"]
        if {doc["event"] for doc in documents} != set(catalog):
            raise AssertionError(f"{service}: incomplete document coverage")

        for document in documents:
            if document["service"] != service or document["category"] != catalog[document["event"]]:
                raise AssertionError(f"Incorrect source/category: {document['event']}")
            try:
                validate_activity_event(document)
                validate_activity_semantics(document)
            except Exception as exc:
                raise AssertionError(
                    f"{service}: rejected {document['event']}"
                ) from exc

        covered.update(catalog)
        total += len(documents)
        print(f"OK {service}: {len(catalog)} events, {len(documents)} documents")

    if covered != set(expected):
        raise AssertionError("Incomplete catalog coverage")
    print(f"SUCCESS: {len(covered)}/36 event types, {total} documents validated")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--producer":
        generate_documents(sys.argv[2])
    else:
        verify()
