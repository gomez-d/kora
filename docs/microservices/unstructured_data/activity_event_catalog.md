# Activity Event Catalog

| Attribute | Value |
| --- | --- |
| Project | Kora |
| User story | HU-047 — Activity History in MongoDB |
| Subtask | HU-047-T01 — Identify activity events to be recorded |
| Status | Proposed catalog — analysis completed, implementation pending |

## 1. Purpose

Identify relevant system activities that should be preserved as flexible MongoDB documents for operational tracking and administration. The catalog covers user activity, RBAC administration, business operations, AI requests, AI processing, conversation management, and worker operations.

## 2. Scope and acceptance criteria

- Record defined activity events from their responsible services.
- Preserve the occurrence timestamp and the minimum necessary context.
- Persist activity documents in MongoDB through `svc-unstructured-data`.
- Prevent the storage of secrets and unnecessary sensitive information.

This subtask defines the event catalog only. It does not implement event producers, endpoints, collections, indexes, or persistence tests.

## 3. Component review

| Component | Reviewed source files | Proposed responsibility |
| --- | --- | --- |
| `svc-identity` | `users/urls.py`, `users/views.py`, `rbac/urls.py`, `rbac/views.py`, `clients/unstructured_data_client.py` | Produce user and RBAC activity events. |
| `svc-business` | `nutrition/urls.py`, `nutrition/views.py`, `nutrition/recognition.py`, `messaging/contracts.py`, `messaging/publisher.py`, `clients/unstructured_data_client.py` | Produce business and asynchronous AI request activity events. |
| `svc-ai` / AI Worker | `app/api/routes/ai.py`, `app/api/routes/vision.py`, `app/services/ai_service.py`, `app/services/llm_service.py`, `app/messaging/contracts.py`, `app/messaging/handlers.py`, `app/messaging/consumer.py`, `worker.py` | Produce AI processing, conversation, and worker activity events. |
| `svc-unstructured-data` | `config/urls.py`, `documents/database.py`, `documents/serializers.py`, `documents/urls.py`, `documents/views.py`, `unstructured_data/document_types.py`, `unstructured_data/mongo.py`, `unstructured_data/urls.py`, `unstructured_data/views.py` | Validate and persist activity events; do not recursively generate activity records. |
| `api-gateway` | `gateway/views.py`, `gateway/authentication.py`, `gateway/permissions.py`, `gateway/middleware.py`, `gateway/throttling.py`, `gateway/exceptions.py`, `gateway/clients/base.py`, `gateway/clients/unstructured_data_client.py` | Authenticate and route requests; avoid duplicating downstream activity events. |

The review is based on the supplied source snapshot. Runtime behavior and global permission settings have not been independently tested.

## 4. Priority definitions

| Priority | Description |
| --- | --- |
| P1 — High | Essential user, administrative, business, or AI outcome activity. |
| P2 — Medium | Relevant operational lifecycle or monitoring activity. |
| P3 — Low | Complementary operational information. |

Priority indicates proposed implementation importance, not log severity. Event names, priorities, and context definitions are design proposals.

## 5. Activity event catalog

The allowed context column describes fields within `data`. Common event attributes are defined in Section 7. Identifiers must be obtained from validated identities, persisted resources, or trusted processing requests. Conditional identifiers must not be fabricated.

### 5.1. Identity service — `user_activity`

| Event | Priority | Source | Trigger condition | Allowed context |
| --- | --- | --- | --- | --- |
| `user_registered` | P1 | `UserRegistrationView.post()` | User registration is successfully committed. | `user_id` |
| `user_updated` | P1 | `UserUpdateView.update_user()` | User information changes are successfully committed. | `user_id`, `modified_fields` |
| `user_deactivated` | P1 | `UserDetailView.delete()` | Account transitions from active to inactive and the change is committed. | `user_id` |
| `login_succeeded` | P2 | `UserLoginView.post()` | Authentication and token issuance succeed. | `user_id` |

Registration is public; `actor_id` may be null while `data.user_id` identifies the newly registered user. Successful login may use the verified user identity as the actor. Logout already produces `token_revoked` in the security audit flow and is not duplicated here.

### 5.2. Identity service — `rbac_administration`

