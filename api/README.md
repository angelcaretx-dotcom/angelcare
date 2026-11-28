# AngelCare Transit — API

Backend for AngelCare Transit. Django + Django REST Framework +
PostgreSQL. Fully runnable and testable locally — no cloud account or
provider is required for development. See "Deployment" at the bottom
for production, which is a separate, later concern.

## Setup (local development)

1. Start a local PostgreSQL, matching what production uses (from the
   repo root, requires Docker):

   ```bash
   docker compose up -d
   ```

   No Docker available? The app also runs against SQLite with zero
   extra setup — see `.env.example`. Postgres is preferred so local
   behavior matches production, but it's not a hard requirement to
   start developing.

2. Set up the app:

   ```bash
   python -m venv .venv
   .venv/Scripts/activate        # Windows
   # source .venv/bin/activate   # macOS/Linux

   pip install -r requirements.txt
   cp .env.example .env
   # if using docker compose above, uncomment the DATABASE_URL line in .env
   # pointing at localhost:5432 (see .env.example for the exact value)

   python manage.py migrate
   python manage.py collectstatic --noinput   # required -- see note below
   python manage.py createsuperuser   # to access /admin/
   python manage.py bootstrap_totp <username>   # required -- see MFA note below
   python manage.py runserver
   ```

   **`collectstatic` is required even for local dev, not just
   production** (ADR 0016): the admin theme's logo is resolved via
   `django.templatetags.static.static()` directly in
   `config/settings.py` (not the `{% static %}` template tag), which
   always goes through `STORAGES["staticfiles"]` (WhiteNoise's
   manifest storage) regardless of `DJANGO_DEBUG` -- every `/admin/`
   page, including the login page, 500s without having run this at
   least once. Re-run it after adding or changing any static file.

API is served at `http://localhost:8000/`. Admin at `/admin/`.

