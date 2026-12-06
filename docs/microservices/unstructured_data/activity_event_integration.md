# Activity Event Integration

**User story:** HU-047  
**Task:** HU-047-T05  
**Scope:** Activity event production and integration across Kora microservices.

## 1. Overview

The activity integration provides a centralized history of selected operations performed by Identity, Business, and AI. Each producer constructs a controlled activity document and sends it directly to Unstructured Data, which validates and persists it in MongoDB.

Activity recording is designed as a best-effort secondary operation. It does not replace domain persistence, authentication, authorization, application logging, or Redis messaging.

### Related documentation

- [Activity event catalog](activity_event_catalog.md)
- [Activity event reception](activity_event_reception.md)
- [Activity history document schema](activity_history_document_schema.md)
- [Configuration and secrets](../../security/CONFIGURATION_AND_SECRETS.md)
- [Redis integration](../../architecture/REDIS_INTEGRATION.md)

## 2. Integration architecture

```mermaid
flowchart LR
    I[Identity] --> U[Unstructured Data]
    B[Business] --> U
    A[AI HTTP service] --> U
    B --> R[Redis Streams]
    R --> W[AI Worker]
    W --> U
    U --> M[(MongoDB)]
```

All activity producers use the internal HTTP endpoint:

```http
POST /api/documents/activity-events/
Authorization: Bearer <service-activity-token>
Content-Type: application/json
```

The API Gateway is not part of the activity delivery path. The AI HTTP service and worker share the `svc-ai` source identity and activity credential.

## 3. Activity event catalog

The integration implements 36 event types across seven categories.

| Producer | Category | Events |
| --- | --- | ---: |
| Identity | `user_activity` | 4 |
| Identity | `rbac_administration` | 10 |
| Business | `business_activity` | 8 |
| Business | `ai_request_activity` | 4 |
| AI | `ai_processing` | 6 |
| AI | `conversation_management` | 2 |
| AI Worker | `worker_operations` | 2 |
| **Total** | | **36** |

The authoritative event definitions are described in the [activity event catalog](activity_event_catalog.md) and enforced by the receiver's JSON Schema and semantic validator.

## 4. Producer components

Identity and Business contain the following components at their service roots:

```text
activity/
    __init__.py
    event_catalog.py
    event_builder.py
    event_service.py
clients/
    activity_event_client.py
```

AI uses the equivalent components under `app/activity/` and `app/clients/`.

| Component | Responsibility |
| --- | --- |
| `event_catalog.py` | Defines the authorized events, categories, and source service. |
| `event_builder.py` | Validates and normalizes event data, actor identifiers, and metadata. Generates an event UUID and UTC timestamp. |
| `event_service.py` | Coordinates document construction and delivery while isolating activity failures from primary operations. |
| `activity_event_client.py` | Sends authenticated HTTP requests and validates the receiver's response. |

The shared construction interface is:

```python
build_activity_event(event, actor_id, data, metadata=None)
```

Identity and Business additionally support deferred delivery through `record_activity_event(..., after_commit=True)`.

## 5. Identity integration

The following operations produce activity documents:

| Area | Events |
| --- | --- |
| Users | `user_registered`, `user_updated`, `user_deactivated`, `login_succeeded` |
| Roles | `role_created`, `role_updated`, `role_deleted` |
| Permissions | `permission_created`, `permission_updated`, `permission_deleted` |
| User-role assignments | `user_role_assigned`, `user_role_removed` |
| Role-permission assignments | `role_permission_assigned`, `role_permission_removed` |

Database mutations register activity after a successful transaction commit. Login activity is recorded after successful authentication and token generation. Update events contain authorized field names rather than old or new field values and are emitted when tracked values change. Repeated deactivation of an inactive user does not generate a new deactivation event.

Registration uses a null actor. Self-service updates and successful login identify the related user as the actor. Administrative operations distinguish the acting administrator from the affected resource or user.

## 6. Business integration

| Area | Events |
| --- | --- |
| Nutritional profiles | `nutritional_profile_created`, `nutritional_profile_updated` |
| Food categories | `food_category_created` |
| Foods | `food_created`, `food_updated`, `food_deleted` |
| Consumption | `consumption_created`, `consumption_updated` |
| AI requests | `food_recognition_requested`, `food_recognition_confirmed`, `food_recognition_rejected`, `llm_recommendation_requested` |

Relational database changes use transaction-aware activity delivery. Food updates compare tracked fields, including normalized nutrient information. User-specific nutritional and AI request operations enforce actor consistency.

AI request activity is recorded after successful Redis publication. Recognition confirmation and rejection activity is recorded after the Redis status update is confirmed. The existing confirmation flow uses optimistic concurrency through Redis WATCH/MULTI/EXEC.

