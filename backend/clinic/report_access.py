"""Short-lived report access, independent of authentication and staff sessions."""
import secrets
from time import time

from django.conf import settings
from django.core.cache import cache
from django.db.models import CharField, Func, Value
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils.crypto import salted_hmac
from django.utils.module_loading import import_string
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .demo_otp import SAMPLE_PHONE, TTL, demo_facility, digest, lookup, mobile
from .laboratory import open_report, report_text
from .models import AuditEvent, LabOrder, Patient
from .patient_portal import PatientLoginThrottle
from .workflow import conflict


class ReportThrottle(PatientLoginThrottle):
    scope = "report_otp"


def local_demo(request):
    return (request.META.get("REMOTE_ADDR") in {"127.0.0.1", "::1"}
            and request.get_host().split(":")[0] in {"localhost", "127.0.0.1"}
            and not request.META.get("HTTP_X_FORWARDED_FOR") and demo_facility())


def registered(phone, demo):
    # Match formatting variants before checking for shared family numbers.
    digits = Func("phone", Value("[^0-9]"), Value(""), Value("g"),
                  function="regexp_replace", output_field=CharField())
    rows = list(Patient.objects.filter(facility_id=settings.PATIENT_PORTAL_FACILITY_ID)
                .alias(digits=digits).filter(digits__in=[phone, "91" + phone, "0" + phone])[:2])
    if len(rows) != 1:
        return None
    if demo:
        account = lookup(demo, phone)
        if not account or account.patient_id != rows[0].pk:
            return None
    return rows[0]


def audit(patient, action, subject):
    AuditEvent.objects.create(facility_id=patient.facility_id, action=action, subject_id=subject)


@never_cache
@api_view(["GET", "POST"])
@permission_classes([AllowAny])
@throttle_classes([ReportThrottle])
@csrf_protect
def verify(request):
    demo = local_demo(request)
    if request.method == "GET":
        return Response({"sample": SAMPLE_PHONE if demo and registered(SAMPLE_PHONE, demo) else "",
                         "otp_available": bool(demo or settings.REPORT_SMS_SENDER)})
    if not isinstance(request.data, dict):
        raise serializers.ValidationError("Invalid request.")
    previous = request.session.get("report_challenge")
    if request.data.get("close"):
        request.session.pop("report_grant", None)
        if previous:
            cache.delete(previous)
        return Response({"closed": True})
    phone = mobile(serializers.CharField(max_length=30).run_validation(request.data.get("phone")))
    patient = registered(phone, demo)
    if not demo and not settings.REPORT_SMS_SENDER:
        return Response({"detail": "SMS delivery is unavailable. Please contact reception."}, status=503)
    if "code" not in request.data:
        request.session.pop("report_grant", None)
        if previous:
            cache.delete(previous)
        if not demo and not cache.add("sms:" + salted_hmac("report-limit", phone).hexdigest(), True, 60):
            return Response({"detail": "Please wait a minute before requesting another code."}, status=429)
        key = "report-otp:" + secrets.token_hex(24)
        request.session["report_challenge"] = key
        code = f"{secrets.randbelow(1000000):06d}"
        result = {"expires_in": TTL}
        if patient:
            cache.set(key, digest(["reports", patient.pk, phone], code), TTL)
            cache.set(key + ":tries", 0, TTL)
            if demo:
                result["demo_code"] = code
            else:
                try:
                    import_string(settings.REPORT_SMS_SENDER)("+91" + phone, code)
                except Exception:
                    cache.delete(key)
                    return Response({"detail": "SMS delivery is unavailable. Please contact reception."}, status=503)
        return Response(result)
    code = serializers.RegexField(r"^[0-9]{6}$").run_validation(request.data["code"])
    expected = cache.get(previous) if previous else None
    failure = conflict("Invalid or expired code. Check the registered number or request a new OTP.")
    if not expected:
        return failure
    try:
        tries = cache.incr(previous + ":tries")
    except ValueError:
        return failure
    if not patient or not secrets.compare_digest(expected, digest(["reports", patient.pk, phone], code)):
        if tries >= 5:
            cache.delete(previous)
        return failure
    if tries > 5 or not cache.delete(previous):
        return failure
    request.session.pop("report_challenge", None)
    request.session.cycle_key()
    request.session["report_grant"] = [patient.pk, salted_hmac("report-phone", phone).hexdigest(), time() + TTL]
    audit(patient, "reports.verified", patient.pk)
    rows = LabOrder.objects.filter(visit__patient=patient, released_at__isnull=False).order_by("-released_at")
    return Response({"reports": [dict(id=row.pk, name=row.name, result=row.result, released_at=row.released_at,
                                      has_report=bool(row.report_file)) for row in rows[:100]], "expires_in": TTL})


@never_cache
@api_view(["GET"])
@permission_classes([AllowAny])
def download(request, report_id, summary=False):
    grant = request.session.get("report_grant")
    if not grant or grant[2] <= time():
        raise Http404
    patient = get_object_or_404(Patient, pk=grant[0], facility_id=settings.PATIENT_PORTAL_FACILITY_ID)
    phone = "".join(ch for ch in patient.phone if ch in "0123456789")[-10:]
    if (salted_hmac("report-phone", phone).hexdigest() != grant[1]
            or registered(phone, local_demo(request)) != patient):
        raise Http404
    row = get_object_or_404(LabOrder, pk=report_id, visit__patient=patient, released_at__isnull=False)
    response = report_text(patient, row) if summary else open_report(row)
    audit(patient, "reports.downloaded", row.pk)
    return response
