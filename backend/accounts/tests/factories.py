from uuid import uuid4

from accounts.models import User


def create_test_user(**fields):
    """Create a test account with a unique email under the required account policy."""
    fields.setdefault("email", f"test-{uuid4().hex}@example.test")
    return User.objects.create_user(**fields)
