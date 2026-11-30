import logging

from django.conf import settings
from django.template.loader import render_to_string

from .models import NotificationLog, NotificationStatus, NotificationType
from .providers.base import EmailProvider
from .providers.email import DjangoEmailProvider

logger = logging.getLogger(__name__)


class NotificationService:
    """
    Entry point for triggering notifications. Domain apps (e.g.
    transportation) call this; they never touch an EmailProvider or
    vendor SDK directly. A failure here is logged to NotificationLog
    and to the application log -- it must NEVER raise back into the
    caller, because a notification is a side effect of a business
    event, not the event itself. The underlying business record (e.g.
    the TripRequest) is already safely saved by the time this runs.

    Every email is rendered as a branded HTML template (see
    notifications/templates/notifications/email_base.html and ADR
    0015) with a plain-text alternative always sent alongside it --
    the .txt template is not a legacy leftover, it's the accessible/
    deliverability-friendly fallback every professional transactional
    email should still carry.
    """

    def __init__(self, email_provider: EmailProvider | None = None):
        self.email_provider = email_provider or DjangoEmailProvider()

    def notify_new_trip_request(self, trip_request) -> None:
        self._send_to_staff(trip_request)
        self._send_to_customer(trip_request)

    def _send_to_staff(self, trip_request) -> None:
        # No rider details in the staff alert (ADR 0027): the email
        # passes through mail providers and inboxes we have no BAA
        # with. Staff open the request in the admin, which logs the view.
        # The price button (ADR 0049) is a link to the price page, never an
        # amount: that page asks for a login and is for Administrators.
        subject = f"New trip request {self._reference(trip_request)} — log in to view"
        rows = self._staff_rows(trip_request)
        context = {
            "trip_request": trip_request,
            "rows": rows,
            "admin_url": f"{settings.SITE_URL}/admin/transportation/triprequest/{trip_request.id}/change/",
            "quote_url": f"{settings.SITE_URL}/admin/billing/quote/send/{trip_request.id}/",
            "website_url": settings.WEBSITE_URL,
        }
        self._send(
            notification_type=NotificationType.NEW_TRIP_REQUEST_STAFF,
            to=settings.STAFF_NOTIFICATION_EMAIL,
            subject=subject,
            body_text=render_to_string("notifications/staff_new_trip_request.txt", context),
            body_html=render_to_string("notifications/staff_new_trip_request.html", context),
            related=trip_request,
        )

    def _send_to_customer(self, trip_request) -> None:
        subject = "We received your transportation request — AngelCare Transit"
        rows = self._customer_rows(trip_request)
        context = {
            "trip_request": trip_request,
            "rows": rows,
            "website_url": settings.WEBSITE_URL,
        }
        self._send(
            notification_type=NotificationType.NEW_TRIP_REQUEST_CUSTOMER,
            to=trip_request.email,
            subject=subject,
            body_text=render_to_string("notifications/customer_trip_request_confirmation.txt", context),
            body_html=render_to_string("notifications/customer_trip_request_confirmation.html", context),
            related=trip_request,
        )

    def send_quote(self, quote, *, covers: str, rows=(), how_it_works: str = "", wait_note: str = "",
                   no_wait_note: str = "", pay: dict | None = None) -> bool:
        """
        The price for a requested ride (ADR 0047), with each part listed
        (ADR 0049): `rows` is the breakdown, already worded for the
        customer by billing. Like the confirmation, it repeats no name,
        address, date or pickup time (ADR 0027), and it never names the
        service level. The subject and the preview line carry no amount
        and no miles. True if the email went out.

        `pay` (ADR 0050) is given only while online payment is on: the
        pay link and the office's texts about paying and refunds. Without
        it the email is exactly what it was before online payment existed.
        """
        trip_request = quote.trip_request
        reference = self._reference(trip_request)
        rows = list(rows)
        context = {
            "reference": reference,
            "rows": rows,
            # The same rows for the HTML email, with a real multiplication sign: "24.8 × $2.00".
            "rows_html": [(label.replace(" x ", " × "), value) for label, value in rows],
            "total": f"${quote.amount:,.2f}",
            "covers": covers,
            "how_it_works": how_it_works,
            "wait_note": wait_note,
            "no_wait_note": no_wait_note,
            "contact_url": f"{settings.WEBSITE_URL}/contact",
            "website_url": settings.WEBSITE_URL,
        }
        if pay:
            context["pay"] = pay
        return self._send(
            notification_type=NotificationType.CUSTOMER_QUOTE,
            to=quote.sent_to,
            subject=f"Your price for ride {reference} — AngelCare Transit",
            body_text=render_to_string("notifications/customer_quote.txt", context),
            body_html=render_to_string("notifications/customer_quote.html", context),
            related=trip_request,
        )

    @staticmethod
    def _reference(trip_request) -> str:
        return f"#{str(trip_request.id)[:8].upper()}"

    # --- Online payment (ADR 0050). Office emails: a reference and a link, never an
    # amount or anything about the rider. The customer's email: the reference, the
    # amount they paid and the office's texts. ---

    def _payment_alert(self, notification_type, trip_request, *, subject, heading, message, admin_url,
                       button) -> bool:
        context = {
            "heading": heading,
            "message": message,
            "rows": [("Reference", self._reference(trip_request))],
            "admin_url": admin_url,
            "button": button,
            "website_url": settings.WEBSITE_URL,
        }
        return self._send(
            notification_type=notification_type,
            to=settings.STAFF_NOTIFICATION_EMAIL,
            subject=subject,
            body_text=render_to_string("notifications/staff_payment_alert.txt", context),
            body_html=render_to_string("notifications/staff_payment_alert.html", context),
            related=trip_request,
        )

    @staticmethod
    def _request_admin_url(trip_request) -> str:
        return f"{settings.SITE_URL}/admin/transportation/triprequest/{trip_request.id}/change/"

    @staticmethod
    def _payment_admin_url(payment) -> str:
        return f"{settings.SITE_URL}/admin/billing/payment/{payment.id}/change/"

    def notify_payment_received(self, trip_request) -> bool:
        reference = self._reference(trip_request)
        return self._payment_alert(
            NotificationType.PAYMENT_RECEIVED_STAFF, trip_request,
            subject=f"Price {reference} has been paid: schedule the ride",
            heading="A price was paid online",
            message="The customer paid this price online. Schedule the ride, then confirm it with the customer. "
                    "Paying did not assign a driver.",
            admin_url=self._request_admin_url(trip_request), button="Open the request",
        )

    def notify_payment_attention(self, trip_request, payment) -> bool:
        reference = self._reference(trip_request)
        return self._payment_alert(
            NotificationType.PAYMENT_ATTENTION_STAFF, trip_request,
            subject=f"A payment for {reference} needs attention",
            heading="A payment needs attention",
            message="A customer's online payment arrived, but it could not be accepted as it stands. It is real "
                    "money and probably has to be refunded in Stripe. The payment's page in the admin says why.",
            admin_url=self._payment_admin_url(payment), button="Open the payment",
        )

    def notify_payment_refunded(self, trip_request, payment) -> bool:
        reference = self._reference(trip_request)
        return self._payment_alert(
            NotificationType.PAYMENT_REFUNDED_STAFF, trip_request,
            subject=f"A refund was recorded for {reference}",
            heading="A refund was recorded",
            message="Stripe reports that money was refunded on this online payment. The payment's page in the "
                    "admin shows how much.",
            admin_url=self._payment_admin_url(payment), button="Open the payment",
        )

    def notify_payment_disputed(self, trip_request, payment) -> bool:
        reference = self._reference(trip_request)
        return self._payment_alert(
            NotificationType.PAYMENT_DISPUTED_STAFF, trip_request,
            subject=f"The payment for {reference} was disputed",
            heading="A payment was disputed",
            message="Stripe reports that the cardholder disputed this online payment with their bank. Answer the "
                    "dispute in Stripe before its deadline.",
            admin_url=self._payment_admin_url(payment), button="Open the payment",
        )

    def send_payment_received(self, quote, *, amount: str, what_paying_means: str, refund_policy: str,
                              waiting: str = "") -> bool:
        """The customer's "We received your payment". No name, address, date, time or service level (ADR 0027)."""
        trip_request = quote.trip_request
        reference = self._reference(trip_request)
        context = {
            "reference": reference,
            "amount": amount,
            "what_paying_means": what_paying_means,
            "refund_policy": refund_policy,
            "waiting": waiting,
            "website_url": settings.WEBSITE_URL,
        }
        return self._send(
            notification_type=NotificationType.PAYMENT_RECEIVED_CUSTOMER,
            to=quote.sent_to,
            subject=f"We received your payment for ride {reference} — AngelCare Transit",
            body_text=render_to_string("notifications/customer_payment_received.txt", context),
            body_html=render_to_string("notifications/customer_payment_received.html", context),
            related=trip_request,
        )

    # --- Rider accounts (ADR 0031). No PHI: just a link, as ever. ---

    def send_rider_invite(self, account, link: str) -> None:
        self._send_link_email(
            account,
            NotificationType.RIDER_ACCOUNT_INVITE,
            subject="Track your rides with AngelCare Transit — set up your account",
            template="rider_account_invite",
            link=link,
        )

    def send_rider_password_reset(self, account, link: str) -> None:
        self._send_link_email(
            account,
            NotificationType.RIDER_PASSWORD_RESET,
            subject="Reset your AngelCare Transit password",
            template="rider_password_reset",
            link=link,
        )

    def _send_link_email(self, account, notification_type, *, subject, template, link) -> None:
        context = {"link": link, "website_url": settings.WEBSITE_URL}
        self._send(
            notification_type=notification_type,
            to=account.email,
            subject=subject,
            body_text=render_to_string(f"notifications/{template}.txt", context),
            body_html=render_to_string(f"notifications/{template}.html", context),
            related=account,
        )

    # --- Facility portal (ADR 0042). A link only; no rider details. ---

    def send_facility_invite(self, portal_user, link: str) -> None:
        self._send_link_email(
            portal_user,
            NotificationType.FACILITY_PORTAL_INVITE,
            subject="Your AngelCare Transit facility portal account — set it up",
            template="facility_portal_invite",
            link=link,
        )

    def send_facility_password_reset(self, portal_user, link: str) -> None:
        self._send_link_email(
            portal_user,
            NotificationType.FACILITY_PASSWORD_RESET,
            subject="Reset your AngelCare Transit facility portal password",
            template="rider_password_reset",
            link=link,
        )

    def notify_facility_follow_ups(self, rows) -> None:
        """The morning digest (ADR 0042): (facility, about, due) rows. Business contacts only, no riders."""
        context = {
            "rows": rows,
            "admin_url": f"{settings.SITE_URL}/admin/facilities/facility/?follow_up=due",
            "website_url": settings.WEBSITE_URL,
        }
        self._send(
            notification_type=NotificationType.FACILITY_FOLLOW_UPS_STAFF,
            to=settings.STAFF_NOTIFICATION_EMAIL,
            subject=f"{len(rows)} facility follow-up{'s' if len(rows) != 1 else ''} due — AngelCare Transit",
            body_text=render_to_string("notifications/staff_facility_follow_ups.txt", context),
            body_html=render_to_string("notifications/staff_facility_follow_ups.html", context),
            related=ExpiryDigest(),
        )

    def notify_rider_cancelled(self, trip_request, by: str = "rider", paid_online: bool = False) -> None:
        reference = self._reference(trip_request)
        context = {
            "rows": [("Reference", reference), ("Requested pickup", trip_request.requested_datetime)],
            "admin_url": f"{settings.SITE_URL}/admin/transportation/triprequest/{trip_request.id}/change/",
            "by": by,
            # One line, no amount (ADR 0050): the ride was paid online, so a refund may be due.
            "paid_online": paid_online,
            "website_url": settings.WEBSITE_URL,
        }
        self._send(
            notification_type=NotificationType.RIDER_CANCELLED_STAFF,
            to=settings.STAFF_NOTIFICATION_EMAIL,
            subject=f"Trip request {reference} cancelled by the {by}",
            body_text=render_to_string("notifications/staff_rider_cancelled.txt", context),
            body_html=render_to_string("notifications/staff_rider_cancelled.html", context),
            related=trip_request,
        )

    # --- Website forms (ADR 0033). Still no PHI: a code, or a reference. ---

    def send_verification_code(self, verification, code: str) -> None:
        context = {"code": code, "minutes": 10, "website_url": settings.WEBSITE_URL}
        self._send(
            notification_type=NotificationType.VERIFICATION_CODE,
            to=verification.email,
            subject=f"{code} is your AngelCare Transit code",
            body_text=render_to_string("notifications/verification_code.txt", context),
            body_html=render_to_string("notifications/verification_code.html", context),
            related=verification,
        )

    def notify_contact_message(self, message) -> None:
        # The sender's words can hold health details: they stay in the
        # admin, which logs who reads them (ADR 0027).
        context = {
            "rows": [("Reference", message.reference), ("Received", message.created_at)],
            "admin_url": f"{settings.SITE_URL}/admin/contact/contactmessage/{message.id}/change/",
            "website_url": settings.WEBSITE_URL,
        }
        self._send(
            notification_type=NotificationType.CONTACT_MESSAGE_STAFF,
            to=settings.STAFF_NOTIFICATION_EMAIL,
            subject=f"New website message {message.reference} — log in to read",
            body_text=render_to_string("notifications/staff_contact_message.txt", context),
            body_html=render_to_string("notifications/staff_contact_message.html", context),
            related=message,
        )

    def notify_vehicle_check_failed(self, check) -> None:
        # Vehicle and driver are company details, not rider PHI.
        context = {
            "rows": [
                ("Vehicle", str(check.vehicle)),
                ("Driver", check.driver.legal_name),
                ("Checked", check.checked_at),
                ("Problems", "; ".join(check.failed_labels())),
            ],
            "admin_url": f"{settings.SITE_URL}/admin/vehicles/vehiclecheck/{check.id}/change/",
            "website_url": settings.WEBSITE_URL,
        }
        self._send(
            notification_type=NotificationType.VEHICLE_CHECK_FAILED_STAFF,
            to=settings.STAFF_NOTIFICATION_EMAIL,
            subject=f"Vehicle out of service: {check.vehicle.license_plate} failed its daily check",
            body_text=render_to_string("notifications/staff_vehicle_check_failed.txt", context),
            body_html=render_to_string("notifications/staff_vehicle_check_failed.html", context),
            related=check,
        )

    def notify_prior_auth_ending(self, order) -> None:
        # Order number and dates only: the rider's name stays in the admin (ADR 0027).
        context = {
            "rows": [
                ("Standing order", order.reference),
                ("Authorization ends", order.prior_authorization_ends),
            ],
            "admin_url": f"{settings.SITE_URL}/admin/trips/standingorder/{order.id}/change/",
            "website_url": settings.WEBSITE_URL,
        }
        self._send(
            notification_type=NotificationType.PRIOR_AUTH_ENDING_STAFF,
            to=settings.STAFF_NOTIFICATION_EMAIL,
            subject=f"Prior authorization ending {order.prior_authorization_ends:%b %d} — standing order {order.reference}",
            body_text=render_to_string("notifications/staff_prior_auth_ending.txt", context),
            body_html=render_to_string("notifications/staff_prior_auth_ending.html", context),
            related=order,
        )

    def notify_authorizations_low(self, rows) -> None:
        """The morning digest (ADR 0043): (reference and payer, what's left). No number or rider: those are in the admin."""
        context = {
            "rows": rows,
            "admin_url": f"{settings.SITE_URL}/admin/trips/priorauthorization/",
            "website_url": settings.WEBSITE_URL,
        }
        self._send(
            notification_type=NotificationType.AUTHORIZATIONS_LOW_STAFF,
            to=settings.STAFF_NOTIFICATION_EMAIL,
            subject=f"{len(rows)} prior authorization{'s' if len(rows) != 1 else ''} running low — AngelCare Transit",
            body_text=render_to_string("notifications/staff_authorizations_low.txt", context),
            body_html=render_to_string("notifications/staff_authorizations_low.html", context),
            related=ExpiryDigest(),
        )

    def notify_expiring_credentials(self, items) -> None:
        """The daily digest (ADR 0036): (who, what, expires, days left) rows. Staff and fleet only, no riders."""
        rows = []
        for who, what, expires, days_left in items:
            if days_left < 0:
                when = f"EXPIRED {expires:%b %d, %Y}"
            elif days_left == 0:
                when = f"expires TODAY ({expires:%b %d, %Y})"
            else:
                when = f"{expires:%b %d, %Y} (in {days_left} day{'s' if days_left != 1 else ''})"
            rows.append((f"{who} — {what}", when))
        expired = sum(1 for item in items if item[3] <= 0)
        context = {
            "rows": rows,
            "admin_url": f"{settings.SITE_URL}/admin/",
            "website_url": settings.WEBSITE_URL,
        }
        subject = f"{len(items)} credential{'s' if len(items) != 1 else ''} expiring"
        if expired:
            subject += f" ({expired} expired)"
        self._send(
            notification_type=NotificationType.EXPIRY_REMINDER_STAFF,
            to=settings.STAFF_NOTIFICATION_EMAIL,
            subject=subject + " — AngelCare Transit",
            body_text=render_to_string("notifications/staff_expiry_reminder.txt", context),
            body_html=render_to_string("notifications/staff_expiry_reminder.html", context),
            related=ExpiryDigest(),
        )

    @classmethod
    def _staff_rows(cls, trip_request) -> list[tuple[str, str]]:
        # Reference and timing only: enough to judge urgency, nothing
        # that identifies the rider or their health needs.
        return [
            ("Reference", cls._reference(trip_request)),
            ("Requested pickup", trip_request.requested_datetime),
            ("Submitted", trip_request.created_at),
        ]

    @classmethod
    def _customer_rows(cls, trip_request) -> list[tuple[str, str]]:
        # Reference only (ADR 0027): Resend has no confirmed BAA, so the
        # rider's name, addresses and pickup time stay out of email.
        return [("Reference", cls._reference(trip_request))]

    def _send(
        self,
        *,
        notification_type: str,
        to: str,
        subject: str,
        body_text: str,
        body_html: str | None,
        related,
    ) -> bool:
        """True if the provider took the email; a failure is logged and never raised."""
        try:
            self.email_provider.send(to=to, subject=subject, body_text=body_text, body_html=body_html)
        except Exception as exc:  # noqa: BLE001 - deliberately broad: any
            # provider failure must be caught here, logged, and never
            # propagate into the request/response cycle.
            # The log gets the kind of email and the kind of error only. The address and the mail
            # server's own words (which often repeat the address) are kept in the notification
            # record below, where staff can read them: the server log never holds an email address.
            logger.error(
                "Notification send failed: type=%s error=%s",
                notification_type,
                type(exc).__name__,
            )
            NotificationLog.objects.create(
                notification_type=notification_type,
                recipient=to,
                status=NotificationStatus.FAILED,
                error_message=str(exc),
                related_object_type=type(related).__name__,
                related_object_id=str(related.pk),
            )
            return False

        NotificationLog.objects.create(
            notification_type=notification_type,
            recipient=to,
            status=NotificationStatus.SENT,
            related_object_type=type(related).__name__,
            related_object_id=str(related.pk),
        )
        return True


class ExpiryDigest:
    """Stands in for the related record of a digest email, which covers many."""

    pk = "daily-digest"
