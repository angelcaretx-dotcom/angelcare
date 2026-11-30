# ADR 0050: Paying an emailed price online by card (Stripe Checkout)

- Status: Accepted
- Date: 2026-11-26
- Builds on: [ADR 0047](0047-emailed-quotes.md) (the price is emailed
  from the admin) and [ADR 0049](0049-local-mileage-and-itemised-quotes.md)
  (the price page and the itemised email). It builds what ADR 0049 listed
  under "Decided, not built yet".
- See also: [ADR 0051](0051-discounts.md) (a discount lowers the amount
  that is paid).

## Context

Until now a customer accepted an emailed price by calling or by sending
a website message. The owner wants the customer to be able to pay it by
card from the email.

**Owner decisions (2026-11-26):**

1. The price email carries a payment link. The customer pays by card
   through Stripe.
2. **A paid price is final, except waiting beyond what was paid for**,
   which is billed after the ride. Nothing is refunded when the wait was
   shorter.
3. **Refunds:** a full refund when the customer cancels at least 24
   hours before pickup, or when AngelCare cannot do the ride. No refund
   for a later cancellation or a no-show.
4. Paying accepts the price. The office then schedules the ride and
   confirms it. Paying does not by itself assign a driver.
5. For a facility booking the office decides who pays (ADR 0049). A pay
   link exists only on a price that was emailed, which already means
   "the customer pays".
6. Card only. The link works until the pickup time, and for 30 days at
   most.

Two facts shaped the design. On 2026-11-26 the site went down because
new code was live before its database migration. And this is the first
part of the system that moves money, so every doubtful case has to end
with "a person looks at it", never with money accepted or lost quietly.

## Decision

### Off unless everything is in place

Online payment is offered only when **all three** hold:

- the server has a Stripe key (`STRIPE_SECRET_KEY`) it may use;
- the server has the webhook signing secret (`STRIPE_WEBHOOK_SECRET`);
- an Administrator has ticked **"Offer online payment in price emails"**
  in Billing > Payment settings. It starts unticked.

Anything missing means off, including the payment tables themselves.
With payment off, the price email is exactly the email of ADR 0049 and
0051: no link, and "call or send a message to book". No page asks
Stripe anything.

A test key (`sk_test_`, `rk_test_`) is refused on the live server unless
`STRIPE_ALLOW_TEST` is on. While it is on, the admin's payment pages say
**"Stripe TEST MODE"**. A payment reported in the other mode than the
server's key (a test payment on a live server, or the reverse) is never
accepted.

Unticking the box in Payment settings switches online payment off at
once: new emails carry no link and the links already sent stop working.
A payment page a customer already has open at Stripe stays usable until
it closes (60 minutes at most), and a payment made on it is recorded as
usual.

### What the customer sees

