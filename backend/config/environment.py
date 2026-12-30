import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv


def load_project_environment(project_root: Path) -> None:
    """Load the project-root dotenv file without overriding process environment."""
    load_dotenv(dotenv_path=Path(project_root) / ".env", override=False)


def get_bool_environment(name: str, *, default: bool) -> bool:
    """Parse common environment boolean spellings or fail with a clear setting error."""
    value = os.getenv(name)
    if value is None:
        return default

    normalized = value.strip().casefold()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ImproperlyConfigured(
        f"{name} must be a boolean value such as 1, 0, true, or false."
    )
