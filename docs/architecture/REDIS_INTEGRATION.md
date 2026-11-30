# Redis Integration

## 1. Overview

Redis is integrated into the Kora architecture as an infrastructure component responsible for enabling asynchronous communication between the Business and AI microservices.

Its integration establishes the foundation for exchanging events and AI processing requests without requiring long-running synchronous HTTP requests.

Redis Streams provides message persistence, consumer coordination, acknowledgment, and pending message recovery.

The integration is implemented through the following user stories:

- HU-038: Redis infrastructure and connectivity.
- HU-039: Business event publishing.
- HU-040: AI event consumption.
- HU-041: Asynchronous AI processing integration.

## 2. Architecture

Redis is used as an intermediary communication component between the following microservices:

- **Business Microservice:** Publishes events and AI processing requests.
- **Redis:** Stores and transports messages using Redis Streams.
- **AI Microservice:** Provides an independent worker that consumes and dispatches processing requests.

The API Gateway also communicates directly with the AI microservice through HTTP for synchronous or direct requests.

### 2.1. Communication Overview

```text
                    API Gateway
                         |
                         | HTTP
                         v
                  AI Microservice
                    FastAPI API
                         |
                         |
Business                 |
Microservice             |
     |                   |
     | XADD              |
     v                   |
  Redis Streams          |
  ai:requests            |
     |                   |
     | XREADGROUP        |
     v                   |
  AI Event Worker        |
     |                   |
     v                   |
 Event Consumer          |
     |                   |
     v                   |
 Handler Registry        |
     |                   |
     v                   |
 Processing Handler      |
```

The Redis communication channel and the direct API Gateway-to-AI connection serve different purposes and operate independently.

### 2.2. Independent AI Processes

The AI microservice has two independent execution processes:

| Process | Responsibility |
|---|---|
| `svc-ai` | Runs the FastAPI application and exposes HTTP endpoints. |
| `svc-ai-worker` | Consumes and dispatches asynchronous events from Redis Streams. |

The worker does not depend on incoming HTTP requests to receive or process messages.

Both processes share the AI codebase, environment configuration, Redis connection settings, and required shared storage configuration.

## 3. Technology Selection

The following technologies are used:

| Component | Technology |
|---|---|
| Message broker | Redis 7 |
| Messaging mechanism | Redis Streams |
| Python Redis client | redis-py |
| AI API framework | FastAPI |
| Worker execution | Python |
| Consumer coordination | Redis Consumer Groups |
| Message recovery | XAUTOCLAIM |
| Atomic Redis operations | Redis transactions and Lua scripts |
| Containerization | Docker |
| Orchestration | Docker Compose |
| Automated testing | pytest |

Redis Streams was selected because it supports persistent message streams, consumer groups, message acknowledgment, and pending message management.

These capabilities provide the foundation for reliable asynchronous communication.

## 4. Redis Configuration

Redis is configured as a service in the root `docker-compose.yml` file.

### 4.1. Docker Compose Service

```yaml
redis:
  image: redis:7-alpine
  command: redis-server --appendonly yes
  ports:
    - "${REDIS_PORT:-6379}:6379"
  volumes:
    - redis_data:/data
  healthcheck:
    test: ["CMD", "redis-cli", "ping"]
    interval: 5s
    timeout: 3s
    retries: 5
  restart: unless-stopped
```

### 4.2. Configuration Details

- **Image:** `redis:7-alpine`.
- **Port:** Redis uses port `6379` inside the container.
- **Port mapping:** The host port is configurable through `REDIS_PORT`, defaulting to `6379`.
- **Persistence:** Append Only File (AOF) is enabled.
- **Volume:** `redis_data` stores persistent Redis data.
- **Healthcheck:** Docker periodically verifies Redis availability using `redis-cli ping`.
- **Restart policy:** `unless-stopped` allows Docker to restart the service after failures unless it was explicitly stopped.

The named volume must also be declared in the root Compose configuration:

```yaml
volumes:
  postgres_data:
  mongo_data:
  redis_data:
  ai_images:
```

## 5. Environment Variables

Redis connection settings are configured through environment variables to support both local development and Docker execution.

The following variable is required by the Business and AI microservices:

