# Activity Document Schema

**Project:** Kora  
**User story:** HU-047 — Activity History in MongoDB  
**Subtask:** HU-047-T02 — Define the activity history document structure  
**Status:** Proposed design; runtime implementation pending.

## 1. Purpose and scope

This contract specifies the JSON transport representation and proposed BSON storage representation for the 36 activity events in [HU-047-T01](activity_event_catalog.md). It does not implement producers, endpoints, collections, indexes, or persistence. The proposed collection is `activity_history`, separate from security logs and AI results. Only the responsible service emits an activity; the Gateway and persistence service do not duplicate it.

## 2. Common document envelope

| Field | JSON type | Required | Meaning |
| --- | --- | --- | --- |
| `event_id` | UUID v4 string | Yes | Logical event identity, stable across delivery retries |
| `event` | String | Yes | Registered event name (max 64 characters) |
| `category` | String | Yes | Catalog category (max 32 characters) |
| `service` | String | Yes | Authorized producing service (max 32 characters) |
| `timestamp` | String | Yes | Actual occurrence in UTC, `YYYY-MM-DDTHH:mm:ss.sssZ` |
| `actor_id` | UUID string or null | Yes | Verified direct actor, null for permitted automatic/public actions |
| `data` | Object | Yes | Event-specific allowlisted context |
| `metadata` | Object | No | Controlled optional context; default empty object |

UUID strings use lowercase canonical notation. `_id` is not accepted on creation. The source generates the occurrence timestamp and retains it on retry. Public registration uses a null actor; login uses the verified user. Administrative and business operations require an authenticated actor. Async AI processing and worker operations use a null actor; synchronous and conversation operations use a verified actor when applicable. `data.user_id` identifies the related user, not necessarily the actor. Do not fabricate identifiers. Async processing must preserve the related user ID when verified; absence never bypasses authentication.

## 3. Event-specific context

Each event has a closed `data` object. Conditional fields are included only when available from verified sources. All other fields are mandatory.

| Event | Category | Source | Required data | Conditional data |
| --- | --- | --- | --- | --- |
| `user_registered` | user_activity | svc-identity | `user_id` | — |
| `user_updated` | user_activity | svc-identity | `user_id`, `modified_fields` | — |
| `user_deactivated` | user_activity | svc-identity | `user_id` | — |
| `login_succeeded` | user_activity | svc-identity | `user_id` | — |
| `role_created` | rbac_administration | svc-identity | `role_id` | — |
| `role_updated` | rbac_administration | svc-identity | `role_id`, `modified_fields` | — |
| `role_deleted` | rbac_administration | svc-identity | `role_id` | — |
| `permission_created` | rbac_administration | svc-identity | `permission_id` | — |
| `permission_updated` | rbac_administration | svc-identity | `permission_id`, `modified_fields` | — |
| `permission_deleted` | rbac_administration | svc-identity | `permission_id` | — |
| `user_role_assigned` | rbac_administration | svc-identity | `user_id`, `role_id` | — |
| `user_role_removed` | rbac_administration | svc-identity | `user_id`, `role_id` | — |
| `role_permission_assigned` | rbac_administration | svc-identity | `role_id`, `permission_id` | — |
| `role_permission_removed` | rbac_administration | svc-identity | `role_id`, `permission_id` | — |
| `nutritional_profile_created` | business_activity | svc-business | `user_id`, `profile_id` | — |
| `nutritional_profile_updated` | business_activity | svc-business | `user_id`, `profile_id`, `modified_fields` | — |
| `food_category_created` | business_activity | svc-business | `category_id` | — |
| `food_created` | business_activity | svc-business | `food_id` | — |
| `food_updated` | business_activity | svc-business | `food_id`, `modified_fields` | — |
| `food_deleted` | business_activity | svc-business | `food_id` | — |
| `consumption_created` | business_activity | svc-business | `user_id`, `consumption_id` | — |
| `consumption_updated` | business_activity | svc-business | `user_id`, `consumption_id`, `modified_fields` | — |
| `food_recognition_requested` | ai_request_activity | svc-business | `user_id`, `request_id` | — |
| `food_recognition_confirmed` | ai_request_activity | svc-business | `user_id`, `request_id` | — |
| `food_recognition_rejected` | ai_request_activity | svc-business | `user_id`, `request_id` | — |
| `llm_recommendation_requested` | ai_request_activity | svc-business | `user_id`, `request_id` | — |
| `food_recognition_started` | ai_processing | svc-ai | `request_id`, `processing_mode` | `user_id` |
| `food_recognition_completed` | ai_processing | svc-ai | `request_id`, `processing_mode` | `user_id` |
| `food_recognition_failed` | ai_processing | svc-ai | `request_id`, `processing_mode`, `error_code` | `user_id` |
| `llm_recommendation_started` | ai_processing | svc-ai | `request_id`, `processing_mode` | `user_id` |
| `llm_recommendation_completed` | ai_processing | svc-ai | `request_id`, `processing_mode` | `user_id` |
| `llm_recommendation_failed` | ai_processing | svc-ai | `request_id`, `processing_mode`, `error_code` | `user_id` |
| `conversation_memory_cleared` | conversation_management | svc-ai | `conversation_id` | `user_id` |
| `llm_guardrail_triggered` | conversation_management | svc-ai | `request_id`, `guardrail_type`, `model_called` | — |
| `ai_processing_retried` | worker_operations | svc-ai | `message_id`, `attempt_number` | `request_id` |
| `ai_message_dead_lettered` | worker_operations | svc-ai | `message_id`, `attempt_count`, `error_code` | — |

