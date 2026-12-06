"""Activity event catalog for the Identity microservice."""

SERVICE_NAME = "svc-identity"

# Activity categories.
USER_ACTIVITY = "user_activity"
RBAC_ADMINISTRATION = "rbac_administration"

# User activity events.
USER_REGISTERED = "user_registered"
USER_UPDATED = "user_updated"
USER_DEACTIVATED = "user_deactivated"
LOGIN_SUCCEEDED = "login_succeeded"

# RBAC administration events.
ROLE_CREATED = "role_created"
ROLE_UPDATED = "role_updated"
ROLE_DELETED = "role_deleted"

PERMISSION_CREATED = "permission_created"
PERMISSION_UPDATED = "permission_updated"
PERMISSION_DELETED = "permission_deleted"

USER_ROLE_ASSIGNED = "user_role_assigned"
USER_ROLE_REMOVED = "user_role_removed"

ROLE_PERMISSION_ASSIGNED = "role_permission_assigned"
ROLE_PERMISSION_REMOVED = "role_permission_removed"

# Map each authorized event to its corresponding category.
EVENT_CATEGORIES = {
    USER_REGISTERED: USER_ACTIVITY,
    USER_UPDATED: USER_ACTIVITY,
    USER_DEACTIVATED: USER_ACTIVITY,
    LOGIN_SUCCEEDED: USER_ACTIVITY,

    ROLE_CREATED: RBAC_ADMINISTRATION,
    ROLE_UPDATED: RBAC_ADMINISTRATION,
    ROLE_DELETED: RBAC_ADMINISTRATION,

    PERMISSION_CREATED: RBAC_ADMINISTRATION,
    PERMISSION_UPDATED: RBAC_ADMINISTRATION,
    PERMISSION_DELETED: RBAC_ADMINISTRATION,

    USER_ROLE_ASSIGNED: RBAC_ADMINISTRATION,
    USER_ROLE_REMOVED: RBAC_ADMINISTRATION,

    ROLE_PERMISSION_ASSIGNED: RBAC_ADMINISTRATION,
    ROLE_PERMISSION_REMOVED: RBAC_ADMINISTRATION,
}

# Immutable collection of authorized activity events.
ALLOWED_EVENTS = frozenset(EVENT_CATEGORIES)