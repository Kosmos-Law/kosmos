import ast
import os
from pathlib import Path

# noinspection PyPackageRequirements
import environ
from django.core.exceptions import ImproperlyConfigured
from django.forms.renderers import TemplatesSetting


def parse_admins(value):
    try:
        return ast.literal_eval(value)
    except ValueError:
        return []


env = environ.Env(DEBUG=(bool, False), ADMINS=(parse_admins, []))

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

environ.Env.read_env(os.path.join(BASE_DIR, "config/.env"))

# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/3.2/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = env("SECRET_KEY")

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = env("DEBUG")

# NOTE: Allows for insecure transport of OAuth tokens when running locally in DEBUG mode
if DEBUG:
    os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"

# Google may answer a connection with scopes the account granted Kosmos
# before (Calendar, from before 2026-10-28) besides the ones asked for;
# oauthlib would refuse that token as "Scope has changed".
os.environ["OAUTHLIB_RELAX_TOKEN_SCOPE"] = "1"

# check dev v. production environment
ENV = env("ENV")

# A machine that is not production (the dev server runs on a nightly copy
# of production's database) must not double production's notifications:
# by default it pushes to each user's ntfy topic with a suffix (a channel
# of its own), marks its titles, and emails no event notification. Each
# can be set in .env.
NOT_PRODUCTION = ENV != "prod"
NTFY_TOPIC_SUFFIX = env("NTFY_TOPIC_SUFFIX", default="-dev" if NOT_PRODUCTION else "")
NOTIFY_TITLE_PREFIX = env(
    "NOTIFY_TITLE_PREFIX", default="[dev] " if NOT_PRODUCTION else ""
)
EMAIL_NOTIFICATIONS = env.bool("EMAIL_NOTIFICATIONS", default=not NOT_PRODUCTION)

# urls to which the application will respond
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS")

# trusted origins for CSRF (needed when behind nginx proxy)
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

# Application definition

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "mathfilters",
    # "crispy_forms",
    # "crispy_bootstrap5",
    "django.forms",
    "apps.accounts",
    "apps.activity",
    "apps.calendar",
    "apps.checklists",
    "apps.tasks",
    "apps.dash",
    "apps.contacts",
    "apps.case",
    "apps.ai",
    "apps.llm",
    "apps.folders",
    "apps.intakes",
    "apps.matters",
    "apps.search",
    "apps.mcp",
    "apps.settings",
    "apps.trust",
    "apps.invoicing",
    "apps.reports",
    "apps.accounting",
    "apps.management",
    "apps.notes",
    # Retired (Google Drive removed): migrations only, so the migration that
    # drops its tables runs. Taken out in a later release.
    "apps.drive",
    "apps.drafts",
    "apps.mail",
    "django_filters",
    "django_cleanup.apps.CleanupConfig",
    "django_q",
    "watson",
    "simple_history",
]

# Django-Q2 Configuration
Q_CLUSTER = {
    "name": "law_admin",
    "workers": 2,
    "recycle": 500,
    "timeout": 600,  # 10 minutes for OCR tasks
    "retry": 900,
    # A failing task stops after this many attempts instead of looping
    # forever. Without the cap, one task that can never succeed is retried
    # every 15 minutes indefinitely, and its history writes can fill a disk.
    "max_attempts": 10,
    "queue_limit": 50,
    "bulk": 10,
    "orm": "default",
    "catch_up": False,
}

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.common.BrokenLinkEmailsMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.dash.middleware.DailyDashCheckMiddleware",
    "utils.middleware.CurrentUserMiddleware",
    "apps.accounts.middleware.HtmxLoginRedirectMiddleware",
    "apps.accounts.middleware.PermissionMiddleware",
    "apps.accounts.middleware.AuthenticatorRequiredMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
    "utils.build.BuildStampMiddleware",
]

ROOT_URLCONF = "config.urls"

default_loaders = [
    "django.template.loaders.filesystem.Loader",
    "django.template.loaders.app_directories.Loader",
]