## 4. Field constraints and metadata

Resource, user, request, correlation and source event identifiers are UUIDs. No identity primary key change is proposed. `modified_fields` contains 1–32 unique field names, at most 64 characters each, with no old/new values. The schema checks name syntax only; the exact per-resource allowlists must be derived from actual models and serializers before implementation. Names must represent actual changes and exclude sensitive attributes. `processing_mode` is `sync` or `async`. Guardrails are `medical_diagnosis_redirect` and `out_of_scope`; both require `model_called=false`. `conversation_id` is an opaque validated reference (maximum 128 characters; proposed safe ASCII identifier pattern). `message_id` is a Redis stream ID (maximum 64 characters; numeric pair). Retry attempt numbers start at 2; dead-letter attempt counts start at 0. Proposed counters are bounded by signed 32-bit maximum.

| Failure event | Approved initial error codes |
| --- | --- |
| `food_recognition_failed` | `missing_image_reference`, `image_load_failed`, `model_error`, `unexpected_error` |
| `llm_recommendation_failed` | `missing_prompt`, `llm_service_error`, `llm_error`, `unexpected_error` |
| `ai_message_dead_lettered` | `invalid_message`, `max_attempts_exceeded`, `processing_error` |

The dead-letter codes are proposed safe mappings, not existing handler outputs. `unexpected_error` for vision is a proposed fallback. Confirm mappings in implementation; never copy raw exception messages. All codes are bounded by the enumerated values (under 64 characters).

Optional metadata: `correlation_id` (UUID), `source_event_id` (UUID), `duration_ms` (nonnegative integer, max 2^53−1). Emit only when meaningful and measured or verified; no arbitrary metadata. These are proposed fields, not guaranteed existing capabilities.

## 5. Validation, security and integrity

- VAL-001–008: require known envelope fields and reject unknown root, data and metadata fields; enforce event/category/service mapping and field types.
- VAL-009–015: validate UUIDs, UTC timestamps, conditional actors and identifier formats; verify identity provenance in the producer and receiver. Enable JSON Schema format checking explicitly.
- Apply byte limits to compact UTF-8 JSON (`ensure_ascii=False`, separators comma and colon): data 4 KiB, metadata 1 KiB, complete document 8 KiB. Reject oversized inputs before persistence; enforce transport limits separately.
- Reject credentials, hashes, tokens, recovery links, authorization headers, connection strings, personal and nutritional values, raw prompts, responses, images, conversation content, original Redis payloads and exception details. Validate nested content and constrained values; key denylisting alone is insufficient. Opaque identifiers must be trusted references, not arbitrary user text.
- INT-001–008: unique immutable event ID, append-only records, immutable timestamps and references, reliable source attribution, no recursive activity generation. Use an atomic insert with a unique `event_id` index. On duplicate ID, compare normalized logical content (excluding `_id`, treating omitted metadata as empty); identical content is idempotent success, differing content is conflict. Distinct intentional activities and genuine processing attempts remain separate; repeated delivery must reuse the ID. Worker replay deduplication also requires stable logical event identity across retries/restarts.
- Authenticate and authorize source service independently of the claimed `service` field. A shared token alone does not establish individual source identity. Restrict history reads and prevent generic update/delete bypass. Retention is a separate policy.
- Emit successful changes after commit and only when they actually occur. Capture identifiers before deletion. Verify self-actor equality where applicable, actual active-to-inactive transitions, effective AI outcomes, successful memory removal and successful dead-letter transfer. Guardrail safe responses are not automatic failures.
- Report delivery/persistence failures through sanitized technical logs without falsely reporting a stored event. Do not automatically roll back a successful business operation; delivery recovery remains an implementation concern.

JSON Schema validates document shape, not authentication, actual outcomes, cross-document uniqueness, byte size, exact field allowlists or actor/subject equality. These require additional runtime checks. A format checker is necessary for calendar validity; the timestamp regex alone cannot reject impossible dates.

## 6. JSON and BSON representation

| JSON transport field | BSON storage |
| --- | --- |
| `_id` (absent on creation) | ObjectId generated by driver/database |
| UUID fields, including nested data/metadata | Binary subtype 4 using standard UUID representation |
| `actor_id` when null | Null |
| `timestamp` | BSON Date (UTC milliseconds) |
| `data`, `metadata` | Embedded documents |
| Other strings, arrays, booleans and integers | Corresponding BSON types |