| Variable | Local development | Docker |
|---|---|---|
| `REDIS_URL` | `redis://localhost:6379/0` | `redis://redis:6379/0` |

The local configuration uses `localhost` because the services connect to Redis through the published host port.

The Docker configuration uses `redis` as the hostname because it corresponds to the Redis service name in the Docker Compose network.

The Redis URL should be included in the corresponding environment example files:

- `svc-business/.env.example`
- `svc-business/.env.docker.example`
- `svc-ai/.env.example`
- `svc-ai/.env.docker.example`

Actual environment files containing credentials or sensitive configuration must not be committed to the repository.

## 6. Microservice Integration

### 6.1. Business Microservice

The Business microservice uses the `redis` Python package to establish a Redis connection.

The implementation is located at:

`svc-business/clients/redis_client.py`

The client obtains the connection URL from Django settings and creates a Redis client using `redis.from_url()`.

Connection availability is verified through the Redis `PING` command.

Business also provides a reusable event publisher implemented in:

`svc-business/messaging/publisher.py`

The publisher validates events, serializes them as JSON, and publishes them to the corresponding Redis Stream.

### 6.2. AI Microservice

The AI microservice uses the `redis` Python package to establish a Redis connection.

The implementation is located at:

`svc-ai/app/clients/redis_client.py`

The Redis URL is obtained from environment variables.

The AI microservice provides two independent execution components:

- The FastAPI application.
- The Redis event worker.

The event worker is implemented in:

`svc-ai/worker.py`

The generic event consumer is implemented in:

`svc-ai/app/messaging/consumer.py`

The worker receives events from Redis Streams and dispatches them through the handler registry.

### 6.3. Dependencies

The Redis Python client is declared in the `requirements.txt` file of both microservices.

This ensures that Redis connectivity is available in local virtual environments and Docker images.

The AI service also declares pytest as a development testing dependency.

## 7. Connectivity Verification

The following commands can be used to verify Redis connectivity.

### 7.1. Redis Availability

```powershell
docker compose exec redis redis-cli ping
```

Expected response:

```text
PONG
```

### 7.2. Business Connectivity

```powershell
docker compose exec svc-business python manage.py shell -c "from clients.redis_client import check_redis_connection; print(check_redis_connection())"
```

Expected response:

```text
True
```

### 7.3. AI Connectivity

```powershell
docker compose exec svc-ai python -c "from app.clients.redis_client import check_redis_connection; print(check_redis_connection())"
```

Expected response:

```text
True
```

## 8. Availability and Recovery Testing

Redis availability was tested by stopping and restarting the Redis container.

### 8.1. Redis Unavailable

Stop Redis:

```powershell
docker compose stop redis
```

Execute the connectivity verification commands for both microservices.

Expected response:

```text
False
```

Both microservices should remain running while Redis is unavailable.

### 8.2. Redis Recovery

Restart Redis:

```powershell
docker compose start redis
```

Verify that Redis becomes healthy:

```powershell
docker compose ps redis
```

Once Redis reports `healthy`, execute the connectivity verification commands again.

Expected response:

```text
True
```

### 8.3. Test Results

| Test | Business | AI |
|---|---|---|
| Redis available | True | True |
| Redis stopped | False | False |
| Redis restarted | True | True |

These tests confirm that both microservices can detect Redis unavailability and successfully establish connections again after Redis becomes available.

They do not independently verify complete message processing or end-to-end recovery.

## 9. Messaging Architecture and Implementation Status

Redis Streams is the asynchronous communication mechanism between Business and AI.

The following streams are defined:

| Stream | Producer | Consumer | Purpose |
|---|---|---|---|
| `ai:requests` | Business | AI Worker | AI processing requests. |
| `ai:results` | AI Worker | Business | AI processing results. |
| `ai:requests:dead-letter` | AI Worker | Operational recovery process | Messages that cannot be processed successfully. |

The Dead Letter Stream is used by the AI consumer to isolate invalid messages and messages that have exhausted their processing attempts.

### 9.1. Implementation Status

