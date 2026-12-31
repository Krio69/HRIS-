
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from config.database import postgres_database
from config.environment import get_bool_environment, load_project_environment


# ============================================================
# PROJECT PATHS AND ENVIRONMENT
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent

# Load the root .env file before reading environment variables.
load_project_environment(PROJECT_ROOT)


# ============================================================
# DJANGO CORE CONFIGURATION
# ============================================================

DEBUG = get_bool_environment("DJANGO_DEBUG", default=False)

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "").strip()

if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY must be configured when DEBUG is disabled."
        )
    SECRET_KEY = "development-only-change-me"


if not DEBUG and SECRET_KEY.startswith("replace-with"):
    raise ImproperlyConfigured("DJANGO_SECRET_KEY still has the public example value.")

# Vercel sets VERCEL=1 at build time and at run time.
ON_VERCEL = os.getenv("VERCEL") == "1"

# Enable only behind a proxy that always overwrites X-Forwarded-Proto and X-Real-IP.
TRUST_PROXY_HEADERS = get_bool_environment("DJANGO_TRUST_PROXY_HEADERS", default=ON_VERCEL)
if TRUST_PROXY_HEADERS:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")


def _csv_environment(name: str, default: str) -> list[str]:
    return [
        value.strip()
        for value in os.getenv(name, default).split(",")
        if value.strip()
    ]


ALLOWED_HOSTS = _csv_environment(
    "DJANGO_ALLOWED_HOSTS",
    "localhost,127.0.0.1,backend",
)
if ON_VERCEL:
    # Vercel's own names for this deployment; scheduled jobs are sent to these.
    ALLOWED_HOSTS += [
        host
        for name in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL")
        if (host := os.getenv(name, "").strip())
    ]

FRONTEND_BASE_URL = os.getenv(
    "FRONTEND_BASE_URL",
    "http://localhost:5173" if DEBUG else "",
).strip().rstrip("/")

CSRF_TRUSTED_ORIGINS = _csv_environment("CSRF_TRUSTED_ORIGINS", "") or (
    [FRONTEND_BASE_URL] if FRONTEND_BASE_URL else []
)


# ============================================================
# DATABASE AND REDIS CONFIGURATION
# ============================================================

redis_url = os.getenv("REDIS_URL", "").strip()
database_url = os.getenv("DATABASE_URL", "").strip()

if database_url:
    try:
        database_conn_max_age = int(os.getenv("DATABASE_CONN_MAX_AGE", "0"))
    except ValueError as error:
        raise ImproperlyConfigured("DATABASE_CONN_MAX_AGE must be a whole number.") from error
    DATABASES = {
        "default": postgres_database(database_url, conn_max_age=database_conn_max_age),
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

if DEBUG:
    # Used only by the backup and restore test.
    DATABASES["phase5_restore_test"] = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "phase5_restore_test.sqlite3",
    }


# ============================================================
# EMAIL CONFIGURATION
# ============================================================

SMTP_EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
DEVELOPMENT_EMAIL_BACKEND = "notifications.email_backend.RedactedConsoleEmailBackend"

if DEBUG:
    EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", DEVELOPMENT_EMAIL_BACKEND).strip() or DEVELOPMENT_EMAIL_BACKEND
else:
    EMAIL_BACKEND = os.getenv(
        "EMAIL_BACKEND",
        SMTP_EMAIL_BACKEND,
    ).strip()

EMAIL_HOST = os.getenv("EMAIL_HOST", "smtp.gmail.com").strip()

try:
    EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
except ValueError as error:
    raise ImproperlyConfigured(
        "EMAIL_PORT must be a valid integer."
    ) from error

if not 1 <= EMAIL_PORT <= 65535:
    raise ImproperlyConfigured(
        "EMAIL_PORT must be between 1 and 65535."
    )

EMAIL_USE_TLS = get_bool_environment(
    "EMAIL_USE_TLS",
    default=True,
)

EMAIL_USE_SSL = get_bool_environment(
    "EMAIL_USE_SSL",
    default=False,
)

if EMAIL_USE_TLS and EMAIL_USE_SSL:
    raise ImproperlyConfigured(
        "EMAIL_USE_TLS and EMAIL_USE_SSL cannot both be enabled."
    )

EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "").strip()

# Do not strip or print the password. Preserve its exact value.
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")

DEFAULT_FROM_EMAIL = os.getenv(
    "DEFAULT_FROM_EMAIL",
    "NRS HRIS <noreply@example.invalid>",
).strip()

EMAIL_TIMEOUT = 20

if not DEBUG and EMAIL_BACKEND != SMTP_EMAIL_BACKEND:
    raise ImproperlyConfigured(
        "Production email must use the SMTP email backend."
    )

if not DEBUG:
    required_email_settings = {
        "EMAIL_HOST": EMAIL_HOST,
        "EMAIL_HOST_USER": EMAIL_HOST_USER,
        "EMAIL_HOST_PASSWORD": EMAIL_HOST_PASSWORD,
        "DEFAULT_FROM_EMAIL": DEFAULT_FROM_EMAIL,
    }

    missing_email_settings = [
        name
        for name, value in required_email_settings.items()
        if not value
    ]

    if missing_email_settings:
        raise ImproperlyConfigured(
            "Required production email settings are missing: "
            + ", ".join(missing_email_settings)
        )


# ============================================================
# PASSWORD RECOVERY, LOGIN AND REMINDER CONFIGURATION
# ============================================================

# Vercel Cron sends this as a bearer token. The reminder endpoint is off without it.
CRON_SECRET = os.getenv("CRON_SECRET", "").strip()

try:
    PASSWORD_RESET_TIMEOUT = int(
        os.getenv("PASSWORD_RESET_TIMEOUT", "3600")
    )
except ValueError as error:
    raise ImproperlyConfigured(
        "PASSWORD_RESET_TIMEOUT must be an integer."
    ) from error

if PASSWORD_RESET_TIMEOUT <= 0:
    raise ImproperlyConfigured(
        "PASSWORD_RESET_TIMEOUT must be greater than zero."
    )

try:
    LOGIN_MAX_ATTEMPTS = int(os.getenv("LOGIN_MAX_ATTEMPTS", "5"))
    LOGIN_ATTEMPT_WINDOW_SECONDS = int(
    os.getenv("LOGIN_ATTEMPT_WINDOW_SECONDS", "900")
    )
    TASK_REVIEW_REMINDER_DAYS = int(os.getenv("TASK_REVIEW_REMINDER_DAYS", "2"))
    TASK_REVIEW_ESCALATION_DAYS = int(os.getenv("TASK_REVIEW_ESCALATION_DAYS", "5"))
    ATTENDANCE_REMINDER_BS_DAY = int(os.getenv("ATTENDANCE_REMINDER_BS_DAY", "7"))
except ValueError as error:
    raise ImproperlyConfigured(
    "Login and reminder policy settings must be valid integers."
    ) from error

if LOGIN_MAX_ATTEMPTS < 1 or LOGIN_ATTEMPT_WINDOW_SECONDS < 1:
    raise ImproperlyConfigured("Login throttling settings must be positive.")
if TASK_REVIEW_REMINDER_DAYS < 1:
    raise ImproperlyConfigured("TASK_REVIEW_REMINDER_DAYS must be positive.")
if TASK_REVIEW_ESCALATION_DAYS <= TASK_REVIEW_REMINDER_DAYS:
    raise ImproperlyConfigured(
    "TASK_REVIEW_ESCALATION_DAYS must exceed TASK_REVIEW_REMINDER_DAYS."
    )
if not 1 <= ATTENDANCE_REMINDER_BS_DAY <= 31:
    raise ImproperlyConfigured("ATTENDANCE_REMINDER_BS_DAY must be between 1 and 31.")


# ============================================================
# INSTALLED APPLICATIONS
# ============================================================

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "accounts",
    "organisation",
    "calendar_app",
    "planning",
    "review",
    "attendance",
    "presence",
    "leave",
    "evaluation",
    "notifications",
    "messaging",
    "audit",
    "reporting",
]


# ============================================================
# MIDDLEWARE
# ============================================================