cached_loaders = [("django.template.loaders.cached.Loader", default_loaders)]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [str(BASE_DIR.joinpath("templates"))],
        # 'APP_DIRS': True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "config.context.env",
                "config.context.integrations",
                "config.context.payments",
                "config.context.build",
            ],
            "loaders": default_loaders if DEBUG else cached_loaders,
            "libraries": {
                "phone_number": "apps.management.templatetags.phone_numbers",
                "cache_buster": "apps.management.templatetags.cache_buster",
            },
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Database
# https://docs.djangoproject.com/en/3.2/ref/settings/#databases

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql_psycopg2",
        "NAME": env("DB_NAME"),
        "USER": env("DB_USER"),
        "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST", default="localhost"),
        "PORT": env("DB_PORT", default="5432"),
    }
}

# Cache. Same LocMemCache Django defaults to, but with the entry cap
# raised: the default 300-entry cap culls a random third of the cache on
# every write once full, and this cache holds AI chat status/completion
# payloads (ai_status_*) and rate-limit counters. Under the default cap a mid-run cull could evict a research
# run's live status (the trail flashing back to "Checking...") or, worse,
# a finished run's completion payload before the browser polled it.
# It is per-process: each gunicorn worker and the qcluster worker has its
# own copy, so anything that must be seen across processes cannot live here
# (see ai_status below). Rate-limit counts are therefore per worker.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 10_000},
    },
    # AI chat run status (ai_status_<conversation id>): written by the
    # background run thread, read by the polling views. Must be
    # cross-process — prod runs several gunicorn workers and a poll
    # usually lands in a worker other than the one running the thread
    # (per-process LocMem gave each worker a private view, so polls
    # fabricated false "server restarted mid-run" replies). The chat's
    # context-reuse entries (ai_ctx_<conversation id>, compressed) live
    # here for the same reason. The table is created by
    # `manage.py createcachetable`, not a migration.
    "ai_status": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "ai_status_cache",
    },
}

# Password validation
# https://docs.djangoproject.com/en/3.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# Internationalization
# https://docs.djangoproject.com/en/3.2/topics/i18n/

LANGUAGE_CODE = "en-us"

# The firm's time zone: dates shown in the app, schedule times and the
# times in the invitations Kosmos sends.
TIME_ZONE = env("TIME_ZONE", default="America/New_York")

USE_I18N = True

USE_TZ = True

STATIC_URL = "static/"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# User-uploaded media can live on the local filesystem or in an S3-compatible
# object store such as DigitalOcean Spaces. Local is deliberately the default
# so a checkout can run without cloud credentials. Production never exposes
# MEDIA_ROOT through Django's public URL configuration; protected download
# views continue to stream confidential files through Django's storage API.
STORAGE_BACKEND = env("STORAGE_BACKEND", default="local").strip().lower()
if STORAGE_BACKEND not in {"local", "s3"}:
    raise ImproperlyConfigured("STORAGE_BACKEND must be either 'local' or 's3'.")