The nutritional profile update event permits only `sex`, `weight`, `height`, and `activity_level`. The `date_of_birth` field remains authorized for Identity user updates, not nutritional profile updates.

## 7. AI integration

### 7.1 Processing lifecycle

Both synchronous and asynchronous processing support:

- `food_recognition_started`, `food_recognition_completed`, `food_recognition_failed`
- `llm_recommendation_started`, `llm_recommendation_completed`, `llm_recommendation_failed`

A request identifier correlates processing events. The synchronous facade generates an identifier independently of result storage and reuses it for the persistence lifecycle where applicable. Asynchronous handlers use the incoming request identifier and include the source event identifier when valid.

Synchronous events identify the authenticated user when available. Asynchronous events use a null actor and may include the related user identifier. Terminal events include elapsed duration in milliseconds and failed events contain controlled error codes.

The worker disables synchronous activity tracking when invoking the vision facade to avoid duplicate lifecycle records. Asynchronous terminal activity is attempted after successful publication of the corresponding result to Redis. Redis status updates remain best effort.

### 7.2 Conversation management

`conversation_memory_cleared` is recorded only when Redis confirms removal of a conversation memory key. Memory keys are scoped by user and conversation:

```text
ai:conversation:v2:<user_id>:<conversation_id>
```

Existing memory keys are not migrated. New keys use the existing six-hour expiration policy. When memory clearing is requested, the current inference excludes prior supplied and stored history.

`llm_guardrail_triggered` records medical-diagnosis redirection or out-of-scope detection, using a request identifier, controlled guardrail type, and `model_called: false`. Prompt text, model responses, and conversation history are excluded from the activity document.

### 7.3 Worker operations

The worker distinguishes the existing failure counter from the new execution counter:

```text
ai:requests:retries:<message_id>
ai:requests:executions:<stream>:<group>:<message_id>
```

`ai_processing_retried` is attempted immediately before the second or subsequent handler invocation. Recovery of pending messages and heartbeat renewal alone do not generate retry activity. Redis failures and unavailable handlers retain their existing failure-counter behavior.

`ai_message_dead_lettered` is attempted after Redis confirms insertion into the dead-letter stream and acknowledgement of the original message. Authorized error codes are `invalid_message`, `max_attempts_exceeded`, and `processing_error`. The activity attempt count represents the existing failure counter, not the total number of handler invocations.

Both counters are removed as part of successful processing acknowledgement or dead-letter transfer. The original retry limit and dead-letter message structure remain unchanged.

## 8. Security and configuration

Each producer uses its own activity token. Unstructured Data authenticates the credential and authorizes the declared source service. Tokens must not be committed, printed, or included in activity documents.

| Producer | Token variable | Docker secret file |
| --- | --- | --- |
| Identity | `ACTIVITY_IDENTITY_TOKEN` | `/run/secrets/activity_identity_token` |
| Business | `ACTIVITY_BUSINESS_TOKEN` | `/run/secrets/activity_business_token` |
| AI and worker | `ACTIVITY_AI_TOKEN` | `/run/secrets/activity_ai_token` |

Corresponding `_FILE` variables support file-based secret configuration. The receiver uses the configured service tokens through `ACTIVITY_SERVICE_TOKENS` in its settings.

The producer destination is configured through `UNSTRUCTURED_DATA_SERVICE_URL`:

| Environment | Base URL |
| --- | --- |
| Local development | `http://localhost:8003` |
| Docker Compose | `http://svc-unstructured-data:8000` |

The Windows development environment stores activity token files under `C:/kora-secrets/`, with names `activity_identity_token.txt`, `activity_business_token.txt`, and `activity_ai_token.txt`. Actual credential values remain outside the repository. Example environment files contain configuration placeholders only.

## 9. Delivery and failure handling

Activity HTTP clients use a configured two-second request timeout and disable automatic redirects. Identity and Business use `requests`; AI uses `httpx`. Delivery failures are converted into controlled results and logged without exposing credentials or raw activity contents.

Database-backed activity is scheduled using Django transaction commit callbacks. Operations without a relational transaction record activity at the relevant successful operation boundary. Activity delivery does not introduce a new queue, outbox, or automatic retry mechanism.

| HTTP status | Meaning |
| --- | --- |
| 201 | Activity event created. |
| 200 | Identical event already exists. |
| 400 | Invalid event document. |
| 401 | Invalid service credentials. |
| 403 | Unauthorized event source. |
| 409 | Conflicting event identifier. |
| 413 | Activity request or document too large. |
| 415 | Unsupported media type. |
| 405 | Unsupported method. |
| 500 | Internal error. |
| 503 | Activity storage unavailable. |

