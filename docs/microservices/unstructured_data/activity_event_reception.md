# Activity Event Reception

## 1. General Information

| Attribute | Value |
| --- | --- |
| Project | Kora |
| User Story | HU-047 — Activity History in MongoDB |
| Subtask | HU-047-T03 — Implement the activity event reception mechanism |
| Receiving Service | svc-unstructured-data |
| Status | Reception implemented and tested; persistence pending |

## 2. Purpose

Implement a centralized mechanism for receiving activity events from authorized Kora microservices.

The reception mechanism authenticates producers, validates incoming documents, verifies source attribution, and returns standardized HTTP responses.

## 3. Related Documentation

- [Activity Event Catalog](activity_event_catalog.md)
- [Activity History Document Schema](activity_history_document_schema.md)
- [JSON Schema](../svc-unstructured-data/documents/schemas/activity_history_document.schema.json)

## 4. Communication Architecture

Activity events are submitted directly to svc-unstructured-data through internal HTTP communication.

Authorized producers:

- svc-identity
- svc-business
- svc-ai
- svc-ai-worker, operating under the svc-ai service identity

The API Gateway is not involved in activity event delivery.

Producers must not access MongoDB directly.

## 5. HTTP Contract

| Attribute | Definition |
| --- | --- |
| Method | POST |
| Endpoint | /api/documents/activity-events/ |
| Content Type | application/json |
| Authentication | Service-specific Bearer token |
| Request Body | Activity history document |

### Docker URL

http://svc-unstructured-data:8000/api/documents/activity-events/

### Local Docker URL

http://localhost:8003/api/documents/activity-events/

### Request Headers

```http
Content-Type: application/json
Authorization: Bearer <SERVICE_ACTIVITY_TOKEN>
```

The request body must comply with the activity history JSON Schema.

## 6. Internal Authentication

Each producing microservice uses an independent authentication token.

| Service | Environment Variable | Docker Secret |
| --- | --- | --- |
| svc-identity | ACTIVITY_IDENTITY_TOKEN | activity_identity_token |
| svc-business | ACTIVITY_BUSINESS_TOKEN | activity_business_token |
| svc-ai | ACTIVITY_AI_TOKEN | activity_ai_token |
| svc-ai-worker | ACTIVITY_AI_TOKEN | activity_ai_token |

Tokens consist of 64 lowercase hexadecimal characters generated from 256 bits of cryptographically secure randomness.

The receiving service has access to all three credentials. Each producer has access only to its assigned credential.

The AI Worker shares the AI service identity and authentication token.

Tokens must be configured, valid, and distinct.

Existing identity audit authentication remains unchanged.

## 7. Secret Management

Docker Secrets are stored outside the repository under:

```text
C:/kora-secrets/
```

Required files:

```text
activity_identity_token.txt
activity_business_token.txt
activity_ai_token.txt
```

Inside Docker containers, secrets are mounted under:

```text
/run/secrets/
```

Local execution supports environment variables and configurable secret file paths through the corresponding `_FILE` variables.

Actual credentials must never be committed to the repository.

## 8. Reception and Validation Components

| Component | Responsibility |
| --- | --- |
| activity_authentication.py | Authenticate and identify the producing service. |
| activity_permissions.py | Authorize access and verify source attribution. |
| activity_parsers.py | Parse JSON requests and enforce the HTTP body size limit. |
| activity_schema_validator.py | Load and apply the JSON Schema. |
| activity_semantic_validator.py | Validate cross-field consistency and modified-field allowlists. |
| activity_serializers.py | Coordinate document validation and size restrictions. |
| activity_exceptions.py | Standardize and sanitize HTTP error responses. |
| activity_views.py | Coordinate the activity event reception operation. |
| urls.py | Register the activity event endpoint. |

## 9. Validation Rules

### 9.1. Structural Validation

Documents are validated against JSON Schema Draft 2020-12.

The schema defines 36 activity event types and enforces:

- Required document attributes.
- Event, category, and service correspondence.
- UUID formats.
- UTC timestamp formats and calendar validity.
- Event-specific data structures.
- Controlled metadata attributes.
- Conditional actor and context restrictions.
- Rejection of unknown attributes.

The runtime dependency is:

```text
jsonschema[format]==4.26.0
```

Format validation must remain enabled.

### 9.2. Semantic Validation

Actor and subject equality is enforced for:

- login_succeeded
- user_updated
- nutritional_profile_created
- nutritional_profile_updated
- consumption_created
- consumption_updated