STORAGES = {
    "default": {
        "BACKEND": (
            "django.core.files.storage.FileSystemStorage"
            if STORAGE_BACKEND == "local"
            else "storages.backends.s3.S3Storage"
        ),
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

if STORAGE_BACKEND == "s3":
    AWS_S3_REGION_NAME = env("DIGITAL_OCEAN_REGION_NAME")
    AWS_S3_ENDPOINT_URL = env("DIGITAL_OCEAN_ENDPOINT_URL")
    AWS_STORAGE_BUCKET_NAME = env("DIGITAL_OCEAN_BUCKET_NAME")
    AWS_S3_ACCESS_KEY_ID = env("DIGITAL_OCEAN_ACCESS_KEY_ID")
    AWS_S3_SECRET_ACCESS_KEY = env("DIGITAL_OCEAN_SECRET_ACCESS_KEY")
    AWS_DEFAULT_ACL = None
    AWS_QUERYSTRING_AUTH = True

if DEBUG is False:
    STATIC_ROOT = os.path.join(BASE_DIR, "static")
else:
    STATICFILES_DIRS = [
        os.path.join(BASE_DIR, "static"),
    ]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.CustomUser"

# Sign-in is by email address (apps/accounts/backends.py); the username is
# a display name.
AUTHENTICATION_BACKENDS = ["apps.accounts.backends.EmailBackend"]

LOGIN_REDIRECT_URL = "tasks:index"
LOGOUT_REDIRECT_URL = "tasks:index"

INTERNAL_IPS = [
    "127.0.0.1",
]

X_FRAME_OPTIONS = "SAMEORIGIN"

if not DEBUG:
    # The reverse proxy terminates TLS and passes requests on as plain HTTP.
    # This header (nginx's proxy_params sets it, overwriting anything the
    # client sent) tells Django the original scheme, so is_secure() and the
    # absolute links built from a request are right.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    # The session and CSRF cookies travel over HTTPS only.
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

EMAIL_BACKEND_MODE = env(
    "EMAIL_BACKEND", default="console" if DEBUG else "smtp"
).strip()

_EMAIL_BACKENDS = {
    "console": "django.core.mail.backends.console.EmailBackend",
    "locmem": "django.core.mail.backends.locmem.EmailBackend",
    "smtp": "django.core.mail.backends.smtp.EmailBackend",
}

if EMAIL_BACKEND_MODE not in _EMAIL_BACKENDS:
    raise ImproperlyConfigured("EMAIL_BACKEND must be one of: console, locmem, smtp.")

EMAIL_BACKEND = _EMAIL_BACKENDS[EMAIL_BACKEND_MODE]
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
# Fail a dead SMTP connection in seconds. Without this, a blocked port hangs
# the request until gunicorn SIGKILLs the worker (bare "Internal Server
# Error") - synchronous sends like the login verification code must surface
# a real error page instead.
EMAIL_TIMEOUT = env.int("EMAIL_TIMEOUT", default=10)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
SERVER_EMAIL = env("SERVER_EMAIL", default="webmaster@localhost")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default=SERVER_EMAIL)
# From address for client-facing billing email (invoice transmissions and
# payment requests). Falls back to DEFAULT_FROM_EMAIL when unset.
BILLING_FROM_EMAIL = env("BILLING_FROM_EMAIL", default=DEFAULT_FROM_EMAIL)
ADMINS = env("ADMINS")
# Invoice-email settings (Reply-To, the contact address shown in the body and
# the BCC list) are not environment variables: they live on the Firm record
# (apps.settings.Firm), so the firm manages them in the UI.

# set cookies (sessions) to last for two months
# default is two weeks, multiplying by four to get two months
SESSION_COOKIE_AGE = 1209600 * 4

SESSION_SAVE_EVERY_REQUEST = True

# On dev, keep sessions off the database. The nightly prod-snapshot import drops
# and recreates the DB, which would wipe the default db-backed django_session
# table and log us out on every device. Storing sessions as files on disk keeps
# them across the refresh (the user row is reimported unchanged, so the session
# auth hash still validates). Gated on ENV, which is stable — unlike DEBUG,
# which we sometimes toggle for testing.
if ENV == "dev":
    SESSION_ENGINE = "django.contrib.sessions.backends.file"
    SESSION_FILE_PATH = os.path.join(BASE_DIR, ".dev-sessions")
    os.makedirs(SESSION_FILE_PATH, exist_ok=True)

# Logging, shared by every app: one rotating file at BASE_DIR/logs/django.log
(BASE_DIR / "logs").mkdir(exist_ok=True)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "{asctime} [{levelname}] {name}: {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "verbose"},
        "file": {
            "class": "logging.FileHandler",
            "filename": BASE_DIR / "logs" / "django.log",
            "formatter": "verbose",
        },
        "null": {"class": "logging.NullHandler"},
    },
    "root": {"handlers": ["console", "file"], "level": "WARNING"},
    "loggers": {
        # Bot-driven bad Host headers are benign; drop them instead of dumping a
        # full traceback per hit, which floods the error log.
        "django.security.DisallowedHost": {"handlers": ["null"], "propagate": False},
    },
}


# CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"
# CRISPY_TEMPLATE_PACK = "bootstrap5"


class CustomFormRendererSpacious(TemplatesSetting):
    form_template_name = "components/form-fields-template-spacious.html"
    label_suffix = ""


class CustomFormRendererCompact(TemplatesSetting):
    form_template_name = "components/form-fields-template-compact.html"
    label_suffix = ""


