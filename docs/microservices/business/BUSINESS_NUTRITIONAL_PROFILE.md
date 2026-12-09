# Business Microservice — Nutritional Profile

## 1. Overview

The Business microservice manages the nutritional information associated with each Kora user.

The nutritional profile stores the user's basic nutritional data and complementary information required to maintain a more complete record of their dietary characteristics.

Each authenticated user can have exactly one nutritional profile.

The profile is associated with the authenticated identity through the `user_id` provided by the Identity service and validated using the JWT authentication context.

The nutritional profile is persisted in the Business service PostgreSQL database.

## 2. Responsibilities

The nutritional profile functionality is responsible for:

- Creating a nutritional profile for the authenticated user.
- Retrieving the authenticated user's nutritional profile.
- Updating existing nutritional profile information.
- Managing medical conditions associated with the profile.
- Managing dietary preferences associated with the profile.
- Managing food restrictions associated with the profile.
- Ensuring ownership and data consistency.
- Exposing nutritional profile information through the Business API.

The complementary information is managed as part of the nutritional profile and does not require independent API endpoints.

## 3. Data Models

The functionality uses the following models:

### 3.1 NutritionalProfile

Represents the main nutritional record associated with a user.

Its basic information includes:

- `id`: Unique profile identifier.
- `user_id`: Identifier of the authenticated user.
- `sex`: Biological sex used by nutritional calculations.
- `weight`: User's weight in kilograms.
- `height`: User's height in meters.
- `activity_level`: User's physical activity level.
- `created_at`: Profile creation timestamp.
- `updated_at`: Last profile modification timestamp.

The `user_id` field is unique, ensuring that a user cannot have multiple nutritional profiles.

### 3.2 MedicalCondition

Stores medical conditions associated with a nutritional profile.

Fields:

- `id`: Unique identifier.
- `profile`: Foreign key to `NutritionalProfile`.
- `name`: Medical condition name.
- `description`: Additional information.

Relationship:

```text
NutritionalProfile 1 ─── N MedicalCondition
```

A profile can have multiple medical conditions.

The combination of `profile` and `name` must be unique.

### 3.3 DietaryPreference

Stores dietary preferences associated with a nutritional profile.

Fields:

- `id`: Unique identifier.
- `profile`: Foreign key to `NutritionalProfile`.
- `name`: Dietary preference name.
- `description`: Additional information.

Relationship:

```text
NutritionalProfile 1 ─── N DietaryPreference
```

A profile can have multiple dietary preferences.

The combination of `profile` and `name` must be unique.

### 3.4 RestrictionType

Defines the catalog of available food restriction types.

Fields:

- `id`: Unique identifier.
- `type`: Restriction type code.
- `description`: Type description.

Available types:

| Code | Description |
|---|---|
| `ALLERGY` | Food allergies |
| `UNAVAILABLE` | Foods that are not available to the user |
| `DISLIKE` | Foods the user dislikes or rejects |

These values are stored in the `RestrictionType` catalog and populated through a database migration.

### 3.5 Restriction

Stores individual food restrictions associated with a nutritional profile.

Fields:

- `id`: Unique identifier.
- `profile`: Foreign key to `NutritionalProfile`.
- `restriction`: Foreign key to `RestrictionType`.
- `name`: Restricted food or ingredient.
- `description`: Additional information.

Relationship:

```text
NutritionalProfile 1 ─── N Restriction
RestrictionType   1 ─── N Restriction
```

The restriction type is stored through its foreign key relationship with `RestrictionType`.

The API receives the restriction type code, resolves the corresponding catalog record and assigns the foreign key.

The combination of `profile` and `name` must be unique.

## 4. Database Relationships

The complementary information is stored in relational tables rather than a JSON field.

The general relationship is:

```text
                    NutritionalProfile
                           |
             +-------------+-------------+
             |             |             |
             v             v             v
       MedicalCondition  DietaryPreference  Restriction
                                               |
                                               v
                                         RestrictionType
```

