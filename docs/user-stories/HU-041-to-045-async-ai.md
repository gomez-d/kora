# HU-041 a HU-045 — Procesamiento asíncrono de IA (Versión 3)

## Resumen

Estas historias evolucionan la integración de IA de síncrona a asíncrona mediante Redis Streams, manteniendo la arquitectura oficial de Kora.

| HU | Descripción |
|----|-------------|
| HU-041 | Migrar IA a procesamiento asíncrono (negocio publica → Redis → IA) |
| HU-042 | Identificación de alimentos asíncrona con estado consultable |
| HU-043 | Integración del modelo ML existente (YOLO + CLIP) dentro del worker |
| HU-044 | Integración asíncrona con LLM (Groq) |
| HU-045 | Confirmación de alimentos identificados por el usuario |

## Flujo implementado

```
Usuario → Frontend
       → API Gateway
       → Microservicio de negocio
            ↓ publish (ai.processing.requested)
         Redis Stream: ai:requests
            ↓ consume
         Microservicio de IA (worker)
            ↓ VisionClient / LLMClient
            ↓ publish (ai.processing.completed | failed)
         Redis Stream: ai:results
            + Redis key: ai:status:{request_id}  (polling)
```

## Endpoints nuevos / actualizados

### Microservicio de negocio

| Método | Ruta | Descripción |
|--------|------|-------------|
| POST | `/nutrition/food-recognition/` | Sube imagen → 202 + `request_id` |
| GET  | `/nutrition/ai-requests/{request_id}/status/` | Estado y resultado |
| POST | `/nutrition/food-recognition/{request_id}/confirm/` | Confirmar / rechazar detecciones (HU-045) |
| POST | `/nutrition/ai/recommendations/` | Solicitud asíncrona de LLM |

### Microservicio de IA

- Worker (`python worker.py`) consume `ai:requests` y despacha a handlers:
  - `food_recognition` → VisionClient (modelo ML)
  - `llm_recommendation` → LLMClient (Groq)

## Contrato de evento de solicitud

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

## Estado en Redis

Clave: `ai:status:{request_id}` (TTL 24h)

```json
{
  "request_id": "...",
  "status": "processing | completed | failed",
  "updated_at": "...",
  "result": { ... },
  "error": { "code": "...", "message": "..." }
}
```

## Confirmación (HU-045)

Solo los resultados con `confirmed: true` deben usarse para registrar consumo. El endpoint de confirmación permite:

- `action: "confirm"` + opcional `confirmed_foods`
- `action: "reject"`

## Pruebas

- `svc-ai/tests/test_handlers.py` — handlers de food_recognition y llm_recommendation
- `svc-ai/tests/test_consumer.py` — consumer Redis
- `svc-business/nutrition/tests/test_food_recognition.py` — endpoint de reconocimiento
- `svc-business/nutrition/tests/test_recognition_async.py` — status, confirm y LLM async

## Notas de arquitectura

- Se respeta la arquitectura fija: negocio ↔ Redis ↔ IA.
- El modelo ML y el LLM permanecen encapsulados en el Microservicio de IA.
- La imagen se comparte mediante volumen Docker (`ai_images`).
- El Frontend no llama directamente al modelo ni a Redis.

---

## Mejora profesional del módulo conversacional / LLM (sin tocar visión)

### Componentes nuevos / mejorados

| Componente | Responsabilidad |
|------------|-----------------|
| `app/clients/llm_client.py` | Cliente profesional (system + history + temperature + max_tokens) |
| `app/services/llm_service.py` | Orquestación: prompt engineering, contexto de usuario, memoria Redis, guardrails, resultado estructurado |
| Handler `llm_recommendation` | Usa `LLMService` y publica el resultado estructurado |
| Endpoint negocio `POST /nutrition/ai/recommendations/` | Acepta `prompt`, `conversation_id`, `user_context`, `history`, `clear_memory` |

### Payload de ejemplo (negocio → Redis → IA)

```json
{
  "prompt": "¿Qué desayuno me recomiendas?",
  "conversation_id": "opcional-para-continuar-chat",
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

### Resultado estructurado (status completed)

```json
{
  "success": true,
  "type": "llm",
  "conversation_id": "uuid",
  "response": "Texto de la respuesta...",
  "disclaimer": "Esta información es solo orientativa...",
  "meta": {
    "model_called": true,
    "history_turns_used": 4,
    "has_user_context": true,
    "generated_at": "2026-11-30T..."
  }
}
```

### Guardrails incluidos
- Redirección automática si se detecta petición de diagnóstico médico o recetas.
- Rechazo amable de temas fuera de dominio (finanzas, programación, etc.).
- Disclaimer siempre presente.
- Memoria de conversación en Redis (TTL 6 h) por `conversation_id`.

La parte de visión / identificación de alimentos **no se modificó**.