Clients also handle timeouts, connectivity errors, missing configuration, and invalid success responses.

## 10. Validation and persistence

Unstructured Data applies structural validation using JSON Schema Draft 2020-12, semantic validation, source authorization, and document size restrictions. The contract uses closed data and metadata fields. Semantic rules enforce authorized modified field names and actor consistency for applicable events.

The BSON conversion layer stores UUID identifiers using the standard UUID representation, timestamps as BSON dates, and MongoDB document identifiers as ObjectIds. Redis message identifiers and conversation identifiers remain strings. The receiver enforces idempotency by event UUID and rejects conflicting documents with the same UUID.

The activity history collection has the following indexes:

| Index | Keys | Unique |
| --- | --- | --- |
| `_id_` | `_id: 1` | Default primary index |
| `uq_activity_event_id` | `event_id: 1` | Yes |
| `idx_activity_timestamp` | `timestamp: -1` | No |
| `idx_activity_service_timestamp` | `service: 1, timestamp: -1` | No |
| `idx_activity_actor_timestamp` | `actor_id: 1, timestamp: -1` | No |

## 11. Testing and verification

### 11.1 Automated checks

The following results were reported as passing during HU-047-T05 development:

| Test group | Count |
| --- | ---: |
| Identity activity tests | 119 |
| Business activity tests | 125 |
| AI activity builder, client, and service tests | 85 |
| AI processing activity tests | 15 |
| Conversation activity tests | 14 |
| Worker activity tests | 16 |
| Additional receiver semantic validation tests | 6 |
| **Automated test methods** | **380** |
| Cross-service valid document compatibility checks | 44 |
| **Total tests and document checks** | **424** |

The compatibility script is located at `tests/test_activity_event_compatibility.py`. It checks documents produced by the three real builders against the receiver validators, covering all 36 event types and additional AI variants. The automated functional tests isolate external dependencies using mocks. These counts do not include the 89 previously established receiver tests or the separate real HTTP smoke checks. They are based on developer execution confirmations, not a single independently captured test-suite report.

### 11.2 Real HTTP integration

On December 6, 2026, the five affected Compose services were rebuilt and recreated. Identity and Business reported no outstanding migrations, and the worker recognized its existing consumer group.

Four synthetic activity documents were sent through the real producer activity services and subsequently retrieved from MongoDB:

| Container | Event | Verification |
| --- | --- | --- |
| `svc-identity` | `user_registered` | Stored with null actor and UUID user identifier. |
| `svc-business` | `nutritional_profile_updated` | Stored with matching actor and user, and authorized modified fields. |
| `svc-ai` | `llm_recommendation_completed` | Stored with synchronous mode and duration of 250 ms. |
| `svc-ai-worker` | `ai_processing_retried` | Stored with null actor, attempt number 2, and source event UUID. |

The collection contained nine documents after verification, including five earlier synthetic records. All five expected indexes were present, including the unique event UUID index.

These checks demonstrate producer construction, HTTP delivery, service authentication, receiver validation, and actual MongoDB persistence. They do not demonstrate full end-to-end execution of user registration, nutritional profile updates, model inference, or real Redis retry operations. No real users or profiles were created by these smoke checks, and no model credits were consumed.

## 12. Known limitations and follow-up

- Delivery is best effort. Activity events can be lost during service outages, process crashes, or failed delivery. No durable outbox or automatic activity retry is implemented.
- Receiver idempotency applies to identical documents with the same event identifier; it does not guarantee exactly-once recording of logical operations.
- HTTP delivery can add latency to primary operations or commit callbacks. The configured request timeout is not a strict total execution deadline.
- Execution counters are observational and may be inaccurate after abrupt worker interruption or Redis errors. Pending messages removed outside the normal acknowledgement and dead-letter paths may leave execution keys behind.
- Redis transactions do not automatically roll back individual execution errors. Worker concurrency and real retry/dead-letter paths were not verified by the synthetic HTTP smoke checks.
- A failed memory deletion does not guarantee that old Redis history has been erased. Although the current inference excludes prior history when clearing is requested, later memory operations may still encounter previous stored turns. Legacy conversation keys are not migrated.
- The semantic restriction on nutritional profile fields applies to newly received documents, including replays of older events. Historical documents are not rewritten.
- The existing asynchronous result persistence mechanism in `handlers.py` requires a separate compatibility review with HU-046. Activity delivery is independent of that mechanism.
- General Identity regression testing reported 42 failures (15 user tests and 27 RBAC tests). Their origin was not independently verified against an unchanged `develop` baseline. They remain unresolved and must not be represented as confirmed upstream failures.