| User Story | Description | Status |
|---|---|---|
| HU-038 | Redis infrastructure and connectivity integration. | Completed |
| HU-039 | Business event contract, publishing mechanism, and food recognition request integration. | Completed |
| HU-040 | AI event consumer, independent worker, message recovery, retries, and dead-letter handling. | Completed; automated and Docker runtime validation passed |
| HU-041 | Asynchronous AI processing and result communication. | Pending |

HU-039 introduces a reusable event publisher in Business, allowing business operations to publish validated events to Redis Streams.

The first integrated operation is food recognition through image uploads.

Business stores uploaded images in shared temporary storage and publishes image references through `ai:requests`.

HU-040 introduces the generic AI consumer and independent worker infrastructure.

The actual AI processing operations, result publication, and Business result consumption are responsibilities of subsequent user stories.

For additional details, see:

- `docs/user-stories/HU-039.md`
- `docs/user-stories/HU-040.md`
- `docs/architecture/IMAGE_STORAGE.md`

## 10. Message Structure and JSON Contracts

Redis Streams messages follow a standardized JSON structure to ensure consistent communication between the Business and AI microservices.

The message contract is designed to support multiple AI operations, including food recognition from images and personalized food recommendations.

### 10.1. Common Message Structure

All processing request messages share the following structure:

```json
{
  "event_id": "unique-event-identifier",
  "event_type": "event.type",
  "timestamp": "2026-11-24T18:00:00Z",
  "data": {
    "request_id": "unique-request-identifier",
    "user_id": "user-identifier",
    "operation": "operation-name",
    "payload": {}
  }
}
```

| Field | Description |
|---|---|
| `event_id` | Unique identifier for the event. |
| `event_type` | Identifies the type of event being transmitted. |
| `timestamp` | Date and time when the event was generated, in ISO 8601 format. |
| `data` | Contains the information associated with the event. |
| `request_id` | Unique identifier for the AI processing request. Used for correlation and idempotency. |
| `user_id` | Identifies the user associated with the request. |
| `operation` | Specifies the AI operation to execute. |
| `payload` | Contains the input data or references required by the operation. |

### 10.2. AI Processing Request

Business publishes AI processing requests to the `ai:requests` stream.

The event type is:

`ai.processing.requested`

Example:

```json
{
  "event_id": "evt-001",
  "event_type": "ai.processing.requested",
  "timestamp": "2026-11-24T18:00:00Z",
  "data": {
    "request_id": "req-001",
    "user_id": "user-123",
    "operation": "food_recognition",
    "payload": {
      "image_reference": "storage://images/food-001.jpg"
    }
  }
}
```

The `image_reference` field contains a reference to the stored image. Binary image data must not be transmitted directly through Redis Streams.

For food recommendation requests, the same contract is used with a different operation and payload.

Example:

```json
{
  "event_id": "evt-002",
  "event_type": "ai.processing.requested",
  "timestamp": "2026-11-24T18:05:00Z",
  "data": {
    "request_id": "req-002",
    "user_id": "user-123",
    "operation": "food_recommendation",
    "payload": {
      "nutrition_profile": {},
      "preferences": [],
      "allergies": [],
      "health_conditions": [],
      "calorie_goal": 2000
    }
  }
}
```

The payload must contain only the information required by the requested operation. Whenever possible, references should be used instead of duplicating sensitive user information.

### 10.3. Successful Processing Result

After successfully processing a request, AI publishes a result to the `ai:results` stream.

The event type is:

`ai.processing.completed`

Example:

```json
{
  "event_id": "evt-003",
  "event_type": "ai.processing.completed",
  "timestamp": "2026-11-24T18:01:30Z",
  "data": {
    "request_id": "req-001",
    "user_id": "user-123",
    "operation": "food_recognition",
    "status": "completed",
    "result": {
      "food_items": [],
      "confidence": 0.95
    }
  }
}
```

The `result` field contains the output generated by the AI operation. Its internal structure depends on the operation being executed.

### 10.4. Failed Processing Result

If an AI operation cannot be completed due to a functional or permanent processing error, AI publishes a failure result to the `ai:results` stream.

The event type is:

`ai.processing.failed`

Example:

```json
{
  "event_id": "evt-004",
  "event_type": "ai.processing.failed",
  "timestamp": "2026-11-24T18:02:00Z",
  "data": {
    "request_id": "req-001",
    "user_id": "user-123",
    "operation": "food_recognition",
    "status": "failed",
    "error": {
      "code": "AI_PROCESSING_ERROR",
      "message": "The requested operation could not be completed."
    }
  }
}
```