Convert validated UUID strings to Python UUID objects and timestamps to timezone-aware UTC datetime before insertion. Existing `documents/database.py` uses `uuidRepresentation='standard'`. Read back dates as UTC, serialize recursively, return UUIDs as canonical strings, ObjectId as string and dates in the same millisecond UTC format. The existing generic `serialize_document()` only explicitly converts `_id`; activity retrieval needs dedicated recursive conversion. `_id` is physical storage identity, `event_id` is logical idempotency identity.

## 7. Example documents

All identifiers and dates below are synthetic. The examples demonstrate shape, not actual recorded events. Modified field names must be verified against real models before use.

### user_activity

```json
{
    "event_id": "00000000-0000-4000-8000-000000000001",
    "event": "user_registered",
    "category": "user_activity",
    "service": "svc-identity",
    "timestamp": "2026-12-01T06:15:30.125Z",
    "actor_id": null,
    "data": {
        "user_id": "11111111-1111-4111-8111-111111111111"
    },
    "metadata": {}
}
```

### rbac_administration

```json
{
    "event_id": "00000000-0000-4000-8000-000000000005",
    "event": "role_created",
    "category": "rbac_administration",
    "service": "svc-identity",
    "timestamp": "2026-12-01T06:15:30.125Z",
    "actor_id": "11111111-1111-4111-8111-111111111111",
    "data": {
        "role_id": "22222222-2222-4222-8222-222222222222"
    },
    "metadata": {}
}
```

### business_activity

```json
{
    "event_id": "00000000-0000-4000-8000-00000000000f",
    "event": "nutritional_profile_created",
    "category": "business_activity",
    "service": "svc-business",
    "timestamp": "2026-12-01T06:15:30.125Z",
    "actor_id": "11111111-1111-4111-8111-111111111111",
    "data": {
        "user_id": "11111111-1111-4111-8111-111111111111",
        "profile_id": "22222222-2222-4222-8222-222222222222"
    },
    "metadata": {}
}
```

### ai_request_activity

```json
{
    "event_id": "00000000-0000-4000-8000-000000000017",
    "event": "food_recognition_requested",
    "category": "ai_request_activity",
    "service": "svc-business",
    "timestamp": "2026-12-01T06:15:30.125Z",
    "actor_id": "11111111-1111-4111-8111-111111111111",
    "data": {
        "user_id": "11111111-1111-4111-8111-111111111111",
        "request_id": "22222222-2222-4222-8222-222222222222"
    },
    "metadata": {}
}
```

### ai_processing

```json
{
    "event_id": "00000000-0000-4000-8000-00000000001b",
    "event": "food_recognition_started",
    "category": "ai_processing",
    "service": "svc-ai",
    "timestamp": "2026-12-01T06:15:30.125Z",
    "actor_id": null,
    "data": {
        "user_id": "11111111-1111-4111-8111-111111111111",
        "request_id": "22222222-2222-4222-8222-222222222222",
        "processing_mode": "async"
    },
    "metadata": {}
}
```

### conversation_management

```json
{
    "event_id": "00000000-0000-4000-8000-000000000021",
    "event": "conversation_memory_cleared",
    "category": "conversation_management",
    "service": "svc-ai",
    "timestamp": "2026-12-01T06:15:30.125Z",
    "actor_id": null,
    "data": {
        "user_id": "11111111-1111-4111-8111-111111111111",
        "conversation_id": "conversation-example-1"
    },
    "metadata": {}
}
```

### worker_operations

```json
{
    "event_id": "00000000-0000-4000-8000-000000000023",
    "event": "ai_processing_retried",
    "category": "worker_operations",
    "service": "svc-ai",
    "timestamp": "2026-12-01T06:15:30.125Z",
    "actor_id": null,
    "data": {
        "request_id": "22222222-2222-4222-8222-222222222222",
        "message_id": "1796106240000-0",
        "attempt_number": 2
    },
    "metadata": {}
}
```

## 8. Dependencies and open decisions

HU-046 integration must establish trusted synchronous AI request/user IDs and reconcile legacy AI result persistence. Vision handlers may publish completed despite `success=false`; check actual outcome. Memory clear currently suppresses errors without confirmation. Worker retry accounting and dead-letter safe error mapping require implementation verification. Exact modified-field allowlists, conversation reference ownership, source authentication, index creation, retention and recovery remain pending. No change to existing security audit or identity primary keys is authorized by this design.

## 9. Schema validation

The companion [activity_history_document.schema.json](../svc-unstructured-data/documents/schemas/activity_history_document.schema.json) uses JSON Schema Draft 2020-12. It contains one mutually exclusive branch per event. To validate using Python `jsonschema`, use `Draft202012Validator(schema, format_checker=FormatChecker())` and `validate(document)`. This is a design artifact, not a new runtime dependency.

Artifact generation checks: schema meta-validation passed; 36 synthetic positive documents (one per event) and 115 negative mutations passed expected validation outcomes. These checks were run against the generated schema, not the deployed Kora services or MongoDB. No test files or runtime changes are included.