| Event | Priority | Source | Trigger condition | Allowed context |
| --- | --- | --- | --- | --- |
| `role_created` | P1 | `RoleView.post()` | Role creation is committed. | `role_id` |
| `role_updated` | P1 | `RoleDetailView.update_role()` | Role changes are committed. | `role_id`, `modified_fields` |
| `role_deleted` | P1 | `RoleDetailView.delete()` | Role deletion is committed. | `role_id` |
| `permission_created` | P1 | `PermissionView.post()` | Permission creation is committed. | `permission_id` |
| `permission_updated` | P1 | `PermissionDetailView.update_permission()` | Permission changes are committed. | `permission_id`, `modified_fields` |
| `permission_deleted` | P1 | `PermissionDetailView.delete()` | Permission deletion is committed. | `permission_id` |
| `user_role_assigned` | P1 | `UserRoleView.post()` | User-role assignment is committed. | `user_id`, `role_id` |
| `user_role_removed` | P1 | `UserRoleDetailView.delete()` | User-role removal is committed. | `user_id`, `role_id` |
| `role_permission_assigned` | P1 | `RolePermissionView.post()` | Role-permission assignment is committed. | `role_id`, `permission_id` |
| `role_permission_removed` | P1 | `RolePermissionDetailView.delete()` | Role-permission removal is committed. | `role_id`, `permission_id` |

The authenticated administrator is the actor. Capture resource identifiers before deletion and emit only after successful persistence. Do not store full role, permission, or user objects.

### 5.3. Business service — `business_activity`

| Event | Priority | Source | Trigger condition | Allowed context |
| --- | --- | --- | --- | --- |
| `nutritional_profile_created` | P1 | `NutritionalProfileView.post()` | Profile creation is committed. | `user_id`, `profile_id` |
| `nutritional_profile_updated` | P1 | `NutritionalProfileDetailView.patch()` | Profile changes are committed. | `user_id`, `profile_id`, `modified_fields` |
| `food_category_created` | P1 | `FoodCategoryView.post()` | Category creation is committed. | `category_id` |
| `food_created` | P1 | `FoodView.post()` | Food creation is committed. | `food_id` |
| `food_updated` | P1 | `FoodDetailView.put()` / `patch()` | Food changes are committed. | `food_id`, `modified_fields` |
| `food_deleted` | P1 | `FoodDetailView.delete()` | Food deletion is committed. | `food_id` |
| `consumption_created` | P1 | `ConsumptionRecordView.post()` | Consumption creation is committed. | `user_id`, `consumption_id` |
| `consumption_updated` | P1 | `ConsumptionRecordDetailView.patch()` | Consumption changes are committed. | `user_id`, `consumption_id`, `modified_fields` |

Profile deletion, consumption deletion, and category update/deletion are not included because corresponding operations were not identified in the reviewed routes and views. Failed validation and blocked deletions must not produce successful activity events.

### 5.4. Business service — `ai_request_activity`

| Event | Priority | Source | Trigger condition | Allowed context |
| --- | --- | --- | --- | --- |
| `food_recognition_requested` | P1 | `FoodRecognitionView.post()` | Recognition request is successfully published to Redis Streams. | `user_id`, `request_id` |
| `food_recognition_confirmed` | P1 | `FoodRecognitionConfirmView.post()` | Confirmation is successfully stored in Redis. | `user_id`, `request_id` |
| `food_recognition_rejected` | P1 | `FoodRecognitionConfirmView.post()` | Rejection is successfully stored in Redis. | `user_id`, `request_id` |
| `llm_recommendation_requested` | P1 | `LLMRecommendationAsyncView.post()` | LLM request is successfully published to Redis Streams. | `user_id`, `request_id` |

Confirmation may contain modified detections, but the current endpoint has no independent `modify` action. No separate modification event is proposed. Repeated delivery of the same action should not create duplicate activity records; distinct intentional actions must remain distinguishable.

### 5.5. AI service and worker — `ai_processing`

| Event | Priority | Source | Trigger condition | Allowed context |
| --- | --- | --- | --- | --- |
| `food_recognition_started` | P2 | `AIService.process_vision()` / `handle_food_recognition()` | Recognition processing begins. | `user_id`, `request_id`, `processing_mode` |
| `food_recognition_completed` | P1 | Same as above | Recognition actually succeeds. | `user_id`, `request_id`, `processing_mode` |
| `food_recognition_failed` | P1 | Same as above | Recognition fails. | `user_id`, `request_id`, `processing_mode`, `error_code` |
| `llm_recommendation_started` | P2 | `AIService.process_llm()` / `handle_llm_recommendation()` | LLM processing begins. | `user_id`, `request_id`, `processing_mode` |
| `llm_recommendation_completed` | P1 | Same as above | LLM processing succeeds, including successful guardrail responses. | `user_id`, `request_id`, `processing_mode` |
| `llm_recommendation_failed` | P1 | Same as above | LLM processing fails. | `user_id`, `request_id`, `processing_mode`, `error_code` |