Error messages must not expose credentials, secrets, internal stack traces, or other sensitive implementation details.

### 10.5. Event Types

| Event type | Producer | Stream | Purpose |
|---|---|---|---|
| `ai.processing.requested` | Business | `ai:requests` | Requests AI processing. |
| `ai.processing.completed` | AI | `ai:results` | Reports successful processing. |
| `ai.processing.failed` | AI | `ai:results` | Reports processing failure. |

### 10.6. Message Processing Considerations

The following rules guide the implementation of Redis Streams producers and consumers:

- Each event must have a unique `event_id`.
- Each AI request must have a unique `request_id`.
- The `request_id` must be preserved in the corresponding result to correlate requests and responses.
- Consumers must support idempotent processing to prevent duplicate side effects when messages are delivered more than once.
- Messages must be acknowledged only after the corresponding processing operation and required result publication have completed successfully.
- Consumer Groups must be used to coordinate message processing.
- Pending messages must be recoverable if a consumer becomes unavailable.
- Infrastructure errors and functional processing errors must be handled separately.
- Binary files must not be transmitted through Redis Streams.

The generic event contract and Business publishing mechanism were implemented in HU-039.

The AI consumer infrastructure was implemented in HU-040.

Actual AI processing and result publication are responsibilities of HU-041 and subsequent integration stories.

## 11. AI Event Consumer

The AI event consumer is implemented in:

`svc-ai/app/messaging/consumer.py`

It receives messages from `ai:requests` through the Redis Consumer Group:

`ai-workers`

### 11.1. Message Reception

The consumer uses:

`XREADGROUP`

New messages are read from the `ai:requests` stream.

The consumer reads the serialized event from the Redis Stream field named `message`.

The JSON content is decoded and validated before dispatch.

### 11.2. Event Dispatch

The event consumer delegates processing to the handler registry:

`svc-ai/app/messaging/handlers.py`

The registry associates processing operations with callable handlers.

The operation is obtained from:

`event["data"]["operation"]`

This architecture separates message reception and validation from operation-specific AI processing.

New processing operations can be registered without duplicating the generic Redis consumer implementation.

### 11.3. Unregistered Operations

If an event references an operation without a registered handler, the registry raises:

`HandlerNotRegisteredError`

The consumer logs the condition and leaves the message pending.

Unregistered operations do not consume retry attempts and are not automatically transferred to the Dead Letter Stream.

This allows the generic worker to operate while processing handlers are developed in subsequent user stories.

## 12. Message Acknowledgment and Recovery

The AI consumer implements message acknowledgment and pending message recovery through Redis Streams.

### 12.1. Acknowledgment

Successfully processed messages are acknowledged using:

`XACK`

The consumer acknowledges a message only after its registered handler completes successfully.

The acknowledgment and retry counter deletion are executed together using a Redis transaction.

### 12.2. Pending Message Recovery

The consumer uses:

`XAUTOCLAIM`

This command allows a worker to claim pending messages that have exceeded the configured idle threshold.

The current default threshold is:

`60000 milliseconds`

Recovered messages are checked against their retry counters before being processed again.

The recovery mechanism uses a cursor to continue scanning pending messages in batches.

### 12.3. Heartbeat Renewal

Long-running operations can exceed the pending message idle threshold.

To reduce premature message claiming, the consumer starts a separate heartbeat thread while a registered handler is executing.

The heartbeat executes a Redis Lua script that:

1. Checks whether the message exists in the pending entries list.
2. Verifies that the current consumer still owns the message.
3. Renews its idle time using `XCLAIM` with `IDLE 0` and `JUSTID`.

If the consumer loses ownership or the message is no longer pending, heartbeat renewal stops.

Heartbeat failures are logged.

Heartbeat renewal reduces the probability of concurrent processing caused by premature message recovery. It does not guarantee exactly-once execution or prevent duplicates during all Redis failure scenarios.

Consumers must still support idempotent processing.

## 13. Retry Policy and Dead Letter Handling

The AI consumer implements bounded retries for processing exceptions.