**`/admin/` requires MFA (ADR 0014)**: a password alone isn't enough --
every staff account needs a confirmed TOTP device. `createsuperuser`
doesn't create one, so `bootstrap_totp` above is required before you
can actually log into `/admin/` locally; it prints a QR code (and the
raw `otpauth://` URL, if your terminal can't render the QR) to scan
into an authenticator app (Google Authenticator, Authy, 1Password,
etc.).

The frontend (`web/`) talks to this exact same API over HTTP
(`NEXT_PUBLIC_API_URL=http://localhost:8000` in `web/.env.local`) —
there is no separate mock/stub backend for local dev. The request path
is identical to production, only the URL differs.

## Scripts

- `python manage.py test transportation` — run tests
- `python manage.py check` — Django system checks
- `python manage.py makemigrations` / `migrate` — schema migrations
- `python manage.py bootstrap_totp <username> [--replace]` — enroll (or
  re-enroll) a staff account's MFA device from the command line. Since
  ADR 0024 this is only needed for the first superuser on a new
  deployment; everyone else is handled in the browser (see below)
- `python manage.py export_backup --output <dir>` /
  `verify_backup <zip>` / `restore_backup <zip>` — full backup archive
  (database + uploaded files) — see "Backups" below and
  `docs/decisions/0021-backup-export-and-restore.md`

## Structure

- `config/` — project settings, root URLconf
- `organization/` — single `Organization` record for AngelCare Transit
  itself (Phase 8), seeded from `docs/business-decisions-log.md`. Does
  not replace `web/`'s own static config — see
  `docs/decisions/0010-organization-domain.md`.
- `passengers/` — real passenger records (Phase 4): name, contact,
  emergency contact, mobility profile, status. See
  `docs/decisions/0006-passenger-domain.md` for scope.
- `drivers/`, `vehicles/` — driver and vehicle records (Phase 5). See
  `docs/decisions/0007-driver-vehicle-domains.md` for scope.
- `trips/` — actual scheduled trips (Phase 6): links a `TripRequest`
  (which must already be linked to a `Passenger`) to an assigned
  `Driver` + `Vehicle`. Blocks assignment if the driver/vehicle isn't
  Active or a license/registration/inspection is expired. Creating a
  Trip auto-updates the source `TripRequest`'s status to `scheduled`.
  See `docs/decisions/0008-trip-lifecycle-and-dispatch.md`.
- `documents/` — file attachments (Phase 7) for any model via Django's
  ContentType framework, with a pending/verified/rejected review
  workflow. Upload from the Driver/Vehicle admin page directly (an
  inline); verify/reject in the standalone Documents list. Local
  filesystem storage in dev; production uses Supabase Storage
  (`documents/storage.py`) — verified working end to end for real, see
  `docs/decisions/0009-document-domain.md` and
  `docs/decisions/0012-supabase-storage.md`.
- `transportation/` — trip request intake domain (Phase 1). Public,
  create-only API at `POST /api/v1/trip-requests/`. Staff review
  submissions via `/admin/`, and can optionally link a request to a
  `Passenger` there (autocomplete search) — never automatic.
- `notifications/` — email notifications (Phase 2). `NotificationService`
  + a swappable `EmailProvider` interface (Section 17 pattern) send a
  staff alert and a customer confirmation on every new trip request,
  and log every attempt to `NotificationLog` (visible in `/admin/`) so
  a silent delivery failure is never invisible. Every email is branded
  HTML (with a plain-text alternative) — see
  `docs/decisions/0015-branded-html-emails.md`. Adding a new
  notification type: add a `NotificationType` choice, a `.txt` +
  `.html` template pair under `templates/notifications/` (the `.html`
  extends `email_base.html`), and a `_send_to_...` method in
  `NotificationService`.
- `audit/` — general-purpose audit trail (Phase 3). `record_change()`
  is called from anywhere a sensitive change happens (currently:
  trip request status changes in `/admin/`) and logs actor, before/
  after, source, and timestamp to `AuditLog`. Entries are view-only in
  `/admin/` — not editable or deletable.
- `accounts/` — staff roles (Phase 3). Seeds `Dispatcher` (view/change
  trip requests) and `Administrator` (full access) as Django Groups
  with real permissions — see `docs/decisions/0005-rbac-and-audit-foundation.md`.
  `python manage.py createsuperuser` is for full admins only. For a
  scoped role: as an existing Administrator/superuser, create a regular
  `User` with `is_staff=True` via `/admin/auth/user/` and add them to
  the `Dispatcher` group. Also (Phase 9) enforces TOTP-based MFA on
  every staff account for `/admin/` access — see
  `docs/decisions/0014-staff-mfa.md`. New staff accounts: a superuser
  uses **My security → Add a staff member** (sidebar → Account), which
  prints a one-time handover sheet (temporary password + recovery
  codes); on first login the new person must choose their own password
  and add their authenticator app before anything else (ADR 0025); the same page has backup codes and phone replacement —
  see `docs/decisions/0024-mfa-recovery-and-self-service.md`. Only the
  very first superuser needs `manage.py bootstrap_totp <username>`.
  Also (Phase 11) hosts `AngelCareAdminSite`
  (`accounts/admin_site.py`) — combines django-unfold's admin theme
  with MFA into the actual `admin.site` instance, registered via
  `accounts/apps.py::AngelCareAdminConfig` — see
  `docs/decisions/0016-unfold-admin-theme.md`. Sidebar navigation and
  branding are configured in `config/settings.py`'s `UNFOLD` dict.
  The `/admin/` home page dashboard (Phase 18) is built in
  `accounts/dashboard.py` and rendered by `templates/admin/index.html`
  — see `docs/decisions/0023-admin-dashboard.md`.
- `backups/` — backup export / verify / restore commands (Phase 16),
  no models of its own — see "Backups" below and
  `docs/decisions/0021-backup-export-and-restore.md`.
- `healthz/` — unauthenticated health check endpoint

Domains beyond `transportation` (organization, passengers, drivers,
vehicles, dispatch, billing, claims, compliance, etc.) are not yet
built — see `../docs/architecture.md` for the planned phase order.

## Environment variables

See `.env.example`. Every environment-specific value (secrets, DB,
allowed hosts, CORS origins) comes from environment variables — nothing
provider-specific is hard-coded in application code. In production,
`DJANGO_SECRET_KEY` and `DATABASE_URL` are required (the app refuses to
start without them when `DJANGO_DEBUG` is off).

**Online payment (Stripe Checkout, ADR 0050).** Three variables, named
without the `DJANGO_` prefix because the Vercel project already holds
the first one under this name. All three are empty in `.env.example`,
and with any of the first two missing online payment is simply off:
nothing fails, and a price email has no pay link.

| Variable | What it is |
|---|---|
| `STRIPE_SECRET_KEY` | The key the server calls Stripe with. Best a restricted key (`rk_...`) limited to "Checkout Sessions: Write"; a secret key (`sk_...`) also works. Never the publishable key (`pk_...`), which this system does not use |
| `STRIPE_WEBHOOK_SECRET` | The signing secret (`whsec_...`) of the webhook endpoint registered in Stripe for `https://<the API's address>/api/v1/payments/stripe/webhook/` (trailing slash included). Two secrets separated by a comma are accepted while one is being replaced |
| `STRIPE_ALLOW_TEST` | `1` lets a test key (`sk_test_`, `rk_test_`) be used while `DJANGO_DEBUG` is off; the admin's payment pages then say "Stripe TEST MODE". Unset in normal running |

- Online payment is offered only when the first two are set **and** an
  Administrator has switched it on in the admin (Billing > Payment
  settings). `settings.PAYMENTS_CONFIGURED` is the first half of that.
- The webhook in Stripe listens to six events:
  `checkout.session.completed`,
  `checkout.session.async_payment_succeeded`,
  `checkout.session.async_payment_failed`, `checkout.session.expired`,
  `charge.refunded` and `charge.dispute.created`, with "Snapshot"
  payloads. The API version the code calls Stripe with is pinned in
  `billing/payments.py` (`STRIPE_VERSION`).
- Locally, with `DJANGO_DEBUG` on and no key, an in-memory provider
  stands in (`billing.payments.FakeProvider`), so once the switch is on
  the pay page can be opened without Stripe. Under `manage.py test` the three variables are
  dropped before anything reads them: the tests never hold a key and
  never reach the network, whatever is in `.env`.
- The code is in `billing/`: `payments.py` (the provider and "is it
  paid?"), `checkout.py` (starting a payment, recording what Stripe
  says, the daily check, the webhook's signature), `pay_views.py` (the
  pay page, the return page, the webhook) and `stripe_keys.py`.
- Going live is a checklist for the owner, in order, in
  `docs/decisions/0050-online-payment.md`. Migrate first
  (`billing.0006`, `notifications.0010`), then deploy.

## Deployment (production — not required for local development)

The admin is at **https://admin.angelcaretransit.com** (the bare address
redirects to `/admin/`; a custom
domain on the `angelcare-api` Vercel project, DNS `A admin 76.76.21.21`
at Namecheap, added 2026-10-16). `https://angelcare-api.vercel.app` still
works and is what `web/`'s `NEXT_PUBLIC_API_URL` points at. The canonical
address is `SITE_URL` in `config/settings.py`; its host is always allowed.

