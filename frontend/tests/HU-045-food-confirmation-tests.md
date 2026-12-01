# HU-045 — Pruebas de confirmación de alimentos identificados

## Objetivo

Verificar que el usuario puede revisar, modificar, confirmar o rechazar las detecciones de IA y que solo los resultados confirmados pueden usarse para registrar consumo.

## Precondiciones

- Usuario autenticado.
- Redis y el worker de reconocimiento de alimentos (`svc-ai`) activos.
- Página `food_intake.html` con `kora-vision.js` cargado.

## Casos de prueba de interfaz

### 1. Visualización de detecciones

1. Cargar una foto de alimento y pulsar **Analizar imagen**.
2. Esperar estado `completed`.
3. Esperado:
   - El textarea muestra la lista de detecciones con confianza.
   - El panel `#ai-confirmation-panel` está visible.
   - Hay una lista editable con nombre, porcentaje de confianza y botón **Eliminar** por ítem.
   - Están los botones **Confirmar alimentos**, **Rechazar resultado** y **Usar detección en el formulario**.

### 2. Modificación de alimentos

1. Cambiar el nombre de una detección en el input de la lista.
2. Eliminar una detección incorrecta con **Eliminar**.
3. Esperado: la lista y el textarea se actualizan. No se envía nada al backend hasta confirmar.

### 3. Confirmación

1. Pulsar **Confirmar alimentos** con al menos un nombre no vacío.
2. Esperado:
   - `POST .../food-recognition/{request_id}/confirm/` con `{ "action": "confirm", "confirmed_foods": [ { "food": "...", "confidence": 0.x } ] }`.
   - Respuesta 200 con `confirmed: true`.
   - Mensaje de estado indicando que ya se puede registrar consumo.
   - `sessionStorage.kora_last_confirmed_recognition` es igual al `request_id`.

### 4. Rechazo

1. Tras un análisis, pulsar **Rechazar resultado** y aceptar el confirm del navegador.
2. Esperado:
   - `POST` con `{ "action": "reject" }`.
   - El panel de confirmación se oculta.
   - El textarea indica rechazo.
   - No queda `request_id` confirmado en sessionStorage.

### 5. Usar detección en el formulario

1. Con detecciones visibles, pulsar **Usar detección en el formulario** (o seleccionar texto en el textarea y usarlo).
2. Esperado: el campo **Alimento** del formulario se rellena con el nombre elegido.

### 6. Validaciones de backend (vía UI o API)

| Escenario | Esperado |
|-----------|----------|
| Confirmación con `food: ""` | 400 `invalid_food_name` |
| Confirmación con `confidence: 999` | 400 `invalid_confidence` |
| Confirmación de solicitud aún `processing` | 409 `not_ready` |
| Confirmar una solicitud ya `rejected` | 409 `already_rejected` |
| Confirmar solicitud de otro usuario | 403 `request_forbidden` |

### 7. Protección del registro de consumo

1. Intentar registrar consumo enviando `recognition_request_id` de una solicitud **sin confirmar**.
2. Esperado: el backend responde 400 `recognition_not_confirmed` (o código equivalente) y **no** se crea el registro.
3. Confirmar la solicitud y volver a registrar con el mismo `recognition_request_id`.
4. Esperado: 201 y registro creado.
5. Usar `recognition_request_id` de otro usuario: 403.
6. Usar una solicitud `rejected`: 400 `recognition_rejected`.
7. Registro **manual** sin `recognition_request_id`: sigue permitido (201).

### 8. Bloqueo en UI (complementario)

- El registro de consumo por foto no debe considerarse hecho solo por analizar la imagen.
- El usuario debe pasar por confirmar, o registrar el consumo manualmente desde el catálogo.

## Checklist de aceptación HU-045

- [ ] Se muestran los alimentos identificados con confianza.
- [ ] El usuario puede modificar nombres y eliminar detecciones.
- [ ] El usuario puede confirmar la lista final.
- [ ] El usuario puede rechazar el resultado completo.
- [ ] El backend valida nombres, confianza y estado previo.
- [ ] Solo resultados confirmados pueden usarse para registrar consumo (validación en backend).
- [ ] Los registros manuales sin IA siguen funcionando.
