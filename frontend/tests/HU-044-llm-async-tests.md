# HU-044 — Manual Testing: Asynchronous LLM Chat

## Objective

Verify that the Kora AI chat uses the asynchronous processing flow:

`Frontend → API Gateway → svc-business (POST /nutrition/ai/recommendations/) → Redis → svc-ai → Redis (status) → Frontend (polling)`

Also verify that conversation context and the medical disclaimer are preserved.

## Prerequisites

- Authenticated user with a valid JWT.
- Redis running.
- `svc-ai` worker consuming the request stream.
- API Gateway routing `/api/business/` to the business service.
- (Optional) Nutritional profile stored in `sessionStorage` or `localStorage` as `kora_nutritional_profile` to test user context.

## Test Cases

### 1. Accepted Request

1. Open the chat panel (button "Talk to Kora AI").
2. Send a valid message, for example: `What healthy breakfast would you recommend?`.
3. Expected: the loading message "Thinking..." is displayed.
4. In Network: `POST /api/business/nutrition/ai/recommendations/` returns **202** with `request_id` and `status: processing`.

### 2. Pending Processing and Polling

1. After receiving the 202 response, the frontend periodically sends requests to `GET /api/business/nutrition/ai-requests/{request_id}/status/`.
2. While the status is `processing`, the loading message updates with the elapsed time in seconds.
3. Expected: no long-running synchronous HTTP request remains open to `/ai/process`.

### 3. Response Received

1. When the worker finishes, the status changes to `completed` and `result` contains the LLM response.
2. Expected:
   - The loading message is removed.
   - The bot response is displayed.
   - The medical disclaimer stating that the information does not constitute a medical diagnosis is displayed.
   - If the response includes `conversation_id`, it is stored in `sessionStorage` (`kora_llm_conversation_id`).

### 4. Conversation Persistence

1. Send a second message in the same chat panel.
2. Expected: the `POST` request body includes the previous `conversation_id`.
3. The LLM response may reference the context of the previous conversation.

### 5. Nutritional Context

1. Store an example profile in the browser storage:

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

2. Send a message.
3. Expected: the request body includes `user_context` with the permitted fields and no arbitrary fields.

### 6. Provider Error or Worker Failure

1. Simulate a failure (for example, an invalid API key or a stopped worker until the timeout is reached).
2. Expected:
   - The status changes to `failed` or the polling timeout is reached.
   - An error message is displayed in the chat.
   - The chat form becomes available again.

### 7. Empty Prompt

1. Attempt to send an empty message, if the interface allows it.
2. Expected: the backend returns HTTP 400 with `prompt_required` if a request without a valid prompt is received.

### 8. Mandatory Disclaimer

1. Verify that every successful response displays a disclaimer similar to: "This information does not constitute a medical diagnosis..."

## HU-044 Acceptance Checklist

- [ ] The chat does not use the synchronous `/ai/process` endpoint for recommendations.
- [ ] It uses `POST /api/business/nutrition/ai/recommendations/`.
- [ ] It polls the request status until `completed` or `failed`.
- [ ] It preserves `conversation_id`.
- [ ] It sends `user_context` when available.
- [ ] It displays the medical disclaimer.
- [ ] It handles errors and timeouts visibly.