`processing_mode` must be `sync` or `async`. The synchronous routes do not explicitly pass trusted user or request identifiers in the reviewed snapshot; their integration must be resolved before emitting attributed events. Asynchronous events use the validated request context. The worker may have a null `actor_id`, while `data.user_id` identifies the associated user when verified.

### 5.6. AI service — `conversation_management`

| Event | Priority | Source | Trigger condition | Allowed context |
| --- | --- | --- | --- | --- |
| `conversation_memory_cleared` | P3 | `LLMService.process()` / `ConversationMemory.clear()` | Successful memory removal is confirmed. | `user_id`, `conversation_id` |
| `llm_guardrail_triggered` | P2 | `LLMService.process()` | A defined guardrail is activated. | `request_id`, `guardrail_type`, `model_called` |

Supported guardrail identifiers observed: `medical_diagnosis_redirect` and `out_of_scope`. Both return successful safe responses with `model_called=false`. The current memory-clear method catches errors without reporting success, so reliable event emission requires a confirmed outcome. Conversation identifiers must be validated and must not contain arbitrary user-supplied text.

### 5.7. AI Worker — `worker_operations`

| Event | Priority | Source | Trigger condition | Allowed context |
| --- | --- | --- | --- | --- |
| `ai_processing_retried` | P3 | `EventConsumer.recover_pending_messages()` / `process_message()` | A subsequent processing attempt actually begins. | `request_id`, `message_id`, `attempt_number` |
| `ai_message_dead_lettered` | P2 | `EventConsumer.move_to_dead_letter()` | Dead-letter transfer transaction succeeds. | `message_id`, `attempt_count`, `error_code` |

Recovering a pending message does not necessarily establish a counted retry. Invalid messages must not supply trusted actor or request identities. Never copy the original message or raw error into the history.

## 6. Catalog summary

| Component | P1 | P2 | P3 | Total |
| --- | ---: | ---: | ---: | ---: |
| `svc-identity` | 13 | 1 | 0 | 14 |
| `svc-business` | 12 | 0 | 0 | 12 |
| `svc-ai` / AI Worker | 4 | 4 | 2 | 10 |
| `svc-unstructured-data` | 0 | 0 | 0 | 0 |
| `api-gateway` | 0 | 0 | 0 | 0 |
| **Total** | **29** | **5** | **2** | **36** |

## 7. Proposed common event context

| Attribute | Description | Requirement |
| --- | --- | --- |
| `event_id` | Unique activity event identifier, stable across redelivery. | Required |
| `event` | Catalog event name. | Required |
| `service` | Verified producing service. | Required |
| `category` | Catalog category associated with the event. | Required |
| `timestamp` | Actual occurrence timestamp normalized to UTC. | Required |
| `actor_id` | Verified human actor identifier; null for automated or unauthenticated activities. | Conditional value |
| `data` | Event-specific allowlisted context. | Required |
| `metadata` | Additional explicitly approved metadata; empty by default. | Optional |

This is a conceptual envelope, not a finalized storage schema. Identifier formats, required fields per event, receipt timestamps, indexes, and deduplication mechanisms must be finalized in subsequent subtasks. Existing UUID-based identity conventions should be preserved without changing identity primary keys.

### 7.1. Example — RBAC assignment

```json
{
  "event_id": "550e8400-e29b-41d4-a716-446655440000",
  "event": "user_role_assigned",
  "service": "svc-identity",
  "category": "rbac_administration",
  "timestamp": "2026-12-01T05:00:00Z",
  "actor_id": "11111111-1111-4111-8111-111111111111",
  "data": {
    "user_id": "22222222-2222-4222-8222-222222222222",
    "role_id": "33333333-3333-4333-8333-333333333333"
  },
  "metadata": {}
}
```

### 7.2. Example — Consumption update

```json
{
  "event_id": "550e8400-e29b-41d4-a716-446655440001",
  "event": "consumption_updated",
  "service": "svc-business",
  "category": "business_activity",
  "timestamp": "2026-12-01T05:05:00Z",
  "actor_id": "22222222-2222-4222-8222-222222222222",
  "data": {
    "user_id": "22222222-2222-4222-8222-222222222222",
    "consumption_id": "44444444-4444-4444-8444-444444444444",
    "modified_fields": ["consumed_at"]
  },
  "metadata": {}
}
```

