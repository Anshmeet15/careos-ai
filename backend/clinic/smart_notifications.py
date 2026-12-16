import hmac
import json
import re
from datetime import datetime, time, timedelta
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseForbidden
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .availability import IST
from .models import ClinicHours, OPDSession, PatientConsent, PatientNotification, PortalAccess, ReleasedPrescription, Visit
from .smart_opd import notify, session_minutes, session_rows, snapshot, token_label, token_status

N = PatientNotification.Kind
Status = PatientNotification.Status
QUEUE_EVENTS = {N.QUEUE_SOON, N.QUEUE_DELAY, N.CALLED}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def phone_number(value):
    digits = re.sub(r"[ ()-]", "", value)
    if re.fullmatch(r"[6-9]\d{9}", digits):
        return "+91" + digits
    return digits if re.fullmatch(r"\+[1-9]\d{7,14}", digits) else ""


def queue_soon(wait):
    return wait is not None and 0 < wait <= 15


def queue_delayed(at, wait, now):
    return wait is not None and now + timedelta(minutes=wait) >= at + timedelta(minutes=15) and wait >= 10


def destination_for(patient):
    phone = phone_number(patient.phone)
    return phone if phone and PortalAccess.objects.filter(
        account__patient=patient, account__user__is_active=True, digest="",
        reminders=True, whatsapp_phone=phone,
    ).exists() and PatientConsent.objects.filter(
        patient=patient, channel=PatientConsent.Channel.WHATSAPP,
        purpose=PatientConsent.Purpose.CARE, allowed=True,
    ).exists() else ""


def plan(now):
    today = timezone.localdate(now, IST)
    sessions = OPDSession.objects.filter(day=today, tokens__visit__status__in=["booked", "waiting"]).distinct()
    for session in sessions.iterator():
        rows = session_rows(session)
        _, estimates = snapshot(rows, session_minutes(session), now)
        for token in rows:
            if token_status(token) not in {"booked", "waiting"}:
                continue
            wait = estimates.get(token.pk, (None, None))[1]
            kinds = []
            if queue_soon(wait):
                kinds.append(N.QUEUE_SOON)
            if queue_delayed(token.visit.scheduled_at, wait, now):
                kinds.append(N.QUEUE_DELAY)
            if kinds and destination_for(token.visit.patient):
                for kind in kinds:
                    occurrence = str(session.pk)
                    notify(token.visit, kind, occurrence, now)
                    # Reconsider a projection that changed before the first send attempt.
                    PatientNotification.objects.filter(
                        visit=token.visit, kind=kind, occurrence=occurrence,
                        status=Status.SUPPRESSED, attempts=0,
                    ).update(status=Status.PENDING, due_at=now, updated_at=now)
    visits = Visit.objects.filter(reminder_followup__due_date__lte=today,
                                  reminder_followup__completed_at=None).select_related("reminder_followup")
    for visit in visits.iterator():
        day = visit.reminder_followup.due_date
        notify(visit, N.FOLLOW_UP, day.isoformat(), datetime.combine(day, time(9), IST))


def payload(row):
    """Evaluate eligibility again at dispatch, including consent and record changes."""
    visit = row.visit
    destination = destination_for(visit.patient)
    if not destination:
        return None
    token = getattr(visit, "opd_token", None)
    params = []
    now = timezone.now()
    if row.kind == N.BOOKING:
        if (not token or row.occurrence != visit.scheduled_at.isoformat() or visit.status != Visit.Status.BOOKED
                or visit.scheduled_at <= now):
            return None
        clinic = ClinicHours.objects.filter(assignment__facility_id=visit.patient.facility_id,
                                            assignment__user_id=visit.doctor_id).first()
        doctor = visit.doctor.get_full_name() or "Your doctor"
        facility = visit.patient.facility
        profile = getattr(facility, "hospital_profile", None)
        name = (profile.name if profile else "") or facility.name
        params = [token_label(token), doctor, visit.scheduled_at.astimezone(IST).strftime("%d %b %Y, %H:%M IST"),
                  f"{name} · {clinic.location if clinic else 'OPD'}"]
    elif row.kind in QUEUE_EVENTS:
        if not token or token.session.day != timezone.localdate(now, IST):
            return None
        if row.kind == N.CALLED:
            if (token_status(token) != "called" or token.called_at.isoformat() != row.occurrence
                    or token.called_at < now - timedelta(minutes=5)):
                return None
            params = [token_label(token)]
        else:
            if token_status(token) not in {"booked", "waiting"} or row.occurrence != str(token.session_id):
                return None
            _, estimates = snapshot(session_rows(token.session), session_minutes(token.session), now)
            wait = estimates.get(token.pk, (None, None))[1]
            valid = queue_soon(wait) if row.kind == N.QUEUE_SOON else queue_delayed(visit.scheduled_at, wait, now)
            if not valid:
                return None
            params = [token_label(token), str(wait)]
    elif row.kind == N.FOLLOW_UP:
        follow = getattr(visit, "reminder_followup", None)
        if not follow or follow.completed_at or row.occurrence != follow.due_date.isoformat():
            return None
        params = [follow.due_date.strftime("%d %b %Y")]
    elif row.kind == N.PRESCRIPTION:
        if not ReleasedPrescription.objects.filter(visit=visit, visit__note__signed_at__isnull=False).exists():
            return None
    return destination, params


class ProviderRejected(Exception):
    def __init__(self, *, retry=False):
        self.retry = retry