Deployed to **Vercel** (project `angelcare-api`, team `ACT`), running
via its Python serverless runtime (`wsgi_app.py`, `vercel.json`) —
database on **Supabase**, connected through its connection pooler
(required: Supabase's direct connection is IPv6-only, which Vercel's
runtime can't reach — see ADR 0011). Verified working end to end,
including a real trip request submitted through the live site and a
real admin login.

Vercel/Supabase is the current production choice, not an architectural
requirement — see
[`docs/decisions/0011-vercel-hosted-api.md`](../docs/decisions/0011-vercel-hosted-api.md)
for why (it replaced an earlier Fly.io attempt that hit repeated
account-verification friction), and what it would take to swap it for
a different host later (the app's env-var-driven config, unchanged
since ADR 0002, is what makes that swap possible without touching
application code).

**Known gaps in production** (see known-limitations.md): document
uploads don't work (no object storage backend configured yet — Vercel
has no persistent disk), and email sending uses the console backend
(no real SMTP credentials provided yet, so notifications log instead
of sending).

To deploy a change: push to `main` — both `angelcare` and
`angelcare-api` are on Vercel's GitHub integration and auto-deploy.
(`vercel deploy --prod --scope act-c1d1` from within `api/` or `web/`
looks like it should also work, but doesn't: each project's Root
Directory is set to its subfolder — required for the git-triggered
build to find the right `vercel.json`/`package.json` — and the CLI,
run from inside that same subfolder, uploads only that subfolder's
contents, so Vercel then fails looking for `api/api` or `web/web`.
To manually re-trigger a deploy of the current `main` without a new
commit, use `vercel redeploy <production-url-or-alias> --scope
act-c1d1` instead.) Environment variables are managed via `vercel env`
— see ADR 0011 for what's set. After a schema change, run
`manage.py migrate` against the production `DATABASE_URL` by hand;
there's no automatic migrate-on-deploy hook.