### 7.3. Example — Asynchronous AI failure

```json
{
  "event_id": "550e8400-e29b-41d4-a716-446655440002",
  "event": "food_recognition_failed",
  "service": "svc-ai",
  "category": "ai_processing",
  "timestamp": "2026-12-01T05:10:00Z",
  "actor_id": null,
  "data": {
    "user_id": "22222222-2222-4222-8222-222222222222",
    "request_id": "55555555-5555-4555-8555-555555555555",
    "processing_mode": "async",
    "error_code": "model_error"
  },
  "metadata": {}
}
```

All examples use synthetic identifiers and illustrative timestamps.

## 8. Existing events and responsibility boundaries

### 8.1. Security audit (HU-037 and existing recovery audit)

The reviewed identity and Gateway code explicitly sends the following eight distinct event types through the existing identity-event endpoint. This list is not an exhaustive audit of all project code.

| Existing event | Level | Meaning |
| --- | --- | --- |
| `login_failed` | WARNING | Authentication failed. |
| `invalid_token_attempt` | WARNING | Invalid, expired, or mismatched refresh token during logout. |
| `token_revoked` | INFO | Logout token revoked. |
| `password_reset_requested` | INFO | Password recovery requested. |
| `password_reset_rate_limited` | WARNING | Recovery request or confirmation throttled at Identity or Gateway. |
| `password_reset_invalid_token` | WARNING | Invalid recovery token. |
| `password_reset_completed` | INFO | Password recovery committed. |
| `access_denied` | WARNING | Unauthorized user-role query. |

Preserve existing audit functionality without automatically duplicating these records in HU-047. Gateway authentication rejections and other throttling events remain possible security-audit enhancements outside this catalog.

### 8.2. AI result persistence (HU-046)

AI result storage retains generated recommendations, ML results, and processing state. Activity history retains event occurrence, time, actor/resource references, and minimal operational context. It must not copy complete result documents.

Existing Redis contracts are `ai.processing.requested` (`ai:requests`), `ai.processing.completed` and `ai.processing.failed` (`ai:results`). These are messaging events, not evidence of durable activity persistence. The proposed activity lifecycle is requested (Business), started (AI), then completed or failed (AI). Do not alter messaging contracts merely to introduce activity history.

### 8.3. Technical operations excluded by default

- Health checks, routine token refresh, and ordinary read/list operations.
- AI status polling, Redis acknowledgments, heartbeats, and routine reconnections.
- Worker startup, consumer group creation, routine conversation-memory reads/writes.
- Routine validation errors and inter-service communication errors.
- Generic document persistence, retrieval, modification, deletion, and audit-event reception in `svc-unstructured-data`.
- Successful proxy forwarding in `api-gateway`.

Security-sensitive read access, document administration, or service failures may warrant separate audit or technical monitoring policies. Their exclusion from ordinary activity history does not prohibit appropriate security auditing.

## 9. Security and data minimization

### 9.1. Restricted information

| Category | Information that must not be persisted in activity history |
| --- | --- |
| Credentials | Passwords, password hashes, API keys, service credentials. |
| Authentication | Access/refresh tokens, authorization headers, recovery tokens and links. |
| Infrastructure | Connection strings, environment secrets, internal file paths. |
| Personal information | Names, email addresses, addresses, birth dates, unnecessary IP addresses. |
| Nutrition and health | Weight, height, dietary restrictions, medical information, detailed consumption records. |
| AI content | Prompts, system prompts, responses, conversation content, images, detections, complete results. |
| Technical content | Raw exceptions, stack traces, original Redis messages, complete request/response payloads. |

Identifiers are still potentially personal data and must be protected by appropriate access restrictions. Store them only where needed for traceability.

### 9.2. Validation requirements

- Construct event context explicitly at its source; never forward an entire request or result dictionary.
- Enforce event-specific allowlists, including nested structures and optional metadata.
- Validate identifier formats, controlled enumerations, types, and bounded lengths and sizes.
- Restrict `modified_fields` to approved field names and report actual changes, never previous/new values.
- Use controlled error codes, not provider messages or exception text.
- Authenticate internal producers and verify their permitted event types; a shared token alone does not establish distinct service identities.
- Apply recursive sensitive-data checks as defense in depth rather than relying only on forbidden key names.
- Prevent invalid or sensitive input from being echoed in activity-delivery logs.

