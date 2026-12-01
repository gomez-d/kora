# HU-045 — Food Recognition Confirmation Manual Tests

## Objective

Verify that users can review, modify, confirm, or reject AI food recognition results, and that only confirmed results can be used to register food consumption.

## Prerequisites

- Authenticated user.
- Redis and the food recognition worker (`svc-ai`) running.
- `food_intake.html` loaded with `kora-vision.js`.

## UI Test Cases

### 1. Recognition Results Display

1. Upload a food image and click **Analyze Image**.
2. Wait until the request status becomes `completed`.
3. Expected:
   - The textarea displays the detected food items and their confidence scores.
   - The `#ai-confirmation-panel` is visible.
   - An editable list displays each food name, confidence percentage, and a **Remove** button.
   - The following buttons are available: **Confirm Foods**, **Reject Result**, and **Use Detection in Form**.

### 2. Modify Detected Foods

1. Change the name of a detected food using its input field.
2. Remove an incorrect detection using **Remove**.
3. Expected: the list and textarea are updated. No confirmation request is sent to the backend until the user confirms the results.

### 3. Confirm Foods

1. Click **Confirm Foods** with at least one non-empty food name.
2. Expected:
   - A `POST` request is sent to `.../food-recognition/{request_id}/confirm/` with:

```json
{
  "action": "confirm",
  "confirmed_foods": [
    {
      "food": "...",
      "confidence": 0.9
    }
  ]
}
```

   - The response returns HTTP 200 with `confirmed: true`.
   - A status message indicates that the foods can now be used to register consumption.
   - `sessionStorage.kora_last_confirmed_recognition` contains the corresponding `request_id`.

### 4. Reject Recognition Results

1. Perform another image analysis.
2. Click **Reject Result** and accept the browser confirmation dialog.
3. Expected:
   - A `POST` request is sent with `{ "action": "reject" }`.
   - The confirmation panel is hidden.
   - The textarea displays the rejection status.
   - No confirmed `request_id` remains in sessionStorage.

### 5. Use Detection in the Form

1. With recognition results visible, click **Use Detection in Form** (or select text in the textarea and use it).
2. Expected: the **Food** field in the consumption form is populated with the selected food name.

### 6. Backend Validation (Through UI or API)

| Scenario | Expected Result |
|---|---|
| Confirmation with `food: ""` | HTTP 400 `invalid_food_name` |
| Confirmation with `confidence: 999` | HTTP 400 `invalid_confidence` |
| Confirmation while the request is still `processing` | HTTP 409 `not_ready` |
| Confirmation of an already `rejected` request | HTTP 409 `already_rejected` |
| Confirmation of another user's request | HTTP 403 `request_forbidden` |

### 7. Consumption Registration Protection

1. Attempt to register consumption using a `recognition_request_id` belonging to an **unconfirmed** request.
2. Expected: the backend returns HTTP 400 `recognition_not_confirmed` (or an equivalent error code), and **no record is created**.
3. Confirm the request and try registering consumption again using the same `recognition_request_id`.
4. Expected: HTTP 201 and the consumption record is created.
5. Use a `recognition_request_id` belonging to another user.
6. Expected: HTTP 403.
7. Use a `recognition_request_id` belonging to a `rejected` request.
8. Expected: HTTP 400 `recognition_rejected`.
9. Register consumption **manually**, without `recognition_request_id`.
10. Expected: HTTP 201. Manual registration remains available.

### 8. UI Protection (Complementary)

- Image recognition alone must not be considered a completed consumption registration.
- The user must confirm the recognition results or manually register consumption through the food catalog.

## HU-045 Acceptance Checklist

- [ ] Detected foods and their confidence scores are displayed.
- [ ] Users can edit food names and remove detections.
- [ ] Users can confirm the final food list.
- [ ] Users can reject the entire recognition result.
- [ ] The backend validates food names, confidence scores, and previous request status.
- [ ] Only confirmed results can be used to register consumption (backend validation).
- [ ] Manual consumption registration without AI remains available.