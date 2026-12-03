# Nutritional API — Business Service

## 1. Overview

This document describes the Business API endpoints used to calculate a user's estimated energy requirements, generate a temporary nutritional-goal proposal, and persist a user-confirmed nutritional goal.

The frontend accesses these endpoints through the API Gateway. It must not call the Business microservice directly.

## 2. Base paths

### API Gateway (client-facing)

- `/api/business/nutritional-requirements/`
- `/api/business/nutritional-goals/proposal/`
- `/api/business/nutritional-goals/`

### Business service (internal)

- `/api/nutritional-requirements/`
- `/api/nutritional-goals/proposal/`
- `/api/nutritional-goals/`

## 3. Authentication and authorization

All endpoints require an authenticated JWT.

| Method and endpoint | Required permission |
|---|---|
| `GET /api/business/nutritional-requirements/` | `nutritional_requirements.read_self` |
| `POST /api/business/nutritional-goals/proposal/` | `nutritional_goals.propose_self` |
| `POST /api/business/nutritional-goals/` | `nutritional_goals.create_self` |

The user identifier is taken from the authenticated JWT (`request.user.user_id`). Clients must not submit a user identifier to select another user's profile or goal.

## 4. GET energy requirements

`GET /api/business/nutritional-requirements/`

Calculates the authenticated user's estimated age, resting energy expenditure (REE), and total daily energy expenditure (TDEE).

### Request

No body or query parameters are required.

### Successful response — 200

```json
{
  "age": 25,
  "sex": "MALE",
  "weight_kg": "70.00",
  "height_m": "1.75",
  "activity_level": "MODERATE",
  "activity_factor": "1.550",
  "energy_requirements": {
    "formula": "Mifflin-St Jeor",
    "ree_kcal_per_day": "1673.75",
    "tdee_kcal_per_day": "2594.31"
  }
}
```

The values above illustrate the response shape; actual values depend on the authenticated user's profile and date of birth.

### Calculation

Mifflin–St Jeor:

- Men: `REE = 10 × weight_kg + 6.25 × height_cm − 5 × age + 5`
- Women: `REE = 10 × weight_kg + 6.25 × height_cm − 5 × age − 161`
- `TDEE = REE × activity_factor`

Activity factors:

| `activity_level` | Factor |
|---|---:|
| `NONE` | 1.200 |
| `LOW` | 1.375 |
| `MODERATE` | 1.550 |
| `HIGH` | 1.725 |
| `VERY_HIGH` | 1.900 |

The implementation converts profile height from meters to centimeters. Age is calculated from Identity's date of birth using the current local date.

### Error responses

| HTTP status | Condition |
|---:|---|
| 400 | Date of birth is missing, invalid, or in the future |
| 400 | Age is outside the supported 19–78 range |
| 400 | Profile contains an unsupported sex or activity level |
| 401 | Authentication is missing or invalid |
| 403 | Required permission is missing |
| 404 | Nutritional profile or Identity user is not found |
| 409 | Multiple nutritional profiles are found for the user |
| 503 | Identity service is unavailable |

Examples of detail messages include:

```json
{
  "detail": "Nutritional profile not found. Please complete your nutritional profile."
}
```

```json
{
  "detail": "Date of birth is missing. Please complete your personal information.",
  "missing_fields": ["date_of_birth"]
}
```

```json
{
  "detail": "Identity service is unavailable. User information could not be retrieved."
}
```

## 5. POST nutritional-goal proposal

`POST /api/business/nutritional-goals/proposal/`

Generates a temporary proposal for an existing goal catalog entry. It does not create or update a `NutritionalGoal` record.

### Request body

```json
{
  "goal_id": "d20956b0-dc56-44be-89ed-abb72d2b185e"
}
```

`goal_id` is required and must identify an existing `Goal`.

### Successful response — 200

```json
{
  "goal_id": "d20956b0-dc56-44be-89ed-abb72d2b185e",
  "goal": "WEIGHT_MAINTENANCE",
  "age": 25,
  "energy_requirements": {
    "formula": "Mifflin-St Jeor",
    "ree_kcal_per_day": "1673.75",
    "tdee_kcal_per_day": "2594.31"
  },
  "calories": "2594.31",
  "protein": "162.14",
  "carbohydrates": "291.86",
  "fat": "86.48",
  "fiber": "36.32",
  "sugar": null,
  "sodium": "2000.00",
  "calculation_basis": {
    "calorie_factor": "1.00",
    "macro_distribution": {
      "protein": "25%",
      "carbohydrates": "45%",
      "fat": "30%"
    },
    "fiber_rule": "14 g per 1000 kcal",
    "sodium_limit_mg": "2000.00"
  }
}
```

The numerical values are illustrative. The actual response is calculated from the user's profile and selected goal.

### Goal calorie factors

| Goal | Factor |
|---|---:|
| `WEIGHT_LOSS` | 0.85 |
| `WEIGHT_MAINTENANCE` | 1.00 |
| `WEIGHT_GAIN` | 1.10 |
| `HEALTHY_EATING` | 1.00 |

`calories = TDEE × calorie_factor`

The proposal calculates:
- Protein: `calories × 0.25 ÷ 4`
- Carbohydrates: `calories × 0.45 ÷ 4`
- Fat: `calories × 0.30 ÷ 9`
- Fiber: `calories × 14 ÷ 1000`
- Sodium: fixed proposal value of `2000.00` mg/day
- Sugar: `null`; the user supplies this value when confirming the goal.

Calculated values are rounded to two decimal places using `ROUND_HALF_UP`.

