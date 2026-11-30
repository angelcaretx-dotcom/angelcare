"""
Django settings for the AngelCare Transit backend.

All environment-specific values (secrets, hosts, database, CORS origins)
come from environment variables — see `.env.example`. Nothing
environment-specific is hard-coded here so this file works unchanged in
dev, staging, and production.
"""

import os
import sys
from pathlib import Path
from urllib.parse import urlparse

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: list[str]) -> list[str]:
    value = os.environ.get(name)
    if not value:
        return default
    return [item.strip() for item in value.split(",") if item.strip()]


# --- Core ---

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
DEBUG = env_bool("DJANGO_DEBUG", False)

if not SECRET_KEY:
    if DEBUG:
        # Fixed, clearly-labeled dev-only key so local setup doesn't
        # require generating one. Never used when DEBUG is off.
        SECRET_KEY = "django-insecure-dev-only-key-do-not-use-in-production"
    else:
        raise RuntimeError(
            "DJANGO_SECRET_KEY must be set via environment variable when "
            "DJANGO_DEBUG is not enabled."
        )

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1"])


# --- Applications ---

INSTALLED_APPS = [
    # "unfold" must precede the admin app entry below -- it overrides
    # admin/*.html templates, and Django's app_directories template
    # loader checks apps in INSTALLED_APPS order (ADR 0016).
    #
    # Explicitly BasicAppConfig, not the bare "unfold" string: bare
    # "unfold" resolves to unfold.apps.DefaultAppConfig (it sets
    # `default = True`), whose ready() unconditionally overwrites
    # `admin.site` with a plain UnfoldAdminSite() instance -- clobbering
    # AngelCareAdminConfig.default_site below regardless of app order.
    # BasicAppConfig is Unfold's own documented escape hatch for
    # exactly this: combining Unfold with another package (django-otp)
    # that also needs to control the admin.site instance.
    "unfold.apps.BasicAppConfig",
    # Replaces the bare "django.contrib.admin" string: registers
    # AngelCareAdminSite (Unfold's UI + django-otp's MFA, ADR 0014 +
    # 0016) as the real admin.site, via Django's documented
    # AdminConfig.default_site mechanism.
    "accounts.apps.AngelCareAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "django_otp",
    "django_otp.plugins.otp_totp",
    # Single-use backup / recovery codes (ADR 0024).
    "django_otp.plugins.otp_static",
    "audit",
    "documents",
    "organization",
    "payers",
    "billing",
    "claims",
    "compliance",
    "passengers",
    "drivers",
    "vehicles",
    "transportation",
    "trips",
    "notifications",
    "accounts.apps.AccountsConfig",
    "backups",
    "driver_app",
    "riders",
    "verification",
    "contact",
    "trash",
    "intake",
    "facilities",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    # Staff screens in Texas time; storage stays UTC.
    "accounts.middleware.OperationsTimezoneMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    # First-login gate: replace temporary password, then set up an
    # authenticator (ADR 0025). Needs auth, OTP and messages above.
    "accounts.middleware.StaffSetupMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # templates/ at the project root: currently just
        # templates/admin/login.html, a project-level override of
        # Unfold's own login page (ADR 0016) that adds the MFA
        # otp_token field. DIRS is checked before each app's own
        # templates/ dir, so this wins over Unfold's version.
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# --- Database ---
# DATABASE_URL, e.g. postgres://user:pass@host:5432/dbname
# Falls back to local SQLite only when DEBUG is on and DATABASE_URL is unset,
# so local development doesn't require a running PostgreSQL instance.

DATABASE_URL = os.environ.get("DATABASE_URL")

if DATABASE_URL:
    # conn_max_age=0: no persistent connections. Correct for a
    # serverless host (each invocation is short-lived; reusing a
    # connection across a frozen/thawed function can hand back a dead
    # one) and harmless for a persistent process, since production
    # sits behind Supabase's PgBouncer pooler anyway (ADR 0011) --
    # Django doesn't need to do its own connection reuse on top of
    # that. DISABLE_SERVER_SIDE_CURSORS is required for PgBouncer's
    # transaction-mode pooling, which doesn't support them.
    DATABASES = {
        "default": {
            **dj_database_url.parse(DATABASE_URL, conn_max_age=0),
            "DISABLE_SERVER_SIDE_CURSORS": True,
        },
    }
elif DEBUG:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    raise RuntimeError("DATABASE_URL must be set when DJANGO_DEBUG is not enabled.")


# --- Password validation ---

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# --- Internationalization ---
# UTC internally everywhere; convert to local time only at presentation.

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# Where "today" is reckoned for operational views such as the admin
# dashboard (ADR 0023). Storage and the API stay UTC. Central time
# covers nearly all of the State of Texas service area
# (docs/business-decisions-log.md); far-west Texas is Mountain time.
OPERATIONS_TIME_ZONE = "America/Chicago"

# Shown as the account name's issuer in authenticator apps for newly
# enrolled devices (ADR 0024).
OTP_TOTP_ISSUER = "AngelCare Transit"


# --- Static files ---

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# --- User-uploaded files (documents/) ---
# Local filesystem storage for local dev (ADR 0004: no cloud account
# needed to develop). Production (Vercel has no persistent disk --
# ADR 0011) uses Supabase Storage via documents.storage.SupabaseStorage
# -- see docs/decisions/0012-supabase-storage.md.
MEDIA_URL = "media/"
# Overridable so a backup restore drill (ADR 0021) can restore files
# into a throwaway directory instead of the real local media/.
MEDIA_ROOT = Path(os.environ.get("DJANGO_MEDIA_ROOT", BASE_DIR / "media"))

SUPABASE_STORAGE_URL = os.environ.get("SUPABASE_STORAGE_URL", "")
SUPABASE_STORAGE_KEY = os.environ.get("SUPABASE_STORAGE_KEY", "")
SUPABASE_STORAGE_BUCKET = os.environ.get("SUPABASE_STORAGE_BUCKET", "Documents")

if SUPABASE_STORAGE_URL and SUPABASE_STORAGE_KEY:
    DEFAULT_FILE_STORAGE_BACKEND = "documents.storage.SupabaseStorage"
else:
    DEFAULT_FILE_STORAGE_BACKEND = "django.core.files.storage.FileSystemStorage"

STORAGES = {
    "default": {
        "BACKEND": DEFAULT_FILE_STORAGE_BACKEND,
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Only /admin/ has a login page in this project (no separate staff
# frontend). Without this, a login reached without an explicit ?next=
# falls back to Django's own default, /accounts/profile/, which this
# project doesn't define -- a 404 immediately after a successful login.
LOGIN_URL = "/admin/login/"

# Staff sign in with a username (ModelBackend); drivers sign in to the
# driver app with their email or phone (ADR 0029). The driver backend
# only answers calls made with `identifier=`, never the admin login.
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "driver_app.auth.DriverLoginBackend",
    # Website "My trips" accounts (ADR 0031): only answers `rider_email=`.
    "riders.auth.RiderLoginBackend",
    # Facility portal (ADR 0042): only answers `facility_email=`.
    "facilities.auth.FacilityLoginBackend",
]
LOGIN_REDIRECT_URL = "/admin/"


# --- Admin theme (Unfold) ---
# Branded, sidebar-navigation admin UI (ADR 0016) -- combined with MFA
# (ADR 0014) via accounts/admin_site.py::AngelCareAdminSite, registered
# as the real admin.site through accounts/apps.py::AngelCareAdminConfig.
# Color values are plain hex; Unfold converts them internally. "primary"
# is anchored at the two real brand colors also used on the public site
# (web/src/app/globals.css: --color-brand-blue at 400, --color-brand-
# blue-dark at 600), with a hand-built ramp around them for the rest --
# not derived from a design tool, but visually consistent and using the
# exact brand hex at its two known-good points.

from django.templatetags.static import static  # noqa: E402
from django.urls import reverse_lazy  # noqa: E402
from django.utils.text import format_lazy  # noqa: E402


def _can_use_trash(user):
    from trash.services import can_use_trash

    return can_use_trash(user)


def _is_superuser(request):
    return request.user.is_active and request.user.is_superuser


def _can_view_billing(request):
    return request.user.has_perm("billing.view_invoice")


def _can_view_rate_cards(request):
    return request.user.has_perm("billing.view_ratecard")


def _can_view_driver_pay(request):
    return request.user.has_perm("billing.view_driverpayplan")


def _can_view_facilities(request):
    return request.user.has_perm("facilities.view_facility")


def _can_view_profit(request):
    return request.user.has_perm("billing.view_invoice") and request.user.has_perm("billing.view_driverpayplan")


def _can_create_invoices(request):
    return request.user.has_perm("billing.add_invoice")


def _can_view_quotes(request):
    return request.user.has_perm("billing.view_quote")


def _can_view_payments(request):
    return request.user.has_perm("billing.view_payment")


def _can_view_payment_settings(request):
    return request.user.has_perm("billing.view_paymentterms")


def _can_view_claims(request):
    return request.user.has_perm("claims.view_claim")


UNFOLD = {
    "SITE_TITLE": "AngelCare Transit Admin",
    "SITE_HEADER": "AngelCare Transit",
    "SITE_SUBHEADER": "Non-Emergency Medical Transportation",
    "SITE_SYMBOL": "airport_shuttle",
    "SITE_LOGO": lambda request: static("accounts/logo.svg"),
    "SHOW_HISTORY": True,
    "SHOW_VIEW_ON_SITE": True,
    # Admin home page: what needs attention today (ADR 0023).
    "DASHBOARD_CALLBACK": "accounts.dashboard.dashboard_callback",
    "COLORS": {
        "primary": {
            "50": "#f0f8fc",
            "100": "#dbeef7",
            "200": "#b8ddef",
            "300": "#8ecfe8",
            "400": "#4fb1e4",  # --color-brand-blue
            "500": "#2d90c2",
            "600": "#2d6f91",  # --color-brand-blue-dark
            "700": "#235a75",
            "800": "#1c485e",
            "900": "#163a4b",
            "950": "#0e2530",
        },
    },
    "SIDEBAR": {
        "show_search": True,
        "command_search": True,
        "show_all_applications": True,
        "navigation": [
            {
                "title": "Operations",
                "separator": True,
                "items": [
                    {
                        # How a request becomes a paid ride (ADR 0048).
                        "title": "Office guide",
                        "icon": "menu_book",
                        "link": reverse_lazy("admin:organization_guide"),
                    },
                    {
                        "title": "Trip Requests",
                        "icon": "inbox",
                        "link": reverse_lazy("admin:transportation_triprequest_changelist"),
                    },
                    {
                        "title": "Day board",
                        "icon": "view_kanban",
                        "link": reverse_lazy("admin:trips_trip_board"),
                    },
                    {
                        "title": "On-time & SLA",
                        "icon": "monitoring",
                        "link": reverse_lazy("admin:trips_trip_sla"),
                    },
                    {
                        "title": "Trips",
                        "icon": "route",
                        "link": reverse_lazy("admin:trips_trip_changelist"),
                    },
                    {
                        "title": "Standing orders",
                        "icon": "event_repeat",
                        "link": reverse_lazy("admin:trips_standingorder_changelist"),
                    },
                    {
                        "title": "Prior authorizations",
                        "icon": "verified",
                        "link": reverse_lazy("admin:trips_priorauthorization_changelist"),
                        "permission": lambda request: request.user.has_perm("trips.view_priorauthorization"),
                    },
                    {
                        "title": "Trip imports",
                        "icon": "upload_file",
                        "link": reverse_lazy("admin:intake_importbatch_changelist"),
                    },
                    {
                        "title": "Turn-downs",
                        "icon": "do_not_disturb_on",
                        "link": reverse_lazy("admin:trips_turndown_changelist"),
                    },
                    {
                        "title": "Website messages",
                        "icon": "mail",
                        "link": reverse_lazy("admin:contact_contactmessage_changelist"),
                    },
                ],
            },
            {
                "title": "Facilities",
                "separator": True,
                "items": [
                    {
                        "title": "Facilities",
                        "icon": "local_hospital",
                        "link": reverse_lazy("admin:facilities_facility_changelist"),
                        "permission": _can_view_facilities,
                    },
                    {
                        "title": "Follow-ups due",
                        "icon": "event_upcoming",
                        "link": format_lazy("{}?follow_up=due", reverse_lazy("admin:facilities_facility_changelist")),
                        "permission": _can_view_facilities,
                    },
                    {
                        "title": "Import facilities",
                        "icon": "upload_file",
                        "link": reverse_lazy("admin:facilities_facility_import"),
                        "permission": lambda request: request.user.has_perm("facilities.add_facility"),
                    },
                    {
                        "title": "Portal users",
                        "icon": "key",
                        "link": reverse_lazy("admin:facilities_facilityuser_changelist"),
                        "permission": lambda request: request.user.has_perm("facilities.view_facilityuser"),
                    },
                ],
            },
            {
                "title": "People & Fleet",
                "separator": True,
                "items": [
                    {
                        "title": "Passengers",
                        "icon": "groups",
                        "link": reverse_lazy("admin:passengers_passenger_changelist"),
                    },
                    {
                        "title": "Rider accounts",
                        "icon": "account_circle",
                        "link": reverse_lazy("admin:riders_rideraccount_changelist"),
                    },
                    {
                        "title": "Drivers",
                        "icon": "badge",
                        "link": reverse_lazy("admin:drivers_driver_changelist"),
                    },
                    {
                        "title": "Vehicles",
                        "icon": "directions_car",
                        "link": reverse_lazy("admin:vehicles_vehicle_changelist"),
                    },
                    {
                        "title": "Import drivers and vehicles",
                        "icon": "upload_file",
                        "link": reverse_lazy("admin:drivers_driver_import"),
                        "permission": lambda request: request.user.has_perm("drivers.add_driver")
                        or request.user.has_perm("vehicles.add_vehicle"),
                    },
                    {
                        "title": "Daily vehicle checks",
                        "icon": "fact_check",
                        "link": reverse_lazy("admin:vehicles_vehiclecheck_changelist"),
                    },
                    {
                        "title": "Payers",
                        "icon": "payments",
                        "link": reverse_lazy("admin:payers_payer_changelist"),
                    },
                ],
            },
            {
                "title": "Billing",
                "separator": True,
                "items": [
                    {
                        "title": "Invoices",
                        "icon": "receipt_long",
                        "link": reverse_lazy("admin:billing_invoice_changelist"),
                        "permission": _can_view_billing,
                    },
                    {
                        "title": "Create invoices",
                        "icon": "request_quote",
                        "link": reverse_lazy("admin:billing_invoice_batch"),
                        "permission": _can_create_invoices,
                    },
                    {
                        "title": "Prices emailed",
                        "icon": "outgoing_mail",
                        "link": reverse_lazy("admin:billing_quote_changelist"),
                        "permission": _can_view_quotes,
                    },
                    {
                        # What customers paid online (ADR 0050): a record, never edited here.
                        "title": "Payments",
                        "icon": "credit_card",
                        "link": reverse_lazy("admin:billing_payment_changelist"),
                        "permission": _can_view_payments,
                    },
                    {
                        # The on/off switch and the refund wording customers read.
                        "title": "Payment settings",
                        "icon": "tune",
                        "link": reverse_lazy("admin:billing_paymentterms_changelist"),
                        "permission": _can_view_payment_settings,
                    },
                    {
                        "title": "Rate cards",
                        "icon": "sell",
                        "link": reverse_lazy("admin:billing_ratecard_changelist"),
                        "permission": _can_view_rate_cards,
                    },
                    {
                        "title": "Driver pay plans",
                        "icon": "payments",
                        "link": reverse_lazy("admin:billing_driverpayplan_changelist"),
                        "permission": _can_view_driver_pay,
                    },
                    {
                        "title": "Driver pay statement",
                        "icon": "receipt",
                        "link": reverse_lazy("admin:billing_driverpayplan_statement"),
                        "permission": _can_view_driver_pay,
                    },
                    {
                        "title": "1099 year-end totals",
                        "icon": "calendar_month",
                        "link": reverse_lazy("admin:billing_driverpayplan_year_end"),
                        "permission": _can_view_driver_pay,
                    },
                    {
                        "title": "Trip profit",
                        "icon": "trending_up",
                        "link": reverse_lazy("admin:billing_invoice_profit"),
                        "permission": _can_view_profit,
                    },
                    {
                        "title": "Claims",
                        "icon": "assignment_turned_in",
                        "link": reverse_lazy("admin:claims_claim_changelist"),
                        "permission": _can_view_claims,
                    },
                    {
                        "title": "Claims needing attention",
                        "icon": "priority_high",
                        "link": reverse_lazy("admin:claims_claim_attention"),
                        "permission": _can_view_claims,
                    },
                    {
                        "title": "837P files",
                        "icon": "description",
                        "link": reverse_lazy("admin:claims_claimfile_changelist"),
                        "permission": _can_view_claims,
                    },
                    {
                        "title": "TMHP response files",
                        "icon": "move_to_inbox",
                        "link": reverse_lazy("admin:claims_responsefile_changelist"),
                        "permission": _can_view_claims,
                    },
                    {
                        "title": "Claims settings",
                        "icon": "settings",
                        "link": reverse_lazy("admin:claims_claimsettings_changelist"),
                        "permission": _can_view_claims,
                    },
                ],
            },
            {
                "title": "Compliance",
                "separator": True,
                "items": [
                    {
                        "title": "Documents",
                        "icon": "description",
                        "link": reverse_lazy("admin:documents_document_changelist"),
                    },
                    {
                        "title": "Compliance Records",
                        "icon": "verified",
                        "link": reverse_lazy("admin:compliance_compliancerecord_changelist"),
                    },
                ],
            },
            {
                "title": "Organization",
                "separator": True,
                "items": [
                    {
                        "title": "Organization",
                        "icon": "business",
                        "link": reverse_lazy("admin:organization_organization_changelist"),
                    },
                    {
                        "title": "Launch checklist",
                        "icon": "checklist",
                        "link": reverse_lazy("admin:organization_launch_checklist"),
                        "permission": _is_superuser,
                    },
                ],
            },
            {
                "title": "System",
                "separator": True,
                "items": [
                    {
                        "title": "Notification Log",
                        "icon": "mail",
                        "link": reverse_lazy("admin:notifications_notificationlog_changelist"),
                    },
                    {
                        "title": "Audit Log",
                        "icon": "history",
                        "link": reverse_lazy("admin:audit_auditlog_changelist"),
                    },
                    {
                        "title": "Admin history (adds, changes, deletes)",
                        "icon": "manage_history",
                        "link": reverse_lazy("admin:admin_logentry_changelist"),
                        "permission": _is_superuser,
                    },
                    {
                        "title": "Trash",
                        "icon": "delete",
                        "link": reverse_lazy("admin:trash_trashentry_changelist"),
                        "permission": lambda request: _can_use_trash(request.user),
                    },
                    {
                        "title": "Staff Users",
                        "icon": "person",
                        "link": reverse_lazy("admin:auth_user_changelist"),
                        "permission": _is_superuser,
                    },
                    {
                        "title": "Groups & Roles",
                        "icon": "shield_person",
                        "link": reverse_lazy("admin:auth_group_changelist"),
                        "permission": _is_superuser,
                    },
                ],
            },
            {
                "title": "Account",
                "separator": True,
                "items": [
                    {
                        # Backup codes, authenticators, recovery (ADR 0024).
                        "title": "My security",
                        "icon": "encrypted",
                        "link": reverse_lazy("admin:security"),
                    },
                ],
            },
        ],
    },
}


# --- CORS ---
# Only the configured frontend origin(s) may call this API from a browser.

CORS_ALLOWED_ORIGINS = env_list("DJANGO_CORS_ALLOWED_ORIGINS", [])


# --- Django REST Framework ---

REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "20/hour",
        "rider_auth": "300/hour",
        "facility_auth": "300/hour",
        # Website email codes, per visitor IP (ADR 0033).
        "verify": "30/hour",
        "user": "1000/hour",
    },
}


# --- Email / Notifications ---
# Local dev (default): console backend -- emails print to the runserver
# terminal, no credentials or account needed (see ADR 0004). Tests use
# Django's in-memory backend automatically. Production must set
# DJANGO_EMAIL_BACKEND to a real backend (e.g. smtp) and the
# corresponding host/port/user/password -- see .env.example.

DEFAULT_EMAIL_BACKEND = (
    "django.core.mail.backends.console.EmailBackend"
    if DEBUG
    else "django.core.mail.backends.smtp.EmailBackend"
)
EMAIL_BACKEND = os.environ.get("DJANGO_EMAIL_BACKEND", DEFAULT_EMAIL_BACKEND)
EMAIL_HOST = os.environ.get("DJANGO_EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("DJANGO_EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("DJANGO_EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("DJANGO_EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("DJANGO_EMAIL_USE_TLS", True)
# A mail server that stops answering must fail the send, not hold the request until the
# platform ends it: an email cut off that way is never tried again (its "sent" mark stays).
EMAIL_TIMEOUT = int(os.environ.get("DJANGO_EMAIL_TIMEOUT", "10"))

DEFAULT_FROM_EMAIL = os.environ.get("DJANGO_DEFAULT_FROM_EMAIL", "angelcaretx@gmail.com")
# Where new-trip-request notifications are sent for staff to review.
# Owner-confirmed 2026-11-03 (docs/business-decisions-log.md); separate
# from the public contact email on the website.
STAFF_NOTIFICATION_EMAIL = os.environ.get(
    "STAFF_NOTIFICATION_EMAIL", "angelcaretransit@hotmail.com"
)

# Absolute base URLs used to build real, clickable links inside HTML
# emails (e.g. "review this request" -> a specific /admin/ page).
# Templates never hard-code a domain -- see ADR 0015. Defaults are the
# actual current production values so this works out of the box; either
# can be overridden via env var without a code change if the domain
# ever moves.
#
# SITE_URL is the canonical address of this API/admin. Since 2026-10-16
# that's admin.angelcaretransit.com (a Vercel domain on the
# angelcare-api project, DNS A record at Namecheap); the old
# angelcare-api.vercel.app address keeps working via
# DJANGO_ALLOWED_HOSTS.
SITE_URL = os.environ.get(
    "DJANGO_SITE_URL",
    "http://localhost:8000" if DEBUG else "https://admin.angelcaretransit.com",
).rstrip("/")
# Always accept requests for SITE_URL's own host, so changing the
# canonical address is one setting, not two that must be kept in sync.
_site_host = urlparse(SITE_URL).hostname
if _site_host and _site_host not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_site_host)
WEBSITE_URL = os.environ.get(
    "DJANGO_WEBSITE_URL",
    "http://localhost:3000" if DEBUG else "https://www.angelcaretransit.com",
).rstrip("/")

# The website proxies /api/ to this app (ADR 0031), so its rider pages'
# requests arrive with the website's Origin. Trust it for CSRF, with
# and without "www.".
_website = urlparse(WEBSITE_URL)
_website_host = (_website.hostname or "").removeprefix("www.")
CSRF_TRUSTED_ORIGINS = [
    f"{_website.scheme}://{h}{f':{_website.port}' if _website.port else ''}"
    for h in (_website_host, f"www.{_website_host}")
    if _website_host
]

if EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend" and not DEBUG:
    if not (EMAIL_HOST and EMAIL_HOST_USER and EMAIL_HOST_PASSWORD):
        raise RuntimeError(
            "DJANGO_EMAIL_HOST, DJANGO_EMAIL_HOST_USER, and "
            "DJANGO_EMAIL_HOST_PASSWORD must be set to send real email "
            "in production (DJANGO_DEBUG is not enabled)."
        )


# --- Security (effective only when DEBUG is off) ---

if not DEBUG:
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    X_FRAME_OPTIONS = "DENY"


# --- Website bot protection (ADR 0033) ---
# Cloudflare Turnstile's secret key. Empty = the check is skipped (local
# development, tests); the emailed code is still required either way.
TURNSTILE_SECRET_KEY = os.environ.get("DJANGO_TURNSTILE_SECRET_KEY", "")

# Vercel Cron sends "Authorization: Bearer $CRON_SECRET" (ADR 0035);
# the daily job refuses to run without it.
CRON_SECRET = os.environ.get("CRON_SECRET", "")


# --- Online payment: Stripe Checkout (ADR 0050) ---
# Off unless everything is in place: a missing or unusable value never
# raises here, it just leaves payments off and the price email as it was.
# The names carry no DJANGO_ prefix because the Vercel project already
# holds STRIPE_SECRET_KEY under that name.

from billing import stripe_keys  # noqa: E402 - pure functions, no Django import

# The automated tests never hold a real key and never call Stripe: under
# `manage.py test` the values are dropped before anything can read them,
# and the payment tests run on the in-memory provider (billing/payments.py).
if len(sys.argv) > 1 and sys.argv[1] == "test":
    for _name in ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "STRIPE_ALLOW_TEST"):
        os.environ.pop(_name, None)

# A secret key (sk_...) or, better, a restricted key (rk_...) limited to
# Checkout Sessions: write.
STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "").strip()
# The webhook endpoint's signing secret (whsec_...). May hold two,
# separated by a comma, while a secret is being rolled.
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "").strip()
# A test-mode key (sk_test_/rk_test_) is refused when DEBUG is off unless
# this is on; while it is on the admin's payment pages say "Stripe TEST MODE".
STRIPE_ALLOW_TEST = env_bool("STRIPE_ALLOW_TEST", False)
# True only when the key AND the webhook secret are set and the key may be
# used here. Online payment also needs the administrator's switch
# (Billing > Payment settings), which starts off.
PAYMENTS_CONFIGURED = stripe_keys.configured(
    STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET, debug=DEBUG, allow_test=STRIPE_ALLOW_TEST
)
