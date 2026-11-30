# Known Limitations

Tracked honestly so nothing here is discovered by surprise later.

- **RBAC covers two roles only.** `Dispatcher` and `Administrator`
  (see ADR 0005) are the only staff roles that exist — grounded in
  what's actually needed today (reviewing trip requests), not
  speculative job titles. There is still no customer login and no
  driver-facing app; only staff `/admin/` access is role-gated. Staff
  are added through "Add a staff member" (ADR 0025), but changing a
  role or deactivating someone is still done in the plain Staff Users
  admin, and new accounts can't be invited by email.
- **Audit trail covers status changes only.** `AuditLog` (ADR 0005) is
  general-purpose and ready for other domains, but only `TripRequest`
  and `Passenger` status changes are wired into it so far — other
  edits (e.g. changing a phone number) aren't yet logged.
- **Passenger domain is intentionally minimal** (ADR 0006): no
  authorized representatives, no facility/document relationships, no
  field-level edit history beyond status. Trip requests are never
  auto-linked to a passenger — staff link them manually in `/admin/`.
  `payer` was added in ADR 0017.
- **Driver/Vehicle domains are intentionally minimal** (ADR 0007): no
  insurance, background checks, training/certification records,
  maintenance/mileage history, or incident tracking.
- **Payer domain is structural only** (ADR 0017): generic
  name/type/contact/status fields and an optional link from
  `Passenger`, so records can note a funding source. No rate
  schedules, contract terms, authorization/eligibility verification,
  EDI/billing-vendor integration, or claims — none of that is grounded
  in a confirmed AngelCare relationship yet (real payer/broker
  relationships remain explicitly UNKNOWN, see
  `docs/business-decisions-log.md`).
- **Billing domain is structural only** (ADR 0018): `Invoice` records
  a completed `Trip`'s bill (staff-entered `amount`, status, optional
  `Payer`), but is never auto-created from a completed trip and has no
  rate schedule to calculate `amount` from, no EDI/billing-vendor
  integration, no payment processing (only that payment happened, not
  how), and no PDF/emailing. `Dispatcher` has no access at all
  (Administrator only) — billing is financial, not dispatch work.
- **Claims domain is structural only** (ADR 0019): `Claim` records
  that an `Invoice` was submitted to a `Payer` (required), with
  staff-entered amounts/status/dates. Never auto-created from an
  invoice. No EDI (837/835), clearinghouse integration, automatic
  status polling, appeals workflow, or remittance-advice parsing.
  Same Administrator-only RBAC as Billing.
- **Compliance domain is structural only** (ADR 0020):
  `ComplianceRecord` is a generic license/permit/insurance/
  certification/registration record (name, generic type, issuing
  authority, reference number, dates, status) with a `Document`
  attached for evidence. No real AngelCare license/policy/EIN data is
  in it (REQUIRES OFFICIAL SOURCE), no automatic expiration-based
  blocking of anything, and no regulatory-body integration or renewal
  reminders.
- **Trip status is intentionally coarse** (ADR 0008): `SCHEDULED ->
  IN_PROGRESS -> COMPLETED` (+ `CANCELLED`/`NO_SHOW`), not the project
  directive's full example machine (`ARRIVED`, `PASSENGER_ONBOARD`,
  etc.) — those assume a driver-facing app reporting real-time status,
  which doesn't exist. Credential-expiration blocking IS enforced now
  (Driver license, Vehicle registration/inspection) since assignment
  is now a real feature.
- **No recurring trips.** Each `Trip` is one-to-one with one
  `TripRequest`; recurring transportation (Section 4) needs its own
  request/trip pair per occurrence for now.
- **Document uploads now work in production** (ADR 0012): Supabase
  Storage, via its own Storage REST API (not the S3-compatible
  endpoint — those access keys weren't readily locatable in the
  dashboard). Verified end to end for real: a real browser uploading
  through the production admin, confirmed to actually land in the
  Supabase bucket, with a working signed-URL link back to it. Local
  dev still uses plain filesystem storage (ADR 0004). No
  version-chaining still — re-uploading creates a new `Document` row,
  but there's no explicit link to what it replaced.