All complementary records belong to a nutritional profile.

Deleting a nutritional profile also deletes its associated medical conditions, dietary preferences and restrictions through the configured cascading relationships.

Restriction types are protected from deletion while they are referenced by restrictions.

## 5. API Endpoints

The Business microservice exposes the nutritional profile through the following internal routes:

| Method | Internal route | Description |
|---|---|---|
| GET | `nutritional-profiles/` | Retrieve the authenticated user's nutritional profile |
| POST | `nutritional-profiles/` | Create the authenticated user's nutritional profile |
| PATCH | `nutritional-profiles/{profile_id}/` | Partially update the nutritional profile |

The API Gateway exposes these operations through:

| Method | Endpoint |
|---|---|
| GET | `/api/business/nutritional-profiles/` |
| POST | `/api/business/nutritional-profiles/` |
| PATCH | `/api/business/nutritional-profiles/{profile_id}/` |

Complementary information is included in the profile request and response payloads.

No independent endpoints are required for medical conditions, dietary preferences or restrictions.

## 6. API Data Structure

### 6.1 Complementary Information Example

The following JSON illustrates the structure of the complementary information included in a nutritional profile:

```json
{
  "medical_conditions": [
    {
      "name": "Diabetes",
      "description": "Type 2 diabetes"
    }
  ],
  "dietary_preferences": [
    {
      "name": "Vegetarian",
      "description": "Does not consume meat"
    }
  ],
  "restrictions": [
    {
      "type": "ALLERGY",
      "name": "Peanuts",
      "description": "Allergic reaction to peanuts"
    },
    {
      "type": "DISLIKE",
      "name": "Broccoli",
      "description": "Dislikes broccoli"
    },
    {
      "type": "UNAVAILABLE",
      "name": "Salmon",
      "description": "Not available in the user's location"
    }
  ]
}
```

This is an illustrative example of the nested structure. The actual API also returns the profile fields and identifiers.

### 6.2 GET Behavior

The GET endpoint returns the authenticated user's nutritional profile, including:

- Basic nutritional information.
- Medical conditions.
- Dietary preferences.
- Food restrictions.

The complementary collections are returned as arrays.

If the user does not have a nutritional profile, the endpoint returns `404 Not Found`.

### 6.3 POST Behavior

The POST endpoint creates a nutritional profile and its complementary records.

The creation process:

1. Identifies the user through the authenticated JWT.
2. Verifies that the user exists through the Identity service.
3. Validates the profile data.
4. Validates the complementary information.
5. Creates the profile.
6. Creates the associated medical conditions, dietary preferences and restrictions.
7. Resolves restriction types through the `RestrictionType` catalog.

The operation is transactional. If a nested record cannot be created, the entire operation is rolled back.

The client cannot provide `user_id` or nested record identifiers during POST.

### 6.4 PATCH Behavior

The PATCH endpoint supports partial updates of the nutritional profile and its complementary information.

For nested collections, the behavior is:

| Payload behavior | Result |
|---|---|
| Field omitted | Existing records remain unchanged |
| Empty array `[]` | All records in that category are deleted |
| Array with existing IDs | Matching records are updated |
| Array with records without IDs | New records are created |
| Existing records omitted from the supplied array | Those records are deleted |

During PATCH, nested record identifiers may be provided to update existing records. Each identifier must belong to the nutritional profile being updated. Records without identifiers are created as new records.

Additional validation rules:

- Nested identifiers must belong to the profile being updated.
- Duplicate identifiers within the same collection are rejected.
- Identifiers belonging to another profile are rejected.
- Restriction type codes must exist in the available catalog.

The update is transactional to preserve data consistency.

### 6.5 HTTP Responses