## 13. Implementation summary

HU-047-T05 integrates the 36 authorized activity event types into Identity, Business, AI, and AI Worker, using the existing centralized reception and MongoDB persistence infrastructure. Targeted automated checks and synthetic real HTTP integration checks were completed as described above. Remaining limitations are explicitly documented to distinguish verified behavior from delivery guarantees and untested operational scenarios.

## Sensitive Data Protection

Activity events are validated before being persisted in MongoDB to prevent the storage of sensitive information and unnecessary personal data.

The validation mechanism includes:

- Strict document schemas and event-specific allowed fields.
- Recursive inspection of document keys and values.
- Detection of common credential and secret patterns.
- Rejection of passwords, JWT tokens, API keys, private keys, and database credentials when detected.
- Personal data minimization.
- Error responses that do not expose sensitive content.

The `activity_sensitive_data_validator.py` module is integrated into the activity event serializer.

Invalid events are rejected with HTTP 400 and the `invalid_activity_event` error code before persistence.

Personal identifiers required for activity tracking are permitted. Modified field names may be recorded without storing their previous or new values.

### Validation Limitations

Pattern-based detection does not guarantee identification of every possible secret. It complements strict schema validation and event-specific field restrictions.

### Testing

The sensitive data validation tests cover prohibited fields, credential patterns, nested information, permitted values, and safe error messages.

Endpoint tests verify that rejected events do not invoke the persistence mechanism.

## Activity History Queries

Activity history records can be retrieved through the existing internal activity endpoint.

### Endpoint

`GET /api/documents/activity-events/`

### Authentication

Query operations require a dedicated Bearer token configured through:

- `ACTIVITY_QUERY_TOKEN`
- `ACTIVITY_QUERY_TOKEN_FILE`

The Docker secret must be stored at:

`C:/kora-secrets/activity_query_token.txt`

The token must contain 64 lowercase hexadecimal characters and must differ from all producer tokens.

Producer credentials cannot retrieve activity history, and query credentials cannot create activity events.

### Query Parameters

| Parameter | Description | Default |
|---|---|---|
| user_id | Actor or related user UUID | None |
| event | Activity event name | None |
| service | Source microservice | None |
| start_date | Inclusive start datetime | None |
| end_date | Inclusive end datetime | None |
| limit | Maximum records per page (1-100) | 20 |
| offset | Pagination offset (0-10000) | 0 |

All filters are optional and can be combined.

Records are sorted by timestamp and MongoDB identifier in descending order.

### Query Examples

- `/api/documents/activity-events/?event=user_registered`
- `/api/documents/activity-events/?service=svc-identity`
- `/api/documents/activity-events/?limit=10&offset=0`

### Response

The response includes the number of records returned on the current page, the pagination parameters, and the retrieved activity documents.

Invalid query parameters return HTTP 400 with the `invalid_activity_query` error code.

### Security and Scope

The query endpoint is intended exclusively for authorized internal consumers.

The query token grants access to the complete activity history and must never be exposed to the frontend.

End-user authorization and user-scoped access are outside the current implementation scope.

### Testing

- 8 activity query tests passed.
- 22 activity endpoint regression tests passed.
- Real MongoDB retrieval was verified through general, combined-filter, and user-specific queries.

## End-to-End Activity History Validation

The activity history implementation was validated through automated tests and integration checks against the running Docker environment and MongoDB.

### Validation Results

| Validation | Result |
|---|---|
| Automated activity history tests | Passed |
| Activity event reception | Passed |
| MongoDB persistence | Passed |
| Activity event retrieval | Passed |
| UTC timestamp preservation | Passed |
| Required event context | Passed |
| Metadata preservation | Passed |
| Password rejection | Passed |
| JWT rejection | Passed |
| API key rejection | Passed |
| Rejected event persistence prevention | Passed |
| User and event filtering | Passed |
| Inclusive timestamp filtering | Passed |
| Pagination | Passed |
| Descending chronological ordering | Passed |

### Storage Verification

Direct MongoDB inspection confirmed the correct storage of UUID identifiers, ObjectId values, timestamps, event-specific data, and metadata.

Synthetic sensitive values were rejected with HTTP 400, and the corresponding event identifiers were not found in MongoDB.

Pagination was verified using two consecutive pages containing distinct activity records.

### Conclusion

The activity history mechanism successfully receives, validates, stores, and retrieves activity events while enforcing the established document contract and sensitive data restrictions.

The integration checks used synthetic events and did not require additional implementation changes. Pattern-based secret detection remains subject to the previously documented limitations.