**`api/staticfiles/` is committed to git, not gitignored** (unusual
for a Django project, but required here): `vercel.json` uses the
legacy `builds`/`routes` format, which — confirmed the hard way,
2026-08-30 — makes Vercel silently ignore the project's Build Command
entirely, so nothing ever runs `collectstatic` at deploy time. Without
it, `STORAGES["staticfiles"]` (WhiteNoise's manifest storage, see the
collectstatic note above) has no manifest to serve from, and every
`/admin/` page 500s in production — `/healthz/` and the API endpoints
stayed up throughout, since they render no templates and touch no
static files, which is why this went unnoticed for a bit. Re-run
`python manage.py collectstatic --noinput` and commit the result
whenever a static file changes (a new admin/Unfold version, a new
logo, etc.) — if you forget, `/admin/` breaks again on the next
deploy.

After deploying ADR 0014 (staff MFA) for the first time, every existing
staff account needs `manage.py bootstrap_totp <username>` run once
against the production database before they can log into `/admin/`
again — the printed QR/URL contains a live secret, so hand it to the
account holder over a channel that isn't logged or persisted (not
email, not a ticket comment).

## Backups

See `docs/decisions/0021-backup-export-and-restore.md` for the design.
An archive contains passenger PII and password hashes: keep it
somewhere private, never in this (public) repo. `angelcare-backup-*.zip`
is gitignored as a safety net, not as a place to store backups.

**Export production** (from your own terminal; Vercel can't run
management commands). Use the production `DATABASE_URL` (pooler
string, ADR 0011) plus the `SUPABASE_STORAGE_*` variables so document
files are included:

```powershell
cd api
$env:DATABASE_URL = "<production pooler URL>"
$env:SUPABASE_STORAGE_URL = "<...>"; $env:SUPABASE_STORAGE_KEY = "<...>"
.venv\Scripts\python manage.py export_backup --output C:\path\outside\the\repo
.venv\Scripts\python manage.py verify_backup C:\path\outside\the\repo\angelcare-backup-<timestamp>.zip
```

**Restore drill** (proves the archive restores, into a throwaway local
database; never touches production). Open a **new** terminal so none
of the production variables above are set:

```powershell
cd api
# create an empty database, e.g. in psql: CREATE DATABASE angelcare_restore_drill;
$env:DATABASE_URL = "postgresql://angelcare:<local password>@localhost:5434/angelcare_restore_drill"
$env:DJANGO_MEDIA_ROOT = "C:\path\outside\the\repo\drill-media"
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py restore_backup C:\path\outside\the\repo\angelcare-backup-<timestamp>.zip
.venv\Scripts\python manage.py export_backup --output C:\path\outside\the\repo\drill
```

Then compare the two archives' `data.json` (row counts are printed by
`verify_backup` on each). Drop the drill database and media directory
afterwards; they hold real PII.

**Nightly encrypted backups** (ADR 0026) run automatically in GitHub
Actions (`.github/workflows/backup.yml`) and land in the private
`backups` bucket in Supabase Storage, kept for 30 days. To use one:
download the newest `angelcare-backup-...zip.enc` from the Supabase
dashboard (Storage → `backups`), then in **Git Bash** (it includes
OpenSSL):

```bash
openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000   -in angelcare-backup-<timestamp>.zip.enc -out angelcare-backup-<timestamp>.zip
# asks for the backup passphrase (password manager: "AngelCare backup passphrase")
```

Then `verify_backup` and the restore drill above on the decrypted
`.zip`. To run a backup right now: GitHub → Actions → "Nightly backup"
→ "Run workflow". To see why a run failed (its logs are public, so they
say nothing specific), run `export_backup` locally as above.

**Real disaster recovery** follows the same steps against the new
production database: `migrate`, then `restore_backup` (into an empty
database, so don't run `createsuperuser` first), then
`bootstrap_totp <username>` for one superuser, because MFA devices and
backup codes are not in backups. That superuser then issues recovery
codes to everyone else from My security.
