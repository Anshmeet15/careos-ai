import os

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.getenv("DJANGO_DEBUG", "false") == "true"
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
ALLOWED_HOSTS += [host.strip() for host in os.getenv("DJANGO_EXTRA_HOSTS", "").split(",") if host.strip()]
# Vercel sets VERCEL=1 and terminates HTTPS in front of Django.
ON_VERCEL = os.getenv("VERCEL") == "1"
if ON_VERCEL:
    ALLOWED_HOSTS += [os.environ[name] for name in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL")
                      if os.getenv(name)]
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CAREOS_TIMING = os.getenv("CAREOS_TIMING", "false") == "true"
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "clinic",
]
MIDDLEWARE = [
    "config.timing.RequestTiming",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": os.getenv("POSTGRES_DB") or os.environ["POSTGRES_DATABASE"],
    "USER": os.environ["POSTGRES_USER"],
    "PASSWORD": os.environ["POSTGRES_PASSWORD"],
    "HOST": os.getenv("POSTGRES_HOST", "db"),
    "PORT": os.getenv("POSTGRES_PORT", "5432"),
    # A hosted database can need longer than a local one to wake up, and is reached over the internet.
    "OPTIONS": {"connect_timeout": 10, "sslmode": "require"} if ON_VERCEL else {"connect_timeout": 3},
}}
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_NAME = "careos_rebuild_session"
CSRF_COOKIE_NAME = "careos_rebuild_csrf"
SECURE_COOKIES = ON_VERCEL or os.getenv("DJANGO_SECURE_COOKIES", "false") == "true"
SESSION_COOKIE_SECURE = SECURE_COOKIES
CSRF_COOKIE_SECURE = SECURE_COOKIES
STATIC_URL = "/django-static/"
STATIC_ROOT = "/tmp/django-static" if ON_VERCEL else "/srv/django-static"
USE_TZ = True
TIME_ZONE = "UTC"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
MEDIA_ROOT = "/var/lib/careos/documents"
DATA_UPLOAD_MAX_MEMORY_SIZE = 256 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 256 * 1024
CELERY_BROKER_URL = "redis://redis:6379/0"
CELERY_TASK_IGNORE_RESULT = True
CELERY_BROKER_CONNECTION_TIMEOUT = 3
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"quiet": {"class": "logging.NullHandler"}},
    "loggers": {
        "django.server": {"handlers": ["quiet"], "propagate": False},
        "django.request": {"handlers": ["quiet"], "propagate": False},
        "django.security": {"handlers": ["quiet"], "propagate": False},
    },
}

PATIENT_PORTAL_FACILITY_ID = os.getenv("PATIENT_PORTAL_FACILITY_ID") or None
PUBLIC_DEPARTMENTS = [name.strip() for name in os.getenv("PUBLIC_DEPARTMENTS", "").split(",") if name.strip()]
PUBLIC_HOSPITAL_PROFILE = os.getenv("PUBLIC_HOSPITAL_PROFILE") == "true"
# Local synthetic demos only. No codes are sent to a phone or email provider.
DEMO_OTP = not ON_VERCEL and os.getenv("CAREOS_DEMO_OTP") == "true"
# Dotted path to an approved server-side callable accepting (E.164 number, OTP).
REPORT_SMS_SENDER = os.getenv("CAREOS_REPORT_SMS_SENDER", "")

CAREOS_FOLLOWUP_DAYS = int(os.getenv("CAREOS_FOLLOWUP_DAYS", "7"))
CAREOS_WHATSAPP_PROVIDER = os.getenv("CAREOS_WHATSAPP_PROVIDER", "off")
CAREOS_WHATSAPP_ACCESS_TOKEN = os.getenv("CAREOS_WHATSAPP_ACCESS_TOKEN", "")
CAREOS_WHATSAPP_PHONE_ID = os.getenv("CAREOS_WHATSAPP_PHONE_ID", "")
CAREOS_WHATSAPP_GRAPH_VERSION = os.getenv("CAREOS_WHATSAPP_GRAPH_VERSION", "")
CAREOS_WHATSAPP_LANGUAGE = os.getenv("CAREOS_WHATSAPP_LANGUAGE", "en")
CAREOS_WHATSAPP_APP_SECRET = os.getenv("CAREOS_WHATSAPP_APP_SECRET", "")
CAREOS_WHATSAPP_VERIFY_TOKEN = os.getenv("CAREOS_WHATSAPP_VERIFY_TOKEN", "")
CAREOS_WHATSAPP_TEMPLATES = {
    kind: os.getenv("CAREOS_WHATSAPP_TEMPLATE_" + kind.upper(), "")
    for kind in ("booking", "queue_soon", "queue_delay", "called", "prescription", "follow_up")
}