FORM_RENDERER = "config.settings.CustomFormRendererSpacious"
FORM_SETTINGS = {"label_suffix": ""}

# Shared secret for the intake API a connected website or intake app calls
# (the X-Seam-Key header). While it is empty that API refuses every request.
KOSMOS_SEAM_KEY = env("KOSMOS_SEAM_KEY", default="")

# Mailgun inbound-route webhook (intake-from-email). Every post must carry a
# valid signature made with this key. While it is empty the webhook refuses
# every request.
MAILGUN_WEBHOOK_SIGNING_KEY = env("MAILGUN_WEBHOOK_SIGNING_KEY", default="")
# Local part of the intake address this instance owns. The shared Mailgun
# route posts every message to prod AND dev; prod processes kosmos-intakes@,
# dev processes kosmos-dev-intakes@, each dropping the other's mail. This is what makes
# permanent integration testing against dev possible on a 1-route quota.
INTAKE_INBOUND_RECIPIENT = env(
    "INTAKE_INBOUND_RECIPIENT", default="kosmos-intakes"
).lower()

# The firm's calendar address (apps/calendar/invitations.py), on the same
# Mailgun route as the intake address: a firm user forwards a calendar
# invitation to it to post a firm event, and it is the organiser named in
# the invitations sent to an event's guests, so their answers come back to
# it. Each instance owns its own (calendar@ on production,
# kosmos-dev-calendar@ on a test server). Empty turns both off.
CALENDAR_INBOUND_ADDRESS = env("CALENDAR_INBOUND_ADDRESS", default="").lower()

# Anthropic API Configuration
ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY", default="")

# Google Gemini API Configuration
GEMINI_API_KEY = env("GEMINI_API_KEY", default="")

# Days after a matter closes before the weekly purge deletes its AI chats
# (apps/ai/purge.py). 0 keeps them indefinitely.
CHAT_RETENTION_DAYS = env.int("CHAT_RETENTION_DAYS", default=180)

# Save-time semantic re-indexing (apps/case/semantic.py); tests turn
# it off so every model save does not enqueue an embedding task.
SEMANTIC_AUTO_INDEX = env.bool("SEMANTIC_AUTO_INDEX", default=True)

# Shared Google integration configuration. Keeping credentials beneath one
# configurable directory makes host, container, and secret-volume layouts use
# the same code paths.
_google_data_dir = Path(
    env("GOOGLE_DATA_DIR", default=str(BASE_DIR / "google"))
).expanduser()
GOOGLE_DATA_DIR = (
    _google_data_dir if _google_data_dir.is_absolute() else BASE_DIR / _google_data_dir
)
GOOGLE_CLIENT_SECRET_PATH = GOOGLE_DATA_DIR / "google_tokens.json"
GOOGLE_EMAIL_TOKEN_PATH = GOOGLE_DATA_DIR / "email_tokens.json"
LAW_FIRM_ID = env("LAW_FIRM_ID", default="")

# QuickBooks Online (apps/accounting/intuit.py): the OAuth client of the app
# registered on developer.intuit.com. Development keys reach only sandbox
# companies and production keys only real ones, so the environment says
# which host the keys belong to.
QUICKBOOKS_CLIENT_ID = env("QUICKBOOKS_CLIENT_ID", default="")
QUICKBOOKS_CLIENT_SECRET = env("QUICKBOOKS_CLIENT_SECRET", default="")
QUICKBOOKS_ENVIRONMENT = env("QUICKBOOKS_ENVIRONMENT", default="production")

# Headless LibreOffice, used to apply AI-proposed edits to ODT drafts as
# tracked changes (apps/drafts/redline.py). UNO_PYTHON must be an interpreter
# with UNO bindings — the system python3 with the python3-uno package, not the
# project venv (apt-get install libreoffice-writer-nogui python3-uno).
SOFFICE_BIN = env("SOFFICE_BIN", default="soffice")
UNO_PYTHON = env("UNO_PYTHON", default="/usr/bin/python3")

# Gmail case-email sync
# Parent label whose children are offered in the label-to-matter picker (shown
# without the prefix). Blank offers every user label in the mailbox.
GMAIL_LABEL_ROOT = env("GMAIL_LABEL_ROOT", default="Matters - Open")