- **Backups live with the same provider** (ADR 0021, 0026). A nightly
  GitHub Actions job exports, encrypts (AES-256, passphrase held by the
  owner), verifies, and stores backups in a private Supabase bucket for
  30 days. A copy outside Supabase doesn't exist, so losing the
  Supabase account itself would lose the backups too. Failure alerts
  are GitHub's emails only, and there's no "last backup" indicator in
  the admin. Losing the passphrase makes every backup unreadable. Staff
  MFA secrets and backup codes are deliberately excluded, so after a
  restore one superuser re-runs `bootstrap_totp`. Supabase's own
  platform backups (plan, retention, point-in-time recovery) have never
  been checked or recorded.
- **No physical business address published**, per the owner's choice —
  revisit if that changes.
- **Privacy Policy and Terms of Use pages are drafts**, explicitly
  labeled "pending legal review" on the pages themselves. They describe
  actual data handling but are not attorney-reviewed. The Terms page
  now states the cancellation and refund rule for a ride paid online
  (ADR 0050); it contains no prices and no service-level terms. The
  Privacy page does not yet mention that card payments are taken by
  Stripe.
- **A new kind of service or a named extra fee can't be added from the
  rate card** (ADR 0048): administrators edit the booking fee, loading
  fee, per-mile rate and wait rate of the three existing services.
- **A quoted price is accepted by paying online, or by phone or website
  message** (ADR 0047, 0049, 0050). The pay link is in the price email
  only while online payment is switched on (Billing > Payment settings)
  and the server has its two Stripe values; until then nothing changes.
  There is no "accept without paying" link.
- **Refunds are made by hand, in Stripe** (ADR 0050). The system never
  refunds. A paid ride that is cancelled or declined is listed on the
  dashboard under "Payments needing attention" until a person refunds
  it in full in Stripe. A paid ride cancelled too late for a refund
  stays on that list: there is no way to mark it "no refund due".
  A partial refund is recorded but does not take a payment off the list.
- **Nobody is emailed "your ride is confirmed" automatically** (ADR
  0050). The texts a paying customer reads say the office schedules the
  ride and confirms it by email. Scheduling the trip sends no email: a
  person in the office has to tell the customer. The rider's "My trips"
  shows Confirmed. The wording can be changed in Payment settings.
- **The refund rule is written in two places** (ADR 0050): the text in
  Payment settings (shown in the email, on the page before payment and
  in the "payment received" email) and the fixed text on the website's
  Terms page. Changing one does not change the other.
- **A paid price can't be changed** (ADR 0050). Refund it in Stripe,
  then send a new price. Extra waiting beyond what was paid for is a
  line on the invoice; it is not charged to the card.
- **The ride back of a paid round trip can have nothing to bill** (ADR
  0050). When the paid price has no line for the ride back (fees
  charged once, miles inside the card's included miles, no extra
  waiting), "Create invoices" lists that trip as "Nothing to bill" and
  makes one invoice for the booking. That is correct: the whole price
  is on the first trip's invoice.
- **A price paid online keeps the wait rules it was sold on; a price
  that was only emailed does not** (ADR 0049, 0050). Editing a rate
  card in place changes nothing for a ride that was paid online. For a
  price that was emailed but not paid online, the invoice is still
  worked out from that price's card as it is on the day of invoicing:
  add a new card with a later start date instead of editing one that
  has prices out.
- **The pay link is as private as the email it is in** (ADR 0050).
  Whoever has it can see the reference and the total and can pay. It
  works until the pickup time, 30 days at most. A payment page at Stripe
  closes after 60 minutes; the customer presses the link again.
- **The page before payment is shown on the API's address**, not on
  the website's (ADR 0050): the website redirects the pay link to
  wherever `NEXT_PUBLIC_API_URL` points.
- **Online payment was tested against Stripe's sandbox only in part**
  (ADR 0050). Creating, reading and closing a payment page were tried
  with a test key during development. The webhook, a real browser's
  whole journey, and a restricted key limited to "Checkout Sessions:
  Write" were not: the go-live checklist's test payment is where they
  are first tried. Stripe's terms forbid testing with a real card.
- **If Stripe's reports (the webhook) stop arriving**, payments are
  still recorded by the page the payer returns to and by the daily
  check. Refunds and disputes are only reported by the webhook, so they
  would show late or, after Stripe stops retrying (three days), not at
  all until someone looks in Stripe.