Administrative operations involving different users remain supported.

Event-specific modified-field allowlists are enforced for six update events.

Only approved field names may be recorded. Previous and new attribute values must not be included.

Actual operation outcomes, identifier provenance, and effective resource changes remain the responsibility of the producing services.

### 9.3. Size Restrictions

| Component | Maximum Size |
| --- | --- |
| HTTP request body | 16 KiB |
| Compact JSON document | 8 KiB |
| Event data | 4 KiB |
| Event metadata | 1 KiB |

Document size is calculated using compact UTF-8 JSON serialization.

Application-level limits do not replace infrastructure-level request limits.

## 10. HTTP Responses

| Status | Error Code | Description |
| --- | --- | --- |
| 400 | invalid_activity_event | Invalid JSON or activity document. |
| 401 | invalid_service_credentials | Missing or invalid credentials. |
| 403 | unauthorized_event_source | Unauthorized event attribution. |
| 405 | method_not_allowed | Unsupported HTTP method. |
| 413 | activity_event_too_large | Request or document size limit exceeded. |
| 415 | unsupported_media_type | Unsupported request content type. |
| 500 | internal_error | Unexpected internal processing failure. |
| 503 | activity_storage_unavailable | Activity persistence is unavailable. |

### Error Response Example

```json
{
    "success": false,
    "code": "invalid_activity_event",
    "message": "The activity event does not match the required document contract."
}
```

Valid and authorized events currently receive HTTP 503 because the persistence mechanism has not yet been implemented.

Future persistence responses will include:

- 201 Created: successfully stored event.
- 200 OK: identical event already stored.
- 409 Conflict: existing event identifier with different content.

Successful storage must never be acknowledged before persistence actually occurs.

## 11. Security Considerations

- Authenticate producers independently of the declared service attribute.
- Reject unauthorized source attribution.
- Preserve existing security audit mechanisms.
- Never expose authentication tokens in HTTP responses or logs.
- Never return original internal exception messages.
- Restrict activity context through event-specific schemas.
- Prevent sensitive values from being included in modified-field records.
- Do not expose the activity endpoint through the API Gateway.
- Use appropriate network restrictions and encrypted transport in production environments.

The current Docker configuration publishes the receiving service port to the host. Authentication remains mandatory regardless of network origin.

## 12. Automated Tests

Tests are located in:

```text
svc-unstructured-data/documents/tests/
```

| Test Module | Test Cases |
| --- | ---: |
| test_activity_authentication.py | 8 |
| test_activity_validation.py | 22 |
| test_activity_endpoint.py | 14 |
| Total | 44 |

### Execution

From svc-unstructured-data:

```powershell
python manage.py test documents.tests -v 2
```

From the repository root:

```powershell
docker compose exec svc-unstructured-data python manage.py test documents.tests -v 2
```

### Results

| Environment | Passed | Failed |
| --- | ---: | ---: |
| Local execution | 44 | 0 |
| Docker execution | 44 | 0 |

## 13. Microservice Communication Tests

Synthetic events were submitted through the Docker network using the actual mounted service credentials.

| Producing Container | Test Event | Expected Status | Result |
| --- | --- | --- | --- |
| svc-identity | user_registered | 503 | Passed |
| svc-business | consumption_created | 503 | Passed |
| svc-ai | llm_recommendation_started | 503 | Passed |
| svc-ai-worker | ai_processing_retried | 503 | Passed |

These tests verified HTTP connectivity, credential availability, authentication, source attribution, and document validation.

No actual AI processing, business mutations, Redis message modifications, or MongoDB activity writes were performed.

## 14. Known Limitations and Pending Work

- MongoDB activity history persistence.
- BSON conversion and activity document serialization.
- Unique event identifier indexes.
- Idempotency and duplicate event conflict handling.
- Automatic event emission from producing microservices.
- Delivery retry and recovery mechanisms.
- Activity history retrieval and access control.
- Production network isolation and encrypted transport.

An unrelated missing JWT configuration in svc-business was corrected locally during integration testing.

A pending nutrition model migration warning was identified but remains outside the scope of this subtask.

## 15. Completion Statement

HU-047-T03 implements and verifies the authenticated activity event reception mechanism.

The receiving endpoint is available, validates authorized activity documents, and returns standardized HTTP responses.

All 44 automated tests passed in both local and Docker environments. Communication tests from all four producing containers were successful.

Actual activity persistence and automatic producer integration remain pending.