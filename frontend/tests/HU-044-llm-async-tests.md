# HU-044 — Pruebas manuales del chat LLM asíncrono

## Objetivo

Verificar que el chat de Kora AI utiliza el flujo asíncrono:

`Frontend → API Gateway → svc-business (POST /nutrition/ai/recommendations/) → Redis → svc-ai → Redis (estado) → Frontend (polling)`

y que la conversación y el disclaimer se conservan.

## Precondiciones

- Usuario autenticado con JWT válido.
- Redis en ejecución.
- Worker de `svc-ai` consumiendo el stream de solicitudes.
- API Gateway enrutando `/api/business/` hacia negocio.
- (Opcional) Perfil nutricional guardado en `sessionStorage` o `localStorage` como `kora_nutritional_profile` para probar contexto.

## Casos de prueba

### 1. Solicitud aceptada

1. Abrir el panel de chat (botón "Habla con Kora AI").
2. Enviar un mensaje válido, por ejemplo: `¿Qué desayuno saludable me recomiendas?`.
3. Esperado: aparece el mensaje de carga "Pensando…".
4. En Network: `POST /api/business/nutrition/ai/recommendations/` responde **202** con `request_id` y `status: processing`.

### 2. Procesamiento pendiente y polling

1. Tras el 202, el frontend consulta periódicamente `GET /api/business/nutrition/ai-requests/{request_id}/status/`.
2. Mientras el estado sea `processing`, el texto de carga se actualiza con los segundos transcurridos.
3. Esperado: no se mantiene abierta una petición HTTP síncrona larga hacia `/ai/process`.

### 3. Respuesta recibida

1. Cuando el worker termina, el estado pasa a `completed` y `result` contiene la respuesta del LLM.
2. Esperado:
   - Se elimina el mensaje de carga.
   - Se muestra la respuesta del bot.
   - Se muestra el disclaimer de que no constituye diagnóstico médico.
   - Si la respuesta incluye `conversation_id`, se guarda en `sessionStorage` (`kora_llm_conversation_id`).

### 4. Conversación conservada

1. Enviar un segundo mensaje en el mismo panel.
2. Esperado: el body del `POST` incluye el `conversation_id` previo.
3. La respuesta del LLM puede referirse al contexto de la conversación anterior.

### 5. Contexto nutricional

1. Guardar un perfil de ejemplo en storage:

```js
sessionStorage.setItem("kora_nutritional_profile", JSON.stringify({
  sex: "female",
  age: 28,
  weight: 62,
  height: 1.65,
  activity_level: "moderate",
  goal: "maintain"
}));
```

2. Enviar un mensaje.
3. Esperado: el body incluye `user_context` con campos permitidos (sin campos arbitrarios).

### 6. Error del proveedor o fallo del worker

1. Simular un fallo (por ejemplo API key inválida, o worker detenido hasta el timeout).
2. Esperado:
   - Estado `failed` o timeout del polling.
   - Mensaje de error visible en el chat (no se cuelga indefinidamente).
   - El formulario de chat se rehabilita.

### 7. Prompt vacío

1. Intentar enviar un mensaje vacío (si la interfaz lo permite).
2. Esperado: el backend responde 400 `prompt_required` si llega una petición sin prompt válido.

### 8. Disclaimer obligatorio

1. En una respuesta exitosa, verificar que siempre se muestre un texto del tipo: "Esta información no constituye un diagnóstico médico…".

## Checklist de aceptación HU-044

- [ ] El chat no usa `/ai/process` síncrono para recomendaciones.
- [ ] Usa `POST /api/business/nutrition/ai/recommendations/`.
- [ ] Hace polling de estado hasta `completed` o `failed`.
- [ ] Conserva `conversation_id`.
- [ ] Envía `user_context` cuando está disponible.
- [ ] Muestra disclaimer médico.
- [ ] Maneja errores y timeouts de forma visible.