1. **The price email** gains a "Pay online" part: a **"Pay securely
   online"** button, "This link works until your ride's pickup time.",
   the office's text on what paying means, the office's refund text,
   and, for a ride where the driver waits, the sentence about extra
   waiting. "Call or send a message to book" stays as the other way.
   The pickup time itself is never written in the email. A total under
   50 cents gets no link (Stripe's minimum for a card payment).
2. **The link** is `https://www.<domain>/pay/<token>`. The website only
   passes it on to the API's own address (a temporary redirect).
3. **Our own page comes first**, before Stripe: it shows the reference
   number, the total, what paying means and the refund rule, and one
   button, **"Continue to secure payment"**. Opening the page changes
   nothing and asks Stripe nothing, because mail scanners open links
   too. Only the button goes on.
4. **Stripe's page** takes the card. The card number is typed there and
   never reaches this system.
5. Afterwards the customer lands on the website: **"Thank you. We
   received your payment."** or **"No payment was taken."** Both pages
   say the same to everyone and show nothing about the booking.
6. The customer gets an email, **"We received your payment"**, with the
   reference, the amount paid, what happens next and the refund rule.
   Like every customer email it has no name, address, date, time or
   service level.

### The link is a bearer link

The token is the quote's id, signed by the server
(`django.core.signing`, its own salt). It proves one thing: "someone who
has this email". It is good for 30 days, and the page checks the rest
each time. A forged, damaged or old link gets one page for every case:
"This payment link can't be used. Please call us."

A specific reason is added only where it tells the holder of the email
about their own booking and nothing more: already paid; replaced by a
newer price; the pickup time has passed; the request was cancelled.

The button is refused unless **all** of these hold at that moment:
online payment is on; the price was delivered; it is the newest
delivered price of its request; the request is not cancelled or
declined; no payment already holds money for the request; the pickup
time has not passed; the total is at least 50 cents; and the linked
passenger has no Medicaid or broker payer. The same function decides
what the page shows and what the button does, so they always agree.

### One open payment page per price

Each press of the button is an **attempt**, numbered 1, 2, 3 per price.
An attempt is one Stripe Checkout Session and one row in
`billing.Payment`.

- While an attempt's page is open, every further press, from any
  browser, is sent to that same page. A new attempt starts only after
  the last one closed.
- Stripe is asked under the key `<quote id>-<attempt>`. Asking twice
  under the same key gives the same page back, so a retry after a
  timeout cannot open a second one.
- No database lock is held while Stripe is asked. The request row is
  locked, the attempt saved, the lock released; Stripe is asked; then
  the row is locked again and everything is checked once more. If the
  request was cancelled or repriced in between, the new page is closed
  and the customer sees the refusal.
- **A page closes after 60 minutes** if unpaid. The customer can press
  the button in the email again and gets a new one.
- **Before a new page is opened, Stripe is asked about the old ones.**
  Our own clock is not enough: the customer may have paid on the old
  page without the news reaching us (no webhook, and the return page
  never loaded). If Stripe says it was paid, the payment is recorded
  then and the customer sees "This price has already been paid", not a
  second page. If Stripe still shows the old page as open, it is closed
  at Stripe first. If Stripe cannot be asked, the customer sees "Online
  payment is not available right now" and no second page is opened.
  This covers two kinds of page: a page of this price whose hour has
  passed, and a page of the same request that was closed here without
  Stripe's word (a newer price, a cancellation, a decline), the newest
  five of them. Once Stripe has confirmed a page closed, its address is
  blanked in our table and it is never asked about again.
- **"Not found" from Stripe is believed only when it can be.** A page
  made with a test key is unknown to the real key (the go-live case),
  and is closed here. A real page asked about under a test key is also
  "not found", paid or not: that answer is never used to close it. The
  pay button says "not available" and the daily check leaves the page
  for a day when the real key is back.
- **A double click** sends two requests for the same page at the same
  moment. Stripe answers the second one "409, that key is in use" while
  it works on the first, and its documentation says to wait and ask
  again under the same key. The code does that (three short waits), so
  both clicks end on the same page. That answer never marks the attempt
  as failed.
- The customer is only ever sent to an address that starts with
  `https://checkout.stripe.com/`.

Open pages are closed, in our table at once and at Stripe as well as
that can be done, when: a newer price is delivered for the request; the
request becomes Cancelled or Declined (in the admin, or by the rider or
facility in their portal); or another payment for the request is
accepted. If Stripe cannot be reached at that moment, the page still
closes by itself within the hour, and a payment made on it meanwhile is
not accepted quietly: see "needs attention" below. Stripe is not asked
at that moment whether the page was paid. The next press of a pay
button for that request asks, and so does the daily check, for every
page marked closed this way, for the next 3 days.

### Stripe's own answer decides, never the webhook's word

One function, `checkout.apply_session`, is the only place a payment is
marked paid. It is given what **Stripe answered when asked about the
session**, never the contents of a message that arrived. Four paths end
there:

- **The webhook** (`POST /api/v1/payments/stripe/webhook/`). The
  signature is checked over the exact bytes received, before anything
  is read from them: HMAC-SHA256 of `"<t>.<body>"` with the endpoint's
  signing secret, any `v1` entry against any configured secret, five
  minutes of tolerance either way, `v0` and unknown entries ignored.
  Then the event's id is recorded so a repeat does nothing, the session
  is fetched from Stripe, and that answer is applied. It answers 200
  for everything recorded or deliberately ignored, 400 for a bad
  signature, and 503 only when Stripe could not be asked or the server
  does not have its Stripe values, so that Stripe sends the event
  again.
- **The return page** (`/pay/return/`), where Stripe sends the payer
  afterwards. The address alone proves nothing, so it also asks Stripe.
  If Stripe cannot be asked at that moment the payer sees "We are
  confirming your payment" instead of a false "received" or a false
  "no payment was taken".
- **The daily check** (the existing daily job). It asks Stripe again
  about every page of the last 3 days that is not recorded as paid, so
  a payment whose webhook never arrived is still recorded. That means
  every page still Open, and every page marked Expired or Failed here
  that Stripe has not yet confirmed closed. A page that really closed
  unpaid is asked about once and then left alone. The pages still Open
  are asked about first, at most 50 pages a run. A payment that cannot
  be recorded is counted and never stops the ones after it. It also
  sends any email a recorded payment still owes.
- **"Check with Stripe"**, a button on a payment's page in the admin.

A payment is accepted only when Stripe says it is paid **and** all of
this fits: a one-time payment; the amount is exactly what was asked; US
dollars; the same mode (live or test) as the server; Stripe's record
names this price; this is still the newest delivered price; the request
is not cancelled or declined; no other payment holds money for the
request; the rider has no Medicaid or broker payer.

The status changes in **one conditional update**, so two deliveries of
the same news change it once. Database first, emails after the change
is saved, each email once. An email that fails never turns a recorded
payment into an error; the daily check sends it later.

When a payment is accepted: an audit row (ids and amounts only), an
office email **"Price #… has been paid: schedule the ride"** (no amount,
a link to the request), and the customer's "We received your payment".

### "Needs attention": real money that does not fit

When Stripe says a payment is paid but one of the checks above fails,
the payment becomes **Needs attention**, with the reasons in plain
words on its page. The office gets an email **"A payment for #… needs
attention"**. It is real money and probably has to be refunded in
Stripe. Nothing else is done automatically.

After the cause is fixed (for example a request cancelled by mistake is
reopened), "Check with Stripe" on that payment accepts it if every check
now passes.

### Refunds and disputes: done in Stripe, recorded here

**This system never refunds.** A refund is made by a person in Stripe's
dashboard. Stripe then reports it (`charge.refunded`) and the system
records the amount refunded so far and the date on the payment, writes
an audit row, and emails the office. A dispute (`charge.dispute.created`)
is recorded the same way, with an email that says to answer it in Stripe
before its deadline.

**A refund reported before its payment was recorded is not lost.** The
payment's own report can be late while the refund's arrives. Stripe
copies the quote's id from the payment to the charge (its documentation:
a PaymentIntent's metadata is copied to the Charge it creates), so the
refund report names the price. When no recorded payment carries the
reported payment id, Stripe is asked about that price's pages first,
its answers are recorded the usual way, and then the refund is recorded
on the payment. The report only chooses which of our own pages to ask
about. If Stripe cannot be asked, the webhook answers 503 and remembers
nothing, so Stripe sends the report again. A dispute carries no quote
id, so this is done for refunds only (see `docs/known-limitations.md`).

A payment **refunded in full no longer counts as paid**. That is what
lets the office refund a ride and then email a different price.

Cancelling or declining a request that was paid **refunds nothing by
itself**. The admin says "This ride was paid online: a refund may be
due", the office email about a rider's cancellation gains that one line
(no amount), and the payment is listed on the dashboard until it is
refunded in full.

### A paid price is final

- Sending a different price for a request that holds a payment is
  refused: "This ride is already paid online. Refund it in Stripe first
  if the price has to change." There is no override.
- **Invoices repeat the paid price** (`pricing.price`, `_paid_lines`).
  For a trip whose booking was paid online the invoice lines are that
  price's own saved lines, not a fresh calculation. The miles typed on
  the trip, the hour it ran and a rate card changed since make no
  difference. The one-way or outbound trip gets the lines with no ride
  named or named "there"; the linked ride back gets the lines named
  "back" and the wait line. A discount is shared by the rule of
  ADR 0051.
- **The price itself says it covers a ride back.** A round-trip price
  can have no line that names a ride (fees charged once, the miles
  inside the card's included miles, no waiting charged). So the first
  saved line of every round-trip price carries `"round_trip": true`,
  and the ride back of such a booking is final too: it has nothing of
  its own to bill. It is never decided from the request as it is now,
  or a one-way request changed to a round trip after payment would get
  its ride back for free. A ride back added by hand to a paid one-way
  price is charged from the card as before.
- **Waiting is the one thing billed afterwards.** If the driver app
  recorded a longer wait than was paid for, the ride back's invoice
  adds one line, "Extra waiting time (N min beyond the M paid for)", at
  the wait rate that was paid, for the extra blocks. A shorter wait
  changes nothing. A wait that was not measured counts as the wait that
  was paid for.
- **The wait rules are kept with the price.** What "paid for" means is
  judged by the free minutes, the length of a block and the wait rate
  the price was sold on. A wait-and-return price saves them on its
  first line (`wait_free_minutes`, `wait_block_minutes`, `wait_rate`),
  also when the price has no wait line because the expected wait was
  inside the free minutes. A rate card edited after payment therefore
  changes nothing, in either direction. These are further keys inside
  the saved lines (JSON), like the discount's percentage and reason: no
  new column, and they are no part of an invoice's lines or of any
  email. Only a price saved before these keys existed falls back to the
  card as it is now.
- The first invoice of the booking says in its notes "Paid online $X on
  (date) (reference #…)". Invoices are still made as **Draft** and
  nothing is marked Paid automatically: the office marks them.
- **A no-show** on a paid ride is invoiced the no-show fee as before,
  and its note says the ride was paid online and to settle it by hand.
  Decision 3 says a no-show gets no refund.
- A price saved before ADR 0049 has no line kinds: for those the invoice
  is worked out the old way.

### Exactly what is sent to Stripe

For each attempt, and nothing else:

| Sent | Value |
|---|---|
| The amount | The total of the price, in cents, after any discount |
| The currency | `usd` |
| The quote's id | A random id, as `client_reference_id` and in the metadata of the session and of the payment |
| One product name | "Transportation booking, reference #XXXXXXXX", also used as the payment's description |
| Where to send the payer back | The return page on the API's address, and the website's "no payment was taken" page |
| When the page closes | 60 minutes after it was opened |
| "Card only" | `allowed_payment_method_types[0]=card` |

**Never sent:** the rider's name, any address, the date or time of the
ride, the service level, the miles, the breakdown, a discount or its
reason, the customer's email address or phone number. Stripe's page asks
the payer for their email itself. No promotion codes, no tax, no
shipping or phone collection, no saved cards.

The code makes this hard to get wrong: `create_session` has no argument
that could carry anything else, and it refuses a reference that is not
`#` and eight characters.

The calls are made with the `requests` library, with no Stripe library,
behind a small interface (`PaymentProvider`), as the email vendor is
(`notifications/providers/`). The API version is pinned in one constant,
`2026-11-18.endive`. Timeouts are 3 seconds to connect and 8 to read.
The tests and local development run on an in-memory provider and can
never reach Stripe; under `manage.py test` the Stripe settings are
dropped before anything reads them.

**Logs** hold the step, the kind of error, the HTTP status, and Stripe's
own request id and error code. Never a key, a token, a webhook's
contents, a reply from Stripe, an email address or anything about a
rider. That includes an email that could not be sent: the server log
gets the kind of email and the kind of error, and the address and the
mail server's own words are kept in the notification record, where
staff can read them. A send to a mail server that stops answering
fails after 10 seconds (`EMAIL_TIMEOUT`) and is tried again later.

### What is kept here: three new tables

- `billing.Payment`: one row per attempt. Stripe's two ids, the amount
  asked and the amount paid in cents, the status (Open, Paid, Expired,
  Failed, Needs attention), dates, the amount refunded, the dispute
  date, why it needs attention, and when each email went out. Nothing
  about the rider, and no card data.
- `billing.PaymentEvent`: the id and type of each webhook event already
  handled. Never its contents.
- `billing.PaymentTerms`: one row, the Payment settings: the switch and
  the two texts the customer reads ("what paying means" and the refund
  rule). They start as the owner's decisions 3 and 4 in plain words.
  Every change is in the audit log.

**No column was added to any existing table.** A quote "is paid" when
one of its payments is Paid and not refunded in full; a request is paid
when any of its quotes is.

### In the admin

- **Billing > Payments**: a read-only list and page for each payment.
  Search by reference number, filter by status. Nothing can be added,
  edited or deleted. The list has a "Real or test" column. **"Check
  with Stripe"** appears on every payment Stripe opened a page for that
  is not recorded as paid: Open, Expired, Failed or Needs attention.
- **Billing > Payment settings**: the switch and the two texts. The
  page says in one sentence whether online payment is on right now, and
  why not when it is off.
- **The request's page** and **Prices emailed** say "Paid online on
  (date)". The price page lists every attempt to pay the request and
  offers no new price while it is paid.
- **Dashboard**, shown once online payment is on or there is something
  to list:
  - **"Paid, waiting to be scheduled"**: requests that were paid and
    have no trip yet. For everyone who can see trip requests, so it
    shows **no amounts**.
  - **"Payments needing attention"**: payments that need attention, paid
    rides whose request was cancelled or declined, and disputed
    payments. Each stays until it is refunded in full. With amounts, so
    only for staff who may see payments.
- **Roles:** Administrators can see payments and change Payment
  settings. Dispatchers see neither, only the first dashboard list. In
  staff access (ADR 0030) the three new records come with the Billing
  area but are capped: nobody can be given "add", "change" or "delete"
  on a payment.
- **Trash (ADR 0046):** a request or an emailed price that has a
  payment, paid or not, cannot be deleted. Set the request Cancelled
  instead.
- **Office emails** about payments carry the reference and a link, never
  an amount or rider details.

### On the website

- `/pay/<token>` redirects to the API's pay page. Only a path shaped
  like a token is redirected; anything else under `/pay/` is the normal
  "not found" page.
- `/payment/received` and `/payment/cancelled`: two plain pages, not
  indexed and not in the sitemap. There is no page at `/payment`.
- `robots.txt` asks search engines to stay out of `/pay` and `/payment`.
- The Terms page has a "Cancellations and refunds" section (decisions 2
  and 3). It still says "Draft: pending legal review".
- How It Works, step 3: pay with the secure link in the email when it
  has one, or call or write. Still no prices.

### One change from the first design: the pay page's referrer rule

The design asked for `Referrer-Policy: no-referrer` on every answer of
the pay pages. On the page that holds the button this cannot work. From
a "no-referrer" page a browser sends the button's POST with
`Origin: null` (checked in Chrome and Edge on 2026-11-26), and Django's
CSRF check then refuses every press: no customer could pay. The page
with the button therefore says **`same-origin`**. Its address, which
holds the token, is still never sent to another site: not to Stripe and
not anywhere else. The return page keeps `no-referrer`. A test sends
the button's POST the way a browser does.

## What is not built

- **Refunding from the admin.** Refunds are made in Stripe's dashboard
  and recorded here.
- **Changing a paid price.** Refund it in Stripe, then send a new one.
- **Saved cards, customer accounts at Stripe, subscriptions, tips.**
- **Receipts** beyond our own "We received your payment" email. Stripe
  can send its own receipt if the owner switches that on in Stripe.
- **Charging extra waiting to the card.** The extra waiting is a line on
  the invoice; the office collects it the way it collects any invoice.
- **An automatic "your ride is confirmed" email.** The texts say the
  office schedules the ride and confirms it by email. The system does
  not send that email when a trip is scheduled: **a person in the office
  confirms with the customer**. The rider also sees "Confirmed" under
  My trips. If the office confirms by phone instead, reword "What paying
  means" in Payment settings.
- **A payment link for anything but an emailed price**: no paying an
  invoice online, no facility or contract payer, never a Medicaid or
  broker ride.
- **Payment methods other than cards.**
- **Marking invoices Paid automatically.**

## Release: new tables only, migrate first

- `billing.0006_payments` creates the three tables and nothing else.
  `notifications.0010_payment_notification_types` adds five names to
  the list of email types (no data changes).
- **Run the database update before the code goes live.** Because the
  release only adds tables, the old code keeps working after the update,
  so "update first, then merge" is safe in that order.
- The everyday pages (the dashboard, the request and price pages, the
  price email, invoicing) read the new tables through one helper,
  `payments.safe_read`, that answers "nothing" when a table is missing.
  That is a second guard, not a reason to change the order.
- After the merge, online payment is **off**. Nothing changes for
  customers until the last step of the checklist below.

## Go-live checklist (for the owner)

Do these **in order**. Each number is **one** action. After each one,
look for what "You should see" says. **If you see something else, stop
there and ask before doing anything more.** Stopping is always safe:
online payment stays off, or goes off again, and customers book by phone
as they do today.

Three rules for the whole list:

- **Do not reset or change the database password** at any point. If you
  do not have it, stop and ask.
- **Never pay with a real card to test.** Stripe's terms forbid it.
  Testing uses Stripe's test card, in a Stripe sandbox, where no money
  moves.
- A key or a signing secret is a password. Paste it only into Vercel.
  Never into an email, a chat, a document or this repository.

### Part 1. Put the new version live, with online payment off

1. **Run the database update.** Run `ops/migrate-production.ps1` from
   the folder that holds this version of the code (the branch of this
   release, before it is merged).
   *You should see:* the folder, branch and commit of this version; then
   a list with `billing.0006_payments` and
   `notifications.0010_payment_notification_types`; after you type
   `yes`, "Migrations applied." Yellow lines at the end about Vercel or
   GitHub need no action as long as the database password was not
   changed.
2. **Merge the pull request** for this release on GitHub.
   *You should see:* after about two minutes, the admin has two new
   entries under Billing: "Payments" and "Payment settings". Payment
   settings says "Online payment is OFF." The website's How It Works
   page mentions paying with the link in the email. A price email sent
   now is the same as before.

### Part 2. Connect a Stripe sandbox (no real money)

3. **In Stripe, open a sandbox.** Click the account name at the top
   left, choose "Sandboxes", and open one (create one if the list is
   empty).
   *You should see:* a banner that says you are in a sandbox.
4. **In the sandbox, create a restricted key.** Go to the API keys page,
   click "Create restricted key", name it "AngelCare website", leave
   every permission on "None" except **Checkout Sessions: Write**, and
   click "Create key".
   *You should see:* a key that starts with `rk_test_`. Copy it.
5. **In the sandbox, add the webhook.** Go to Webhooks, click "Create an
   event destination", and choose: "Your account"; payload "Snapshot";
   API version `2026-11-18.endive` (if it is not listed, the newest one
   offered); these six events and no others:
   `checkout.session.completed`,
   `checkout.session.async_payment_succeeded`,
   `checkout.session.async_payment_failed`, `checkout.session.expired`,
   `charge.refunded`, `charge.dispute.created`; destination "Webhook
   endpoint"; endpoint URL
   `https://admin.angelcaretransit.com/api/v1/payments/stripe/webhook/`
   (with the slash at the end).
   *You should see:* the new endpoint in the list, with a signing secret
   that starts with `whsec_` ("Reveal secret"). Copy it.
6. **In Vercel, set the key.** Open the project `angelcare-api`,
   Settings, Environment Variables. Open `STRIPE_SECRET_KEY`, which is
   already there, and replace its value with the `rk_test_` key, for
   Production. Save.
   *You should see:* `STRIPE_SECRET_KEY` in the list, updated just now.
7. **In Vercel, add the signing secret.** In the same place add a
   variable named `STRIPE_WEBHOOK_SECRET` with the `whsec_` value, for
   Production. Save.
   *You should see:* `STRIPE_WEBHOOK_SECRET` in the list.
8. **In Vercel, allow the test key.** Add a variable named
   `STRIPE_ALLOW_TEST` with the value `1`, for Production. Save.
   *You should see:* `STRIPE_ALLOW_TEST` in the list.
9. **In Vercel, redeploy `angelcare-api`.** Deployments, the newest
   Production deployment, the "…" menu, "Redeploy".
   *You should see:* after about a minute, Billing > Payment settings in
   the admin shows a yellow notice "Stripe TEST MODE" and says "Online
   payment is OFF. Price emails ask the customer to call or send a
   message to book."

### Part 3. Make one test payment

Do steps 10 to 17 in one sitting, at a quiet time. **Between step 10
and step 16, do not email a price to a real customer**: its pay link
would lead to a page that only takes the test card.

10. **Switch online payment on.** In Billing > Payment settings tick
    "Offer online payment in price emails" and save.
    *You should see:* "Online payment is ON. Price emails carry a
    payment link." The "Stripe TEST MODE" notice is still there.
11. **Book a test ride for yourself** on the website, with your own
    email address and a pickup date a few days ahead.
    *You should see:* the usual confirmation email, and the request in
    the admin.
12. **Email its price to yourself** from the admin, the usual way.
    *You should see:* the price email, now with a "Pay securely online"
    button, the refund rule and what paying means.
13. **Pay it with Stripe's test card.** Press the button in the email,
    then "Continue to secure payment". On Stripe's page type card number
    `4242 4242 4242 4242`, any date in the future, any three digits, any
    name and ZIP code, and pay.
    *You should see:* the website page "Thank you. We received your
    payment." Within a minute, two emails: the office gets "Price #… has
    been paid: schedule the ride" and you get "We received your
    payment". In the admin, the dashboard lists the request under "Paid,
    waiting to be scheduled", and Billing > Payments shows the payment
    as Paid, "Stripe TEST payment (no real money)".
    If the page says "Online payment is not available right now" instead
    of going to Stripe: stop and ask. Nothing was charged.
14. **In the Stripe sandbox, open the webhook and its "Event deliveries"
    tab.**
    *You should see:* `checkout.session.completed` marked as delivered,
    with status 200. If it shows 400 or 503 instead, stop and ask: a 400
    means the signing secret in Vercel is not this endpoint's, and a 503
    means the server does not have the two values yet (step 9).
15. **In the Stripe sandbox, refund that payment in full.** Open the
    payment under Payments (or Transactions) and click "Refund".
    *You should see:* within a minute the office gets "A refund was
    recorded for #…", and the payment's page in the admin shows the
    amount under "Refunded".
16. **Switch online payment off again.** In Billing > Payment settings
    untick the box and save.
    *You should see:* "Online payment is OFF."
17. **Cancel the test request.** Open the test request in the admin, set
    its status to Cancelled and save. (It cannot be deleted, because it
    has a payment: that is on purpose.)
    *You should see:* the request with status Cancelled, and no yellow
    message about a refund, because the test payment was refunded in
    full in step 15. If it says "This ride was paid online: a refund
    may be due", stop and ask.

### Part 4. Switch to real payments

18. **In Stripe, leave the sandbox** and return to your live account
    (the account name at the top left, then the account itself).
    *You should see:* no sandbox banner.
19. **In the live account, create the restricted key**, exactly as in
    step 4.
    *You should see:* a key that starts with `rk_live_`. Copy it now:
    Stripe shows it only once.
20. **In the live account, add the webhook**, exactly as in step 5.
    *You should see:* the endpoint in the list, with its own `whsec_`
    signing secret. It is a different one from the sandbox's. Copy it.
21. **In Vercel, replace the key.** Open `STRIPE_SECRET_KEY` and replace
    its value with the `rk_live_` key. Save.
    *You should see:* the variable updated just now.
22. **In Vercel, replace the signing secret.** Open
    `STRIPE_WEBHOOK_SECRET` and replace its value with the live
    endpoint's `whsec_` value. Save.
    *You should see:* the variable updated just now.
23. **In Vercel, delete `STRIPE_ALLOW_TEST`.**
    *You should see:* it is no longer in the list.
24. **In Vercel, redeploy `angelcare-api`**, as in step 9.
    *You should see:* after about a minute, Billing > Payment settings
    shows **no** "Stripe TEST MODE" notice and says "Online payment is
    OFF. Price emails ask the customer to call or send a message to
    book." If it still says TEST MODE, or says "Stripe is not set up on
    the server yet", stop and ask.
25. **Switch online payment on.** In Billing > Payment settings, read
    the two texts customers will see, tick "Offer online payment in
    price emails", and save.
    *You should see:* "Online payment is ON. Price emails carry a
    payment link." From now on a price email carries the pay button.
26. **After the first real customer pays, open the live webhook's "Event
    deliveries" tab in Stripe.**
    *You should see:* `checkout.session.completed` delivered with status
    200, the payment as Paid, "Real payment", in Billing > Payments, and
    the request under "Paid, waiting to be scheduled".

**To stop taking payments at any time:** untick the box in Billing >
Payment settings. That is one click and needs nothing else.

## Consequences

- **A person refunds.** Nothing is refunded automatically, including
  when a paid ride is cancelled a week ahead. The dashboard list
  "Payments needing attention" is where those rides wait, and the Office
  guide says what to do.
- **A person confirms the ride.** See "What is not built".
- **The two texts in Payment settings are the office's own words.** The
  Terms page states the same refund rule in fixed text. If the rule
  changes, both have to be changed.
- **The link is as private as the email.** Anyone the email is forwarded
  to can open the page, see the reference and the total, and pay. They
  cannot see anything else, and paying is all the link can do.
- **The page before payment is on the API's address**, not on the
  website's: the customer sees that address in the browser for one
  page. The website's redirect goes wherever `NEXT_PUBLIC_API_URL`
  points.
- **Stripe is a new outside service.** It receives an amount, a random
  id and a reference number, and from the payer directly their card and
  email address. No business associate agreement is in place with
  Stripe, and none is needed for what the system sends, as long as
  nothing about a rider is ever added to it. `docs/hipaa.md` records
  this.
- **Stripe's fee** comes out of each payment. The system records what
  the customer paid, not what reached the bank account.
- **A payment that arrives late is not lost and not accepted quietly.**
  For example a customer pays on a page opened just before the price was
  replaced: the money is real, the payment needs attention, and the
  office decides.
- **If the webhook is down**, payments are still recorded by the return
  page and by the daily check. Refunds and disputes are only reported
  by the webhook, so they would be recorded late, when Stripe retries
  (for up to three days).
- **The restricted key's permission ("Checkout Sessions: Write") was not
  tried against the real service** before release: the sandbox check
  during development used an unrestricted test key. Step 13 is where it
  is tried. If Stripe refuses the key, its request log in Stripe names
  the missing permission.
- The 30-day life of a link, the 60 minutes of a page, the 3 days of the
  daily check and the 50-cent minimum are constants in
  `billing/payments.py` and `billing/checkout.py`.
