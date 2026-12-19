"""
Cold Chain – Supervision DHT11 (Django + ESP8266 + IA)
Configuration lue depuis le fichier .env (voir .env.example) ou les variables d'environnement.
Aucun secret n'est écrit en dur dans ce fichier.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Lecture du fichier .env (sans dépendance externe)
# ---------------------------------------------------------------------------
def _load_env_file(path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file(BASE_DIR / ".env")


def env(key, default=""):
    return os.environ.get(key, default)


def env_bool(key, default=False):
    return env(key, str(default)).lower() in ("1", "true", "yes", "on")


def env_list(key, default=""):
    return [x.strip() for x in env(key, default).split(",") if x.strip()]


# ---------------------------------------------------------------------------
# Sécurité / production
# ---------------------------------------------------------------------------
SECRET_KEY = env("SECRET_KEY", "dev-only-change-me-coldchain")
DEBUG = env_bool("DEBUG", True)
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "*")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "DHT",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "projet.urls"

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

WSGI_APPLICATION = "projet.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Africa/Casablanca"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"          # pour collectstatic en production

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Authentification : rôles Technicien / Responsable (voir DHT/roles.py)
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

REST_FRAMEWORK = {
    # Les API sont utilisées par l'ESP8266 et le dashboard (pas de session) :
    # pas d'authentification par session => pas d'erreur CSRF 403.
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
}

# ---------------------------------------------------------------------------
# Règles métier chaîne du froid
# ---------------------------------------------------------------------------
TEMP_MIN = float(env("TEMP_MIN", "2"))
TEMP_MAX = float(env("TEMP_MAX", "8"))

# Clé API optionnelle pour protéger POST /api/post (en-tête X-API-KEY)
API_KEY = env("API_KEY", "")

# ---------------------------------------------------------------------------
# Alertes (email Gmail, Telegram, ntfy) – laisser vide pour désactiver
# ---------------------------------------------------------------------------
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = env("EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_USE_TLS = True
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
DEFAULT_FROM_EMAIL = EMAIL_HOST_USER or "coldchain@localhost"
ALERT_EMAIL_TO = env_list("ALERT_EMAIL_TO", "")

TELEGRAM_TOKEN = env("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = env("TELEGRAM_CHAT_ID", "")
NTFY_TOPIC = env("NTFY_TOPIC", "")

# ---------------------------------------------------------------------------
# Opérateurs (binôme) : nom, rôle et canaux personnels.
# Un canal vide = on utilise le canal commun ci-dessus (TELEGRAM_CHAT_ID, NTFY_TOPIC, ALERT_EMAIL_TO).
# ---------------------------------------------------------------------------
OPERATORS = {
    n: {
        "n": n,
        "name": env(f"OP{n}_NAME", default),
        "role": env(f"OP{n}_ROLE", role),
        "email": env(f"OP{n}_EMAIL", ""),
        "telegram_chat_id": env(f"OP{n}_TELEGRAM_CHAT_ID", ""),
        "ntfy_topic": env(f"OP{n}_NTFY_TOPIC", ""),
    }
    for n, default, role in (
        (1, "Opérateur 1", "Technicien(ne)"),
        (2, "Opérateur 2", "Responsable"),
        (3, "Escalade critique", "Responsable"),
    )
}

# ---------------------------------------------------------------------------
# IA générative (rapport d'incident) – optionnel
# Sans clé : un rapport est quand même produit par le moteur de règles local.
# ---------------------------------------------------------------------------
GEMINI_API_KEY = env("GEMINI_API_KEY", "")
GROQ_API_KEY = env("GROQ_API_KEY", "")
LLM_MODEL = env("LLM_MODEL", "")

# ---------------------------------------------------------------------------
# MQTT (optionnel, utilisation locale avec Mosquitto)
# ---------------------------------------------------------------------------
MQTT_ENABLED = env_bool("MQTT_ENABLED", False)
MQTT_HOST = env("MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(env("MQTT_PORT", "1883"))
MQTT_TOPIC_DHT = env("MQTT_TOPIC_DHT", "sensors/+/dht11")
MQTT_TOPIC_LED = env("MQTT_TOPIC_LED", "devices/esp8266-001/cmd/led")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"DHT": {"handlers": ["console"], "level": "INFO"}},
}
