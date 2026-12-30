from django.core.exceptions import ValidationError
from django.core.validators import validate_email


def normalize_organization_email(value: str) -> str:
    """Validate and normalize an organization email for usernames and lookups."""
    email = value.strip().casefold()
    if not email:
        raise ValidationError("Organization email is required.")
    validate_email(email)
    return email