### 13.1. Retry Configuration

The current maximum number of processing attempts is:

`3`

Retry counters are stored in Redis using the following key pattern:

`ai:requests:retries:<message_id>`

Processing exceptions increment the retry counter.

Redis infrastructure errors do not increment processing attempts because the message remains pending for recovery.

Unregistered handlers also do not consume retry attempts.

### 13.2. Dead Letter Stream

Messages that cannot be processed successfully are transferred to:

`ai:requests:dead-letter`

The Dead Letter Stream is used for:

- Invalid messages.
- Messages that have exhausted their processing attempts.

Dead-letter entries contain:

| Field | Description |
|---|---|
| `source_stream` | Original Redis Stream. |
| `source_message_id` | Original message identifier. |
| `original_message` | Original serialized stream fields. |
| `error` | Description of the failure. |
| `attempts` | Number of processing attempts. |
| `failed_at` | UTC timestamp when the message was moved. |

### 13.3. Atomic Dead Letter Handling

Dead-letter publication, acknowledgment of the original message, and retry counter deletion are executed together using a Redis transaction.

The original message is acknowledged only after the dead-letter entry has been successfully written.

This prevents a failed dead-letter publication from silently removing the original pending message.

## 14. Worker and Docker Compose Integration

The AI worker is implemented in:

`svc-ai/worker.py`

The worker initializes logging, obtains the shared Redis client, creates the handler registry, initializes the event consumer, and starts the consumption loop.

### 14.1. Docker Compose Service

The worker is defined as an independent service in the root `docker-compose.yml`.

```yaml
svc-ai-worker:
  build: ./svc-ai
  command: ["python", "worker.py"]
  env_file:
    - ./svc-ai/.env
    - ./svc-ai/.env.docker
  depends_on:
    redis:
      condition: service_healthy
  volumes:
    - ai_images:/tmp/kora-images
  restart: unless-stopped
```

### 14.2. Configuration Details

- **Image:** Uses the same Docker build context as `svc-ai`.
- **Command:** Executes `python worker.py`.
- **Environment:** Uses the AI service environment files.
- **Dependency:** Waits until Redis reports a healthy state.
- **Storage:** Shares the `ai_images` named volume.
- **Restart policy:** Uses `unless-stopped`.
- **Network:** Uses the Docker Compose internal network.
- **HTTP ports:** No HTTP port is exposed by the worker.
- **Redis socket timeout:** Configures a 10-second socket timeout to support blocking Redis Stream reads.


The API server and worker can be started, stopped, and restarted independently.

## 15. Shared Image Storage

Business and AI use a shared temporary storage volume to exchange uploaded images without transferring binary content through Redis.

The Docker named volume is:

`ai_images`

Both microservices mount it at:

`/tmp/kora-images`

The local development configuration uses:

`../tmp/kora-images`

Redis messages contain image references rather than image contents.

Image storage lifecycle, cleanup, and temporary file handling are documented separately in:

`docs/architecture/IMAGE_STORAGE.md`

## 16. Testing

Automated tests are implemented in both microservices.

### 16.1. Business Tests

The Business test suite validates:

- Event contract generation and validation.
- Redis event publication.
- Publishing failure handling.
- Food recognition request integration.
- Image upload validation.
- Authentication and authorization.
- Temporary image cleanup after publishing failure.

The HU-039 Business test suite completed with:

| Metric | Result |
|---|---:|
| Tests executed | 108 |
| Passed | 108 |
| Failed | 0 |
| Errors | 0 |

### 16.2. AI Tests

The AI test suite is located in:

`svc-ai/tests/`

| File | Responsibility |
|---|---|
| `test_contracts.py` | Event contract validation. |
| `test_consumer.py` | Message processing, retries, recovery, heartbeat, and dead-letter behavior. |
| `test_worker.py` | Worker initialization and consumer startup. |