MIDDLEWARE = [
    "config.middleware.HostingMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]


# ============================================================
# URL AND TEMPLATE CONFIGURATION
# ============================================================

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# Vercel would prefer ASGI_APPLICATION if it were set. This project runs on WSGI.
WSGI_APPLICATION = "config.wsgi.application"


# ============================================================
# AUTHENTICATION
# ============================================================

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"
    },
]


# ============================================================
# LANGUAGE AND TIMEZONE
# ============================================================

LANGUAGE_CODE = "en-us"

TIME_ZONE = "Asia/Kathmandu"

USE_I18N = True
USE_TZ = True


# ============================================================
# STATIC FILES
# ============================================================

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# The Vercel function has no collected files, so WhiteNoise serves them from the installed apps.
WHITENOISE_USE_FINDERS = DEBUG or ON_VERCEL
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": (
            "whitenoise.storage.CompressedManifestStaticFilesStorage"
            if not (DEBUG or ON_VERCEL)
            else "whitenoise.storage.CompressedStaticFilesStorage"
        ),
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ============================================================
# LOGGING
# ============================================================

# Django's default hides server errors from the console when DEBUG is off.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "line": {"format": "{levelname} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "stderr": {"class": "logging.StreamHandler", "formatter": "line"},
    },
    "root": {"handlers": ["stderr"], "level": "WARNING"},
    "loggers": {
        "django": {"handlers": ["stderr"], "level": "INFO", "propagate": False},
    },
}


# ============================================================
# SESSION AND CSRF SECURITY
# ============================================================

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG

CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = not DEBUG

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
SECURE_SSL_REDIRECT = (
    not DEBUG
    and get_bool_environment("DJANGO_SECURE_SSL_REDIRECT", default=True)
)
try:
    SECURE_HSTS_SECONDS = (
        int(os.getenv("DJANGO_HSTS_SECONDS", "31536000"))
        if not DEBUG
        else 0
    )
except ValueError as error:
    raise ImproperlyConfigured(
        "DJANGO_HSTS_SECONDS must be a valid integer."
    ) from error
SECURE_HSTS_INCLUDE_SUBDOMAINS = (
    not DEBUG
    and get_bool_environment("DJANGO_HSTS_INCLUDE_SUBDOMAINS", default=True)
)
SECURE_HSTS_PRELOAD = (
    not DEBUG
    and get_bool_environment("DJANGO_HSTS_PRELOAD", default=True)
)


# ============================================================
# CACHE CONFIGURATION
# ============================================================

CACHES = {
    "default": (
        {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": redis_url,
        }
        if redis_url
        else {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "hris-local-cache",
        }
    )
}


# ============================================================
# DJANGO REST FRAMEWORK
# ============================================================

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_THROTTLE_RATES": {
        scope: os.getenv(f"THROTTLE_{scope.upper()}", rate)
        for scope, rate in {
            "password_reset": "5/hour",
            "password_reset_confirm": "10/hour",
            "email_verification": "5/hour",
            "email_verification_confirm": "10/hour",
            "staff_message": "30/min",
        }.items()
    },
    # Rate limits use REMOTE_ADDR, not the X-Forwarded-For text a visitor can write.
    "NUM_PROXIES": 0,
}


# ============================================================
# PRODUCTION CONFIGURATION VALIDATION
# ============================================================

if not DEBUG:
    required_production_settings = {
        "DJANGO_SECRET_KEY": SECRET_KEY,
        "DJANGO_ALLOWED_HOSTS": ",".join(ALLOWED_HOSTS),
        "CSRF_TRUSTED_ORIGINS": ",".join(CSRF_TRUSTED_ORIGINS),
        "DATABASE_URL": database_url,
        "REDIS_URL": redis_url,
        "FRONTEND_BASE_URL": FRONTEND_BASE_URL,
    }

    missing_production_settings = [
        name
        for name, value in required_production_settings.items()
        if not value
    ]

    if missing_production_settings:
        raise ImproperlyConfigured(
            "Required production settings are missing: "
            + ", ".join(missing_production_settings)
        )

    if not FRONTEND_BASE_URL.startswith("https://"):
        raise ImproperlyConfigured("FRONTEND_BASE_URL must start with https:// in production.")
