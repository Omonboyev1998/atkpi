"""Kafedra faoliyati tizimi — Django sozlamalari.

Barcha maxfiy va muhitga bog'liq qiymatlar muhit o'zgaruvchilaridan olinadi
(.env.example faylini qarang).
"""
import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name, default=False):
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def env_list(name, default=""):
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-insecure-key-change-me")
DEBUG = env_bool("DEBUG", True)

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

RENDER_EXTERNAL_HOSTNAME = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
if RENDER_EXTERNAL_HOSTNAME:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)
    CSRF_TRUSTED_ORIGINS.append(f"https://{RENDER_EXTERNAL_HOSTNAME}")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "accounts",
    "activities",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "activities.context_processors.site",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "uz"
TIME_ZONE = "Asia/Tashkent"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

# Yuklangan fayllar ochiq URL orqali berilmaydi: ular faqat ruxsat tekshiruvchi
# view (activities:file) orqali yuklab olinadi.
MEDIA_ROOT = Path(os.environ.get("MEDIA_ROOT", BASE_DIR / "media"))
MEDIA_URL = "/media/"

# FILE_STORAGE=db — fayllar diskda emas, ma'lumotlar bazasida saqlanadi
# (diski yo'q hostinglar uchun, masalan Render'ning bepul tarifi).
FILE_STORAGE = os.environ.get("FILE_STORAGE", "local").strip().lower()
if FILE_STORAGE == "db":
    STORAGES["default"] = {"BACKEND": "activities.storage.DatabaseStorage"}

MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "20"))
DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_UPLOAD_MB * 1024 * 1024

LOGIN_URL = "login"
# O'qituvchilar o'zi ro'yxatdan o'tishi (administrator tasdiqlaydi). O'chirish: ALLOW_REGISTRATION=0
MAX_EXTRA_RATE = float(os.environ.get("MAX_EXTRA_RATE", "0.5"))  # ichki o'rindoshlik stavkasi chegarasi
MAX_TOTAL_RATE = float(os.environ.get("MAX_TOTAL_RATE", "1.5"))  # asosiy + o'rindoshlik stavkalari yig'indisi
ALLOW_REGISTRATION = os.environ.get("ALLOW_REGISTRATION", "1").lower() not in ("0", "false", "no")
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Hujjat (PDF) ko'rinishi o'z sahifamizdagi iframe ichida ochiladi — faqat shu sayt ichida ruxsat.
X_FRAME_OPTIONS = "SAMEORIGIN"

# Telegram bildirishnomalari (ixtiyoriy)
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_BOT_USERNAME = os.environ.get("TELEGRAM_BOT_USERNAME", "").strip().lstrip("@")
TELEGRAM_WEBHOOK_SECRET = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "").strip()

# Hujjatdan ma'lumot ajratish uchun Claude API (ixtiyoriy)
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5").strip()

# Scopus (Elsevier) API kaliti — h-indeks va iqtiboslarni yangilash uchun (ixtiyoriy)
SCOPUS_API_KEY = os.environ.get("SCOPUS_API_KEY", "").strip()

# Malaka oshirish muddati (yil): shundan ko'p vaqt o'tsa "Hujjatlar nazorati"da ogohlantirish chiqadi
QUALIFICATION_PERIOD_YEARS = int(os.environ.get("QUALIFICATION_PERIOD_YEARS", "3"))

# Sayt nomlari (interfeysda ko'rinadi)
SITE_TITLE = os.environ.get("SITE_TITLE", "Kafedra faoliyati")
KAFEDRA_NAME = os.environ.get("KAFEDRA_NAME", "Kafedra")
ORG_NAME = os.environ.get("ORG_NAME", "")

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    # HTTPS'siz lokal sinov uchun SECURE_COOKIES=False qilib o'chirish mumkin.
    SESSION_COOKIE_SECURE = env_bool("SECURE_COOKIES", True)
    CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
    SECURE_CONTENT_TYPE_NOSNIFF = True