| Status | Description |
|---|---|
| `200 OK` | Profile retrieved or updated successfully |
| `201 Created` | Profile created successfully |
| `400 Bad Request` | Invalid data or prohibited `user_id` modification |
| `403 Forbidden` | User does not have permission or attempts to access another user's profile |
| `404 Not Found` | Nutritional profile does not exist |
| `409 Conflict` | Authenticated user already has a nutritional profile |
| `503 Service Unavailable` | Identity service cannot verify the authenticated user |

## 7. Validation Rules

### 7.1 Profile Ownership

- A user can only manage their own nutritional profile.
- The authenticated identity is obtained from the JWT.
- The client cannot assign another user's `user_id`.
- Each user can have only one nutritional profile.

### 7.2 Medical Conditions

- `name` is required.
- `description` is required.
- Empty or whitespace-only values are rejected.
- The same name cannot be repeated within the same profile.

### 7.3 Dietary Preferences

- `name` is required.
- `description` is required.
- Empty or whitespace-only values are rejected.
- The same name cannot be repeated within the same profile.

### 7.4 Restrictions

- `type` must be one of the available catalog codes.
- `name` is required.
- `description` is required.
- Empty or whitespace-only values are rejected.
- The same name cannot be repeated within the same profile.

## 8. Security and Authorization

The nutritional profile uses the existing JWT and RBAC authorization mechanisms.

The following permissions protect the profile and all its complementary information:

| Permission | Operation |
|---|---|
| `nutritional_profiles.read_self` | Retrieve the authenticated user's profile and complementary information |
| `nutritional_profiles.create_self` | Create the authenticated user's profile and complementary information |
| `nutritional_profiles.update_self` | Update the authenticated user's profile and complementary information |

No additional RBAC permissions are required for the nested complementary entities.

Ownership validation ensures that a user cannot access or modify another user's profile.

## 9. Database Migrations

The nutritional profile functionality uses the following migrations:

| Migration | Description |
|---|---|
| `0001_initial` | Creates the initial nutritional models, including complementary information models |
| `0002_remove_nutritionalprofile_date_of_birth_and_more` | Updates the nutritional profile schema |
| `0003_seed_nutrition_goals` | Populates the nutritional goals catalog |
| `0004_alter_nutritionalprofile_user_id` | Ensures that each user has a unique nutritional profile |
| `0005_seed_restriction_types` | Populates the restriction type catalog |

The restriction catalog is initialized with:

- `ALLERGY`
- `UNAVAILABLE`
- `DISLIKE`

## 10. Testing

The implementation includes tests for:

- Creating a profile with complementary information.
- Retrieving complementary information through GET.
- Updating existing nested records.
- Creating new nested records through PATCH.
- Deleting omitted nested records.
- Preserving categories not included in PATCH.
- Deleting all records in a category using an empty array.
- Rejecting identifiers belonging to another profile.
- Rejecting nested identifiers during POST.
- Rejecting duplicate nested identifiers.
- Rejecting invalid restriction types.
- Updating restriction types.

The complete nutrition test suite passed:

```text
Ran 164 tests
OK
```

## 11. Scope and Limitations

This functionality is limited to managing and exposing complementary nutritional profile information.

It does not include:

- Artificial intelligence integration.
- Automatic dietary recommendations.
- Automatic medical diagnosis.
- Automatic modification of nutritional goals based on medical conditions.
- Changes to the energy requirement calculations implemented in HU-049.
- Changes to the consumption comparison functionality implemented in HU-048.

The information is stored and made available through the Business API for future use by other authorized application components.

## 12. Architecture

The functionality remains within the existing Kora architecture.

```text
User
  |
  v
Frontend
  |
  v
API Gateway
  |
  v
Business Microservice
  |
  v
PostgreSQL
  |
  +-- NutritionalProfile
  +-- MedicalCondition
  +-- DietaryPreference
  +-- Restriction
  +-- RestrictionType
```

No new microservice, database or communication mechanism is introduced.

The existing API Gateway continues to act as the only external entry point to the backend services.