Execute the tests locally using:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```


The HU-040 AI test suite completed with:

| Metric | Result |
|---|---:|
| Tests executed | 22 |
| Passed | 22 |
| Failed | 0 |
| Errors | 0 |

Python compilation was also verified successfully using:

```powershell
.\.venv\Scripts\python.exe -m compileall app\messaging worker.py tests
```

These automated tests use mocks for Redis-dependent consumer behavior.

### 16.3. Redis Runtime Validation

The AI worker was validated against the actual Redis instance running in Docker.

The runtime validation confirmed:

- Redis connectivity from the worker container.
- Consumer Group creation and reuse.
- Successful blocking reads using `XREADGROUP` with a 5000-millisecond block interval.
- Compatibility between the Redis blocking read interval and the configured socket timeout.
- Pending message recovery.
- Correct handling of unregistered operations without consuming retry attempts or moving messages to the Dead Letter Stream.

The Redis client socket timeout was configured to 10 seconds to support blocking stream reads without premature connection timeouts.

The worker successfully recovered pending messages and logged the absence of registered handlers for `food_recognition`. These messages remained pending as expected, since actual AI processing handler registration is outside the scope of HU-040.

This runtime validation confirms the consumer infrastructure operates against Redis in Docker. Full end-to-end Business-to-AI processing validation remains part of HU-041 and subsequent integration testing.


## 17. Reliability and Processing Guarantees

The Redis Streams implementation uses at-least-once message delivery semantics.

The following mechanisms improve processing reliability:

- Redis persistence through AOF.
- Consumer Groups.
- Explicit message acknowledgment.
- Pending message recovery.
- Heartbeat renewal.
- Bounded processing retries.
- Dead Letter Stream.
- Transactional acknowledgment and dead-letter handling.
- Error logging and worker retry loops.

These mechanisms do not provide exactly-once execution.

A worker can fail after performing an operation but before acknowledging the corresponding message. Redis may then deliver the message again.

Operation handlers must therefore be designed to tolerate duplicate delivery, particularly when they introduce external side effects.

## 18. Scope of HU-038, HU-039, and HU-040

### HU-038 — Redis Integration

HU-038 establishes the Redis infrastructure and connection configuration required by the Kora microservices.

The completed scope includes:

- Redis integration into Docker Compose.
- Redis persistence configuration.
- Redis environment variable configuration.
- Selection of Redis Streams as the messaging mechanism.
- Redis client implementation in Business and AI.
- Local and Docker connection verification.
- Redis availability and recovery testing.

### HU-039 — Business Event Publishing

HU-039 establishes the Business-side event publishing mechanism.

The completed scope includes:

- Standardized event contract.
- Event validation.
- Reusable Redis Streams publisher.
- Food recognition endpoint integration.
- Multipart image upload support.
- Shared temporary image storage.
- Publishing error handling.
- Automated Business tests.

### HU-040 — AI Event Consumer

HU-040 establishes the AI-side event consumption infrastructure.

The implemented scope includes:

- Generic Redis Streams consumer.
- Consumer Group management.
- Independent worker process.
- Docker Compose worker service.
- Event contract validation.
- Generic handler registry.
- Message acknowledgment.
- Pending message recovery.
- Heartbeat renewal.
- Bounded processing retries.
- Dead Letter Stream integration.
- Error handling and logging.
- Automated AI tests.

Docker image reconstruction and container-level validation remain pending.

### HU-041 — Asynchronous AI Processing

HU-041 will integrate actual AI processing operations with the generic consumer infrastructure.

Its responsibilities include:

- Registering AI processing handlers.
- Receiving and dispatching actual AI requests.
- Executing the corresponding AI components.
- Publishing completed or failed results.
- Preserving request identifiers for result correlation.
- Tracking processing request states.
- Integrating the asynchronous request flow with Business.

The generic event consumer implemented in HU-040 is intended to be reused without duplicating its infrastructure.

## 19. Scope of Redis Integration

The Redis integration provides the messaging infrastructure required for asynchronous communication between Business and AI.

The implementation is divided into infrastructure, event publishing, event consumption, and actual AI processing.

The following responsibilities remain part of subsequent user stories:

- Actual AI model execution.
- Result publication and consumption.
- Persistent request state tracking.
- Complete Business-to-AI-to-Business end-to-end validation.
- Operational monitoring and recovery procedures for dead-letter messages.

Redis Streams remains the messaging mechanism for asynchronous processing requests and results, while HTTP remains available for synchronous API communication.

This separation allows Kora microservices to evolve independently while maintaining a standardized event communication contract.