# Online invoice payment collection (Phase 2)
# Active processor; "fake" simulates the full card+ACH lifecycle so dev/CI run
# without credentials. Switch to "lawpay" once sandbox keys are configured.
PAYMENT_PROCESSOR = env("PAYMENT_PROCESSOR", default="fake")
# LawPay/AffiniPay (8am) credentials. Public key -> client-side hosted fields;
# secret key -> server-side Basic auth; operating account_id pins funds to the
# operating (non-trust) account. Test-mode keys hit only sandbox accounts.
LAWPAY_PUBLIC_KEY = env("LAWPAY_PUBLIC_KEY", default="")
LAWPAY_SECRET_KEY = env("LAWPAY_SECRET_KEY", default="")
# Deposit accounts per (destination, method) — AffiniPay keeps card and eCheck
# in separate accounts, each with an operating/trust pair. Discover the ids with
# `manage.py lawpay_accounts`. Blank → the gateway auto-selects the primary.
LAWPAY_OPERATING_CARD_ACCOUNT_ID = env("LAWPAY_OPERATING_CARD_ACCOUNT_ID", default="")
LAWPAY_OPERATING_ECHECK_ACCOUNT_ID = env(
    "LAWPAY_OPERATING_ECHECK_ACCOUNT_ID", default=""
)
LAWPAY_TRUST_CARD_ACCOUNT_ID = env("LAWPAY_TRUST_CARD_ACCOUNT_ID", default="")
LAWPAY_TRUST_ECHECK_ACCOUNT_ID = env("LAWPAY_TRUST_ECHECK_ACCOUNT_ID", default="")
LAWPAY_API_BASE = env("LAWPAY_API_BASE", default="https://api.8am.com")
# Stripe credentials (direct, single-account: the self-hosting firm owns the
# Stripe account and provides its own keys). Publishable key -> client-side
# Stripe Elements; secret key -> server-side API; webhook secret -> signature
# verification. Use test-mode keys in the sandbox.
STRIPE_PUBLISHABLE_KEY = env("STRIPE_PUBLISHABLE_KEY", default="")
STRIPE_SECRET_KEY = env("STRIPE_SECRET_KEY", default="")
STRIPE_WEBHOOK_SECRET = env("STRIPE_WEBHOOK_SECRET", default="")
# Confido Legal (Gravity Legal) credentials. GraphQL API, authed with the firm
# secret token via the `x-api-key` header. BOTH bank-account ids are required —
# Confido has no auto-default, so a charge must name the operating (invoices) or
# trust (deposits) account; discover the ids with the `bankAccountsList` query or
# the portal. Webhooks are HMAC-SHA512 signed. Use the sandbox endpoint + js host
# with a sandbox key; switch both to `api.gravity-legal.com` / `js.gravity-legal.com`
# with a live key.
CONFIDO_API_KEY = env("CONFIDO_API_KEY", default="")
CONFIDO_API_BASE = env(
    "CONFIDO_API_BASE", default="https://api.sandbox.gravity-legal.com/v2"
)
CONFIDO_WEBHOOK_SECRET = env("CONFIDO_WEBHOOK_SECRET", default="")
CONFIDO_OPERATING_BANK_ACCOUNT_ID = env("CONFIDO_OPERATING_BANK_ACCOUNT_ID", default="")
CONFIDO_TRUST_BANK_ACCOUNT_ID = env("CONFIDO_TRUST_BANK_ACCOUNT_ID", default="")
CONFIDO_HOSTED_FIELDS_URL = env(
    "CONFIDO_HOSTED_FIELDS_URL",
    default="https://js.sandbox.gravity-legal.com/hosted-fields.js",
)
# How long a tokenized public payment link stays valid (seconds). Default 90
# days; staff can resend an invoice to mint a fresh link.
INVOICE_PAY_LINK_MAX_AGE = env.int(
    "INVOICE_PAY_LINK_MAX_AGE", default=60 * 60 * 24 * 90
)
# How long a tokenized client intake-form link stays valid (seconds). Shorter
# than the pay link — a prospective client should answer promptly, and staff
# can resend the form to mint a fresh token against the same submission.
INTAKE_FORM_LINK_MAX_AGE = env.int(
    "INTAKE_FORM_LINK_MAX_AGE", default=60 * 60 * 24 * 30
)
# Absolute base URL (scheme + host) for links built outside a request context,
# e.g. payment links in emails sent via async_task. Blank → fall back to the
# sending request's host when available.
PUBLIC_BASE_URL = env("PUBLIC_BASE_URL", default="")

