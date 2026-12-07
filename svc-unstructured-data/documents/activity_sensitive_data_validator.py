import re

from .activity_schema_validator import InvalidActivityEventError


SENSITIVE_FIELDS = frozenset({
    "password",
    "password_hash",
    "old_password",
    "new_password",
    "token",
    "access_token",
    "refresh_token",
    "jwt",
    "authorization",
    "api_key",
    "secret",
    "client_secret",
    "private_key",
    "credentials",
    "database_url",
    "email",
    "first_name",
    "last_name",
    "full_name",
    "date_of_birth",
    "phone",
    "phone_number",
    "address",
    "prompt",
})


SENSITIVE_VALUE_PATTERNS = (
    # JWT tokens.
    re.compile(
        r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"
    ),

    # Bearer credentials.
    re.compile(
        r"\bBearer\s+\S+",
        re.IGNORECASE,
    ),

    # Common API key and access token prefixes.
    re.compile(
        r"\b(?:sk-|sk_|gsk_|ghp_|github_pat_|AIza)"
        r"[A-Za-z0-9_-]{16,}"
    ),

    # Private keys.
    re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
    ),

    # Database connection credentials.
    re.compile(
        r"(?:postgres(?:ql)?|mongodb(?:\+srv)?|mysql|redis)"
        r"://[^/\s]*:[^@\s]+@",
        re.IGNORECASE,
    ),

    # Email addresses.
    re.compile(
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
    ),

    # Common password hash formats.
    re.compile(
        r"(?:pbkdf2_sha256\$|pbkdf2_sha1\$|argon2\$|"
        r"\$argon2|\$2[aby]\$|scrypt\$)"
    ),
)


def _raise_sensitive_data_error():
    """Reject sensitive information without exposing its content."""

    raise InvalidActivityEventError(
        "Sensitive information cannot be stored in activity events."
    )


def _validate_value(value):
    """Recursively inspect document fields and values."""

    if isinstance(value, dict):
        for key, nested_value in value.items():
            normalized_key = key.lower().replace("-", "_")

            if normalized_key in SENSITIVE_FIELDS:
                _raise_sensitive_data_error()

            _validate_value(nested_value)

    elif isinstance(value, list):
        for item in value:
            _validate_value(item)

    elif isinstance(value, str):
        if any(
            pattern.search(value)
            for pattern in SENSITIVE_VALUE_PATTERNS
        ):
            _raise_sensitive_data_error()


def validate_sensitive_data(document):
    """Reject activity documents containing sensitive information."""

    _validate_value(document)

    return document