def send(row, destination, params):
    if settings.CAREOS_WHATSAPP_PROVIDER == "mock":
        return Status.SIMULATED, ""
    if settings.CAREOS_WHATSAPP_PROVIDER != "meta" or settings.DEMO_OTP:
        raise ProviderRejected()
    version, phone_id = settings.CAREOS_WHATSAPP_GRAPH_VERSION, settings.CAREOS_WHATSAPP_PHONE_ID
    template = settings.CAREOS_WHATSAPP_TEMPLATES.get(row.kind, "")
    if (not re.fullmatch(r"v\d+\.\d+", version) or not phone_id.isascii() or not phone_id.isdigit()
            or not template or not settings.CAREOS_WHATSAPP_ACCESS_TOKEN):
        raise ProviderRejected()
    spec = {"name": template, "language": {"code": settings.CAREOS_WHATSAPP_LANGUAGE}}
    if params:
        spec["components"] = [{"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}]
    # Approved templates include a static CTA to the authenticated portal where appropriate.
    request = Request(f"https://graph.facebook.com/{version}/{phone_id}/messages", method="POST",
                      headers={"Authorization": f"Bearer {settings.CAREOS_WHATSAPP_ACCESS_TOKEN}",
                               "Content-Type": "application/json"},
                      data=json.dumps({"messaging_product": "whatsapp", "to": destination[1:],
                                       "type": "template", "template": spec,
                                       "biz_opaque_callback_data": str(row.pk)}).encode())
    try:
        with build_opener(NoRedirect()).open(request, timeout=10) as response:
            result = json.load(response)
        return Status.ACCEPTED, str(result["messages"][0]["id"])[:255]
    except HTTPError as error:
        # A definitive rate-limit rejection can be retried without repeating an accepted message.
        raise ProviderRejected(retry=error.code == 429) from None
    except (URLError, OSError, ValueError, KeyError, TypeError, IndexError):
        # An ambiguous response may already have been accepted. Wait for its signed status webhook.
        raise ProviderRejected() from None


def run_due(limit=100):
    if settings.CAREOS_WHATSAPP_PROVIDER == "off":
        return 0
    now = timezone.now()
    plan(now)
    PatientNotification.objects.filter(status=Status.SENDING, updated_at__lt=now - timedelta(minutes=5)).update(
        status=Status.FAILED, updated_at=now,
    )
    handled = 0
    for _ in range(limit):
        with transaction.atomic():
            row = PatientNotification.objects.select_for_update(skip_locked=True).filter(
                status=Status.PENDING, due_at__lte=timezone.now(),
            ).order_by("due_at", "pk").first()
            if not row:
                break
            content = payload(row)
            if not content:
                row.status = Status.SUPPRESSED
                row.save(update_fields=["status", "updated_at"])
                continue
            row.status = Status.SENDING
            row.attempts += 1
            row.save(update_fields=["status", "attempts", "updated_at"])
        due = row.due_at
        provider_id = ""
        try:
            status, provider_id = send(row, *content)
        except ProviderRejected as error:
            status = Status.FAILED
            if error.retry and row.attempts < 4:
                status = Status.PENDING
                due = timezone.now() + timedelta(minutes=2 ** row.attempts)
        PatientNotification.objects.filter(pk=row.pk, status=Status.SENDING).update(
            status=status, due_at=due, provider_id=provider_id, updated_at=timezone.now(),
        )
        handled += 1
    return handled


@csrf_exempt
@require_http_methods(["GET", "POST"])
def webhook(request):
    if settings.CAREOS_WHATSAPP_PROVIDER != "meta":
        return HttpResponseForbidden()
    if request.method == "GET":
        expected = settings.CAREOS_WHATSAPP_VERIFY_TOKEN
        actual = request.GET.get("hub.verify_token", "")
        if expected and request.GET.get("hub.mode") == "subscribe" and hmac.compare_digest(expected, actual):
            return HttpResponse(request.GET.get("hub.challenge", ""), content_type="text/plain")
        return HttpResponseForbidden()
    secret = settings.CAREOS_WHATSAPP_APP_SECRET
    if not secret:
        return HttpResponseForbidden()
    supplied = request.headers.get("X-Hub-Signature-256", "")
    expected = "sha256=" + hmac.digest(secret.encode(), request.body, "sha256").hex()
    if not hmac.compare_digest(expected, supplied):
        return HttpResponseForbidden()
    try:
        body = json.loads(request.body)
        for entry in body.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                if value.get("metadata", {}).get("phone_number_id") != settings.CAREOS_WHATSAPP_PHONE_ID:
                    continue
                for item in value.get("statuses", []):
                    update_delivery(item)
    except (ValueError, AttributeError, TypeError):
        return HttpResponseBadRequest()
    return HttpResponse(status=204)


def update_delivery(item):
    reference = item.get("id", "")
    if not isinstance(reference, str) or not reference or len(reference) > 255:
        return
    rows = PatientNotification.objects.filter(provider_id=reference)
    opaque = item.get("biz_opaque_callback_data", "")
    if isinstance(opaque, str) and re.fullmatch(r"[1-9][0-9]{0,17}", opaque):
        rows = PatientNotification.objects.filter(pk=int(opaque), provider_id__in=["", reference])
    status = item.get("status")
    if status in {"delivered", "read"}:
        new, old = Status.DELIVERED, [Status.ACCEPTED, Status.SENDING, Status.FAILED]
    elif status == "sent":
        new, old = Status.ACCEPTED, [Status.SENDING]
    elif status == "failed":
        new, old = Status.FAILED, [Status.ACCEPTED, Status.SENDING]
    else:
        return
    rows.filter(status__in=old).update(status=new, provider_id=reference, updated_at=timezone.now())