## 10. Integrity rules

| Rule | Description |
| --- | --- |
| ACT-001 | Accept only registered event types. |
| ACT-002 | Accept events only from authorized sources. |
| ACT-003 | Normalize occurrence timestamps to UTC. |
| ACT-004 | Derive actor identity from trusted context. |
| ACT-005 | Enforce event-specific permitted context. |
| ACT-006 | Do not persist sensitive or secret information. |
| ACT-007 | Prevent arbitrary modification or deletion of activity records. |
| ACT-008 | Control duplicate event delivery while preserving distinct legitimate activities. |
| ACT-009 | Do not duplicate business or AI result content. |
| ACT-010 | Do not recursively generate activity events from activity persistence. |
| ACT-011 | Make delivery failures observable without exposing secrets. |
| ACT-012 | Record actual operation outcomes, not merely transport success. |

Emit mutation events after successful transaction commit. Capture required identifiers before deletion. Preserve stable event identity across retries. Define a delivery/recovery strategy in later subtasks so logging failures do not invalidate successful business operations or silently undermine required history coverage.

## 11. Persistence and integration considerations

The reviewed `documents/database.py` defines `ai_recommendations`, `ml_results`, and `logs`. The identity-event endpoint (`POST /api/documents/identity-events/`) authenticates using an internal token and stores events in `logs` with a UTC timestamp generated by the receiving service. The `activity_log` and `history` constants in `unstructured_data/document_types.py` are not supported document types in the reviewed flexible-document API.

A dedicated `activity_history` collection within the existing `documents` application is recommended for separation of responsibilities and controlled access. This is a proposed design decision, not an implemented collection or a final schema. No producer should access MongoDB directly. Gateway and storage components should not duplicate activities owned by Identity, Business, or AI.

## 12. Known gaps and dependencies

| Finding from static review | Required consideration |
| --- | --- |
| Reviewed branch snapshot does not include the completed HU-046 persistence changes. | Reconcile the integrated implementation before developing AI activity producers. |
| `_try_store_ai_result()` submits `document_type="ai_result"` without an internal authorization header, while the reviewed serializer does not accept that type. | Resolve compatibility through the AI result integration, not by duplicating result persistence in activity history. |
| Synchronous AI routes do not explicitly receive verified actor/request identifiers. | Define trusted attribution and request correlation before enabling attributed synchronous activity. |
| Food recognition handler may publish `completed` with `success=False`. | Determine effective outcome before recording completion or failure. |
| `ConversationMemory.clear()` suppresses errors without reporting success. | Confirm successful removal before emitting a memory-cleared event. |
| Redis pending-message recovery and counted processing retries are not equivalent. | Define retry semantics and stable deduplication across redelivery. |
| Dead-letter messages contain original payloads and raw errors. | Extract only validated safe context for activity history. |
| Business flexible-document client does not include internal authorization headers. | Use authenticated activity delivery rather than assuming the existing client is sufficient. |
| Gateway audit client uses the identity-event endpoint, which hardcodes `service="svc-identity"`. | Avoid incorrect producer attribution in the new activity mechanism. |
| Identity audit sensitive-field validation checks only top-level keys. | Use stricter event-specific validation for activity history. |
| Identity-event serializer allows omission of `user_id`, but its view accesses the field directly. | Treat as an existing audit inconsistency, outside this analysis subtask. |
| Generic document endpoints expose update/delete methods and lack explicit internal-token checks in the reviewed view methods. | Verify global permissions and prevent bypass of activity integrity controls. |
| Generic log timestamps can be supplied by clients. | Establish reliable occurrence/receipt timestamp semantics. |
| `unstructured_data/mongo.py` assigns `client.get_default_database` without invoking it. | Existing connection utility issue; do not introduce a parallel persistence implementation. |

These findings are not runtime-tested defects or fixes. No unrelated source changes are proposed for HU-047-T01.

## 13. Completion statement

The catalog identifies 36 proposed activity event types across three producing microservices, with the AI Worker included under `svc-ai`. Eight distinct existing security event types were identified separately. The catalog defines priorities, source operations, trigger conditions, allowed context, exclusions, integrity requirements, and integration dependencies.

HU-047-T01 is an analysis and documentation deliverable. Functional implementation, database persistence, security validation, and automated tests remain pending for subsequent subtasks. The catalog and proposed design decisions are subject to project review.
