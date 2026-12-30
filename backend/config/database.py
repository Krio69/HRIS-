from urllib.parse import parse_qsl, unquote, urlparse

from django.core.exceptions import ImproperlyConfigured


def postgres_database(url: str, *, conn_max_age: int = 0) -> dict:
    """Turn a PostgreSQL URL into Django settings.

    Works with Neon's pooled (-pooler) and direct URLs. Use the direct one for
    migrations and data imports. Query parameters such as sslmode are passed on.
    """
    parsed = urlparse(url)
    name = unquote(parsed.path.lstrip("/"))
    if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname or not name:
        # Never include the URL here: it contains the database password.
        raise ImproperlyConfigured(
            "DATABASE_URL must be a PostgreSQL URL: postgresql://USER:PASSWORD@HOST/DATABASE"
        )

    options = dict(parse_qsl(parsed.query))
    if parsed.hostname.endswith(".neon.tech"):
        if options.setdefault("sslmode", "require") not in {"require", "verify-ca", "verify-full"}:
            raise ImproperlyConfigured("DATABASE_URL must use sslmode=require or stricter for Neon.")
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": name,
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname,
        "PORT": parsed.port or 5432,
        "OPTIONS": options,
        "CONN_MAX_AGE": conn_max_age,
        "CONN_HEALTH_CHECKS": conn_max_age > 0,
        # A transaction pooler may give each query a different server connection.
        "DISABLE_SERVER_SIDE_CURSORS": True,
    }