### Error responses

| HTTP status | Condition |
|---:|---|
| 400 | Invalid request data or unknown goal identifier |
| 400 | Missing, invalid, or future date of birth |
| 400 | Age outside 19–78 years |
| 400 | Unsupported profile sex, activity level, or goal |
| 401 | Authentication is missing or invalid |
| 403 | Required permission is missing |
| 404 | Nutritional profile or Identity user is not found |
| 409 | Multiple nutritional profiles are found |
| 503 | Identity service is unavailable |

The proposal serializer accepts only `goal_id`; unexpected fields are rejected.

## 6. POST create confirmed nutritional goal

`POST /api/business/nutritional-goals/`

Persists the values confirmed by the user. The frontend may submit values returned by the proposal or values edited by the user.

### Request body

```json
{
  "goal_id": "d20956b0-dc56-44be-89ed-abb72d2b185e",
  "calories": "2594.31",
  "protein": "162.14",
  "carbohydrates": "291.86",
  "fat": "86.48",
  "fiber": "36.32",
  "sugar": "25.00",
  "sodium": "2000.00",
  "end_date": "2027-01-01"
}
```

### Writable fields

| Field | Type | Validation |
|---|---|---|
| `goal_id` | UUID | Must reference an existing `Goal` |
| `calories` | Decimal | Greater than zero |
| `protein` | Decimal | Greater than zero |
| `carbohydrates` | Decimal | Greater than zero |
| `fat` | Decimal | Greater than zero |
| `fiber` | Decimal | Greater than zero |
| `sugar` | Decimal | Zero or greater; required by the model |
| `sodium` | Decimal | Greater than zero |
| `end_date` | Date (`YYYY-MM-DD`) | Cannot be in the past |

### Backend-controlled fields

The client must not submit these fields:

| Field | Backend behavior |
|---|---|
| `id` | Generated by the model |
| `start_date` | Assigned from `timezone.localdate()` when confirmed |
| `is_active` | Set to `true` for the newly created goal |
| `created_at` | Generated by the model |
| `profile` | Assigned from the authenticated user's profile |

If `start_date`, `is_active`, or `created_at` is included in the request, validation rejects it. Unknown fields are also rejected.

### Successful response — 201

```json
{
  "id": "64213b3a-50ff-4b5e-b294-fd7c0f4f70cc",
  "goal_id": "d20956b0-dc56-44be-89ed-abb72d2b185e",
  "calories": "2594.31",
  "protein": "162.14",
  "carbohydrates": "291.86",
  "fat": "86.48",
  "fiber": "36.32",
  "sugar": "25.00",
  "sodium": "2000.00",
  "start_date": "2026-12-03",
  "end_date": "2027-01-01",
  "is_active": true,
  "created_at": "2026-12-03T00:04:28.505781Z"
}
```

The identifiers, dates, and values above illustrate the response shape. `start_date` and `created_at` are generated at runtime.

### Active-goal behavior

Creation is performed inside a database transaction:

1. Existing active `NutritionalGoal` records for the authenticated user's profile are deactivated.
2. The new record is created with `is_active=true`.
3. The previous records remain in the database as history.

The operation returns `201 Created` when successful.

### Error responses

| HTTP status | Condition |
|---:|---|
| 400 | Invalid fields, invalid values, past end date, or backend-controlled fields included |
| 401 | Authentication is missing or invalid |
| 403 | Required permission is missing |
| 404 | Nutritional profile is not found |
| 409 | Multiple nutritional profiles are found |

Validation errors are returned using the API's standard error response envelope. For example, a client-supplied `start_date` is rejected under the `errors.start_date` key.

## 7. Goal catalog

The `goal_id` field references the existing `Goal` catalog. The supported seeded entries are:

- `WEIGHT_LOSS`
- `WEIGHT_MAINTENANCE`
- `WEIGHT_GAIN`
- `HEALTHY_EATING`

Clients should use the UUID identifiers returned by the catalog endpoint or otherwise obtained from the authoritative catalog. Do not hardcode identifiers from development data.

## 8. Important client behavior

- Obtain energy requirements before requesting a proposal if the UI needs to show the separate REE/TDEE view.
- Send the selected catalog `goal_id` to the proposal endpoint.
- Treat the proposal as temporary and do not assume it has been saved.
- Display proposed values as editable fields.
- Require the user to provide a sugar value before confirmation.
- Let the user choose `end_date`.
- Do not send `start_date`, `is_active`, `created_at`, `id`, or `profile`.
- After a successful `201`, use the returned `start_date`, `end_date`, and `is_active` values to update the UI.
- Do not assume a previously active goal remains active after a new goal is confirmed.

## 9. Scientific and business-rule notes

The proposal uses the Mifflin–St Jeor equation, activity multipliers, goal calorie factors, a 25/45/30 macro distribution, a fiber rule of 14 g per 1,000 kcal, and a 2,000 mg sodium reference.

The Mifflin–St Jeor equation is a predictive estimate. Kora's activity multipliers and the 15% deficit/10% surplus are application business rules, not exact prescriptions established by the original Mifflin paper. The selected macro distribution is within adult acceptable macronutrient distribution ranges described by the Institute of Medicine, but is not a universal individualized diet prescription.

References and the detailed scientific rationale are maintained in [`../user-stories/HU-049.md`](../user-stories/HU-049.md).

## 10. Related documentation

- [HU-049 — Nutritional Energy Requirements and Goal Proposal](../user-stories/HU-049.md)
- [RBAC permission matrix](../rbac-permission-matrix.md)
