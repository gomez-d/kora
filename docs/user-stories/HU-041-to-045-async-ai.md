# HU-041 to HU-045 — Asynchronous AI Processing 

## Summary

These user stories evolve the AI integration from synchronous to asynchronous processing through Redis Streams, while preserving Kora's official architecture.

| HU | Description |
|---|---|
| HU-041 | Migrate AI to asynchronous processing (Business Service → Redis → AI Service) |
| HU-042 | Asynchronous food recognition with queryable processing status |
| HU-043 | Integrate the existing ML model (YOLO + CLIP) into the worker |
| HU-044 | Asynchronous LLM integration (Groq) |
| HU-045 | User confirmation of identified foods |

## Implemented Workflow

```text
User → Frontend
     → API Gateway
     → Business Microservice
          ↓ publish (ai.processing.requested)
       Redis Stream: ai:requests
          ↓ consume
       AI Microservice (worker)
          ↓ VisionClient / LLMClient
          ↓ publish (ai.processing.completed | failed)
       Redis Stream: ai:results
          + Redis key: ai:status:{request_id} (polling)
```

## New / Updated Endpoints

### Business Microservice

| Method | Route | Description |
|---|---|---|
| POST | `/nutrition/food-recognition/` | Uploads an image → 202 + `request_id` |
| GET | `/nutrition/ai-requests/{request_id}/status/` | Retrieves processing status and results |
| POST | `/nutrition/food-recognition/{request_id}/confirm/` | Confirms or rejects detections (HU-045) |
| POST | `/nutrition/ai/recommendations/` | Asynchronous LLM request |

### AI Microservice

- Worker (`python worker.py`) consumes `ai:requests` and dispatches requests to the appropriate handlers:
  - `food_recognition` → VisionClient (ML model)
  - `llm_recommendation` → LLMClient (Groq)

## Request Event Contract

```json
{
  "event_id": "uuid",
  "event_type": "ai.processing.requested",
  "timestamp": "2026-11-30T12:00:00Z",
  "data": {
    "request_id": "uuid",
    "user_id": "uuid",
    "operation": "food_recognition | llm_recommendation",
    "payload": { ... }
  }
}
```

## Redis Status

Key: `ai:status:{request_id}` (TTL: 24 hours)

```json
{
  "request_id": "...",
  "status": "processing | completed | failed",
  "updated_at": "...",
  "result": { ... },
  "error": { "code": "...", "message": "..." }
}
```

## User Confirmation (HU-045)

Only results with `confirmed: true` can be used to register food consumption. The confirmation endpoint supports:

- `action: "confirm"` + optional `confirmed_foods`
- `action: "reject"`

## Tests

- `svc-ai/tests/test_handlers.py` — Tests for food_recognition and llm_recommendation handlers.
- `svc-ai/tests/test_consumer.py` — Redis consumer tests.
- `svc-business/nutrition/tests/test_food_recognition.py` — Food recognition endpoint tests.
- `svc-business/nutrition/tests/test_recognition_async.py` — Status, confirmation, and asynchronous LLM tests.

## Architecture Notes

- The established architecture is preserved: Business Microservice ↔ Redis ↔ AI Microservice.
- The ML model and LLM remain encapsulated within the AI Microservice.
- Images are shared through a Docker volume (`ai_images`).
- The Frontend does not communicate directly with the model or Redis.

---

## Professional Improvements to the Conversational / LLM Module (Vision Unchanged)

### New / Improved Components

| Component | Responsibility |
|---|---|
| `app/clients/llm_client.py` | Production-ready client (system prompt + history + temperature + max_tokens) |
| `app/services/llm_service.py` | Orchestration: prompt engineering, user context, Redis memory, guardrails, and structured output |
| `llm_recommendation` handler | Uses `LLMService` and publishes structured results |
| Business endpoint `POST /nutrition/ai/recommendations/` | Accepts `prompt`, `conversation_id`, `user_context`, `history`, and `clear_memory` |

### Example Payload (Business → Redis → AI)

```json
{
  "prompt": "What do you recommend for breakfast?",
  "conversation_id": "optional-for-continuing-chat",
  "user_context": {
    "sex": "female",
    "age": 29,
    "weight_kg": 62,
    "height_cm": 165,
    "activity_level": "moderate",
    "goal": "maintain",
    "dietary_restrictions": ["lactose-free"]
  },
  "clear_memory": false
}
```

### Structured Result (Completed Status)

```json
{
  "success": true,
  "type": "llm",
  "conversation_id": "uuid",
  "response": "Response text...",
  "disclaimer": "This information is for guidance purposes only...",
  "meta": {
    "model_called": true,
    "history_turns_used": 4,
    "has_user_context": true,
    "generated_at": "2026-11-30T..."
  }
}
```

### Included Guardrails

- Automatic redirection when requests for medical diagnoses or prescriptions are detected.
- Polite refusal of out-of-domain topics (finance, programming, etc.).
- Disclaimer always included.
- Redis conversation memory (6-hour TTL) keyed by `conversation_id`.

**The vision / food recognition component was not modified.**