- **A page closed for a newer price or a cancellation is not asked
  about at that moment** (ADR 0050). If the customer had paid on it
  and the news was lost, the payment comes to light at the next press
  of a pay button for that request (which is then refused instead of
  charging twice), at the next daily check (for pages up to 3 days
  old), or at once when an Administrator presses "Check with Stripe"
  on that payment. "Check with Stripe" asks about the payment only: it
  does not read refunds. The pay button asks about the newest five
  such pages of a request; a request with more than five unsettled
  closed pages at once relies on the daily check for the rest.
- **Never put a test key, or another Stripe account's key, on the
  server while real payment pages from the last 3 days are unsettled**
  (ADR 0050). Under a test key a real page is left alone (the pay
  button says "not available" until the real key is back). Under
  another account's real key Stripe answers "not found" and the page
  is closed here, so a payment made on it would only be seen in
  Stripe.
- **A full refund reported before its payment was recorded still sends
  "We received your payment"** (ADR 0050). The payment is recorded
  first, with its two emails, and then the refund, with the office's
  refund email. This needs the payment's own report to have been lost
  and the refund made in Stripe before the daily check.
- **A dispute reported before its payment was recorded is not
  recorded** (ADR 0050). A refund in that order is handled (Stripe is
  asked about the payment first), but a dispute report does not name
  the price, so it is remembered as handled without a payment to put it
  on. Disputes arrive days after a payment, and by then the daily check
  has recorded it, so this needs the webhook to have been failing for
  days.
- **If Stripe answers a new payment page with a server error (500), the
  pay button says "not available" for up to about 25 minutes** (ADR
  0050). Stripe repeats that answer for the same attempt, and its
  documentation says not to start a new attempt until the first one's
  outcome is known. A new attempt starts by itself once the first is
  too old to finish. The customer can call meanwhile.
- **A request or price that has a payment can never be deleted** (ADR
  0046, 0050), including a test payment made while setting up. Set the
  request Cancelled.
- **The system records what the customer paid, not what reached the
  bank**: Stripe's fee and payouts are only in Stripe.
- **The miles on the price page are an estimate, not the driving
  distance** (ADR 0049). They come from the centre points of the two
  ZIP codes with one factor for every road, so they can be several
  miles off (too high on a direct freeway route). Staff confirm the
  miles on a map before sending; the system records that they said so
  and cannot check it. No estimate for an address without a ZIP code, a
  ZIP outside Texas or used only for PO boxes, or two addresses in the
  same ZIP code. There is no maps provider: exact automatic miles need
  one that signs a BAA.
- **A wait-and-return price opens with no waiting time in it** (ADR
  0049): a request doesn't say how long the wait will be, so staff type
  the expected minutes before sending.
- **A request not yet linked to a passenger has no known payer** (ADR
  0049). The system refuses to email a price to a rider linked to a
  Medicaid or broker payer; for an unlinked request, and for a facility
  booking, the only guard is the administrator's "the customer pays"
  confirmation.
- **The price email's amounts can hint at the service level** (ADR
  0049): rates are per service, so the fee lines differ between
  services even though the email never names one. Accepted by the owner
  (2026-11-26).
- **A discount lowers a driver's percent-of-charge pay for that ride**
  (ADR 0051). That pay is a share of what the trip is billed, and a
  discounted trip is billed less. The profit report shows the
  discounted charge too, with no separate figure for the discount. The
  owner may want driver pay worked out on the price before the discount
  later.
- **A discount is fixed when the price is emailed** (ADR 0051). It
  cannot be edited afterwards: send a new price. There are no promotion
  codes and no automatic discounts. The reason is free text that only
  Administrators see; nothing stops staff typing something private in
  it, so the guide says not to.
- **A round trip's discount is split by a fixed rule** (ADR 0051): the
  first trip's invoice takes it up to that trip's part of the price, the
  ride back's invoice takes the rest. A trip whose whole charge is
  covered gets no invoice and stays listed under "could not be billed",
  with the reason.
- **No rate schedule or EDI.** Structural Payer (ADR 0017), Billing
  (ADR 0018), and Claims (ADR 0019) domains exist, but rate schedules and
  EDI/clearinghouse/billing-vendor integration don't. Payment
  processing exists only for an emailed private-pay price (ADR 0050):
  an invoice can't be paid online, and no invoice is marked Paid
  automatically.