# Demo mode (apps/demo, docs/admin/demo.md): a public instance of made-up
# data in which every visitor gets a private copy of a seeded database,
# signed in already, and thrown away once idle. DB_NAME is the home
# database (schema only; nothing is served from it), `manage.py demo_build`
# seeds DEMO_TEMPLATE_DB from it, and each sandbox is a clone of that. The
# database role needs CREATEDB. Everything that would reach outside the
# server is off whatever else the environment says.
DEMO_MODE = env.bool("DEMO_MODE", default=False)
if DEMO_MODE:
    INSTALLED_APPS.append("apps.demo")
    MIDDLEWARE.insert(
        MIDDLEWARE.index("django.middleware.security.SecurityMiddleware") + 1,
        "apps.demo.middleware.SandboxMiddleware",
    )
    MIDDLEWARE.insert(
        MIDDLEWARE.index("django.contrib.auth.middleware.AuthenticationMiddleware") + 1,
        "apps.demo.middleware.DemoUserMiddleware",
    )
    _demo_db = DATABASES["default"]
    DEMO_TEMPLATE_DB = env("DEMO_TEMPLATE_DB", default="") or (
        f"{_demo_db['NAME']}_seed"
    )
    DEMO_SANDBOX_PREFIX = f"{_demo_db['NAME']}_s_"
    # A sandbox goes when it has not been used for this long, or has
    # lived this long whatever its use.
    DEMO_IDLE_MINUTES = env.int("DEMO_IDLE_MINUTES", default=30)
    DEMO_MAX_AGE_HOURS = env.int("DEMO_MAX_AGE_HOURS", default=8)
    # Room for this many at once, and this many from one address.
    DEMO_MAX_SANDBOXES = env.int("DEMO_MAX_SANDBOXES", default=40)
    DEMO_MAX_PER_ADDRESS = env.int("DEMO_MAX_PER_ADDRESS", default=3)
    # The origins that may frame the demo (the landing page), e.g.
    # https://kosmos.law. They must be on the demo's own site (the same
    # registrable domain), or the browser withholds its cookies.
    DEMO_FRAME_ANCESTORS = env.list("DEMO_FRAME_ANCESTORS", default=[])
    DEMO_STATE_DIR = BASE_DIR / ".demo"
    # The connection is pointed at a different database every request.
    _demo_db["CONN_MAX_AGE"] = 0
    # Sessions live in the sandbox and go with it.
    SESSION_ENGINE = "django.contrib.sessions.backends.db"
    SESSION_COOKIE_AGE = DEMO_MAX_AGE_HOURS * 3600
    # Files and cache entries are kept apart by sandbox.
    STORAGES["default"] = {"BACKEND": "apps.demo.storage.SandboxStorage"}
    for _cache in CACHES.values():
        _cache["KEY_FUNCTION"] = "apps.demo.sandbox.cache_key"
    # Nothing leaves the server: no mail, no notifications, no payment
    # processor, no AI provider, no webhooks, no accounting connection.
    EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"
    EMAIL_NOTIFICATIONS = False
    PAYMENT_PROCESSOR = "fake"
    SEMANTIC_AUTO_INDEX = False
    ANTHROPIC_API_KEY = GEMINI_API_KEY = ""
    KOSMOS_SEAM_KEY = MAILGUN_WEBHOOK_SIGNING_KEY = ""
    QUICKBOOKS_CLIENT_ID = QUICKBOOKS_CLIENT_SECRET = ""
    LAWPAY_PUBLIC_KEY = LAWPAY_SECRET_KEY = ""
    STRIPE_PUBLISHABLE_KEY = STRIPE_SECRET_KEY = STRIPE_WEBHOOK_SECRET = ""
    CONFIDO_API_KEY = CONFIDO_WEBHOOK_SECRET = ""