- **Notifications are email-only, no retry.** A new trip request emails
  staff and the customer once; if the send fails it's logged to
  `NotificationLog` (visible in `/admin/`) but not automatically
  retried. SMS/push are not implemented — the `EmailProvider` interface
  (`notifications/providers/`) is designed so adding them later doesn't
  require touching `NotificationService`'s callers. Emails are now
  branded HTML (ADR 0015) with a plain-text alternative, not plain text
  only.
- **`api/` is deployed to production** (ADR 0011): Vercel project
  `angelcare-api` (team `ACT`), database on Supabase via its
  connection pooler. Verified working end to end for real, including a
  real browser submitting the live trip request form on
  angelcaretransit.com and a real admin login.
- **Production email is configured (Resend SMTP) but not yet fully
  active.** `DJANGO_EMAIL_BACKEND` points at Resend's SMTP relay with a
  real API key, sending from `notifications@angelcaretransit.com`, but
  that domain is still finishing DNS verification on Resend's side as
  of 2026-08-26 — real sends currently fail with "domain is not
  verified" until that completes (no code/config change needed once it
  does; it'll just start working). New trip requests are still saved
  correctly either way — only the notification email is affected.
- **`web/` is deployed** to Vercel (`angelcare` project, team `ACT`),
  `angelcaretransit.com` DNS points at it, and `NEXT_PUBLIC_API_URL`
  points at the production API above.
- **CI (ADR 0013) runs tests on every push but doesn't block deploys.**
  Both Vercel projects deploy to production automatically on every push
  to `main` (Vercel's GitHub integration), in parallel with CI rather
  than after it: a failing test means a red X in GitHub, not a stopped
  deploy. Real gating needs branch protection plus a pull-request-based
  workflow, which this repo doesn't use yet (direct pushes to `main`).
  `vercel deploy` from inside `api/` or `web/` fails (see
  `api/README.md`); use `vercel redeploy <url>` to rebuild manually,
  e.g. after changing an environment variable.
- **web/ tests have no real browser** (ADR 0022). Component tests cover
  the trip request form and API client, and built-HTML checks cover
  every page's structure, links, sitemap, and contact details. But
  nothing runs the site in an actual browser (no Playwright), so
  layout, responsiveness, and client-side hydration aren't tested, and
  there's no automated accessibility audit beyond h1 and alt text.
- **The admin dashboard (ADR 0023) is counts and lists only.** The
  `/admin/` home page shows what needs attention today (new requests,
  today's and upcoming trips, pending documents, failed emails,
  expiring credentials, and for Administrators unpaid invoices and
  claims), filtered by each user's permissions. There are no charts or
  trends yet, and "today" is Central time (`OPERATIONS_TIME_ZONE`), so
  the far-west Texas Mountain-time strip would be an hour off. (The old
  `django-unfold` `0.96.0` pin was lifted on 2026-10-14 with the move
  to Django 5.2 LTS; every admin page is render-tested by
  `accounts.tests.AdminPagesSmokeTests`.)
- **`api/staticfiles/` is committed to git**, not gitignored (see ADR
  0016's postscript and `api/README.md`): `vercel.json`'s legacy
  `builds` format means Vercel never runs `collectstatic` at deploy
  time, so the collected/manifested files have to ship with the code
  instead. Forgetting to re-run `collectstatic` and commit the result
  after a static file changes will 500 every `/admin/` page again.
- **Staff MFA recovery has limits** (ADR 0024). Staff manage their own
  backup codes and authenticator apps on the My security page, and a
  superuser can issue recovery codes for a locked-out colleague. But
  a superuser who loses their phone *and* their backup codes, with no
  other superuser to help, still needs someone with server access to
  run `manage.py bootstrap_totp --replace`. The same goes for the very
  first superuser on a new deployment. Only TOTP apps and backup codes
  are supported (no passkeys, no SMS codes), and backup codes aren't
  mandatory: the dashboard nudges, it doesn't block.
- **The committed static manifest has some Windows-style paths.**
  `api/staticfiles/staticfiles.json` is regenerated on a Windows
  machine, so about 50 entries (images, fonts, license files; no CSS or
  JS) use `\` separators. Browsers treat `\` as `/` in URLs, so
  everything loads (checked on the live login page, 2026-10-16), but
  the next `collectstatic` should ideally run on Linux, or in CI.
