"""Loopback-only simulation for explicitly enrolled synthetic accounts."""
import json
import re
import secrets
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import AuditEvent, Facility, Patient, PatientPortalAccount, RoleAssignment
from .patient_portal import PatientLoginThrottle
from .workflow import PatientForm, clean, conflict

SAMPLE_PHONE = "9000000001"
SAMPLE_EMAIL = "demo@example.test"
TTL = 300


class DemoThrottle(PatientLoginThrottle):
    scope = "demo_otp"
    rate = "30/min"


class DemoRegistration(PatientForm):
    phone = serializers.CharField(max_length=30)
    email = serializers.EmailField(max_length=254, required=False, allow_blank=True, default="")

    class Meta(PatientForm.Meta):
        fields = ["name", "birth_date", "phone", "email"]


def mobile(value):
    number = re.sub(r"[ ()-]", "", value)
    if not re.fullmatch(r"(?:\+?91)?[6-9][0-9]{9}", number):
        raise serializers.ValidationError({"phone": "Enter a 10-digit Indian mobile number."})
    return number[-10:]


def demo_facility():
    if not settings.DEMO_OTP:
        return None
    return synthetic_facility()


def synthetic_facility():
    return Facility.objects.filter(pk=settings.PATIENT_PORTAL_FACILITY_ID,
                                   organization__name="Synthetic Demo Hospital",
                                   name="Demo Main Facility").first()


def create_demo(facility, name, birth_date, phone, email):
    user = get_user_model().objects.create_user(username="demo-" + uuid4().hex, email=email)
    patient = Patient.objects.create(facility=facility, name=name, birth_date=birth_date, phone=phone)
    account = PatientPortalAccount.objects.create(patient=patient, user=user, demo_otp=True)
    for action, subject in (("patient.registered", patient), ("portal.account_created", account)):
        AuditEvent.objects.create(facility=facility, actor=user, action=action, subject_id=subject.pk,
                                  details={"source": "local_demo"})
    return account


def lookup(facility, identifier):
    match = Q(user__email__iexact=identifier) if "@" in identifier else Q(patient__phone=identifier)
    accounts = list(PatientPortalAccount.objects.filter(
        match, demo_otp=True, patient__facility=facility, user__is_active=True,
        user__is_staff=False, user__is_superuser=False,
    ).exclude(user_id__in=RoleAssignment.objects.values("user_id")).select_related("user")[:2])
    if len(accounts) != 1 or accounts[0].user.has_usable_password():
        return None
    return accounts[0]


def digest(payload, code):
    return salted_hmac("careos.local.otp", json.dumps(payload, sort_keys=True, default=str) + code,
                       algorithm="sha256").hexdigest()


@never_cache
@api_view(["GET", "POST"])
@permission_classes([AllowAny])
@throttle_classes([DemoThrottle])
@csrf_protect
@transaction.atomic
def challenge(request):
    local = (request.META.get("REMOTE_ADDR") in {"127.0.0.1", "::1"}
             and request.get_host().split(":")[0] in {"localhost", "127.0.0.1"}
             and not request.META.get("HTTP_X_FORWARDED_FOR"))
    facility = demo_facility() if local else None
    if request.method == "GET":
        if not facility:
            return Response({"enabled": False})
        if request.query_params.get("patient") == "1":
            password = getattr(settings, "LOCAL_DEMO_PATIENT_PASSWORD", "")
            account = PatientPortalAccount.objects.select_related("user").filter(
                patient__facility=facility, patient__name="Synthetic Portal Preview",
                user__username="synthetic-patient", user__is_active=True, user__is_staff=False,
                user__is_superuser=False, user__roleassignment__isnull=True, portalaccess__digest="",
            ).first()
            if password and account and account.user.check_password(password):
                return Response({"patient": {"username": account.user.username, "password": password}})
            return Response({"enabled": False})
        sample = lookup(facility, SAMPLE_PHONE)
        options = {"enabled": True, "sample": SAMPLE_PHONE if sample else "",
                   "email": SAMPLE_EMAIL if sample and sample.user.email == SAMPLE_EMAIL else ""}
        password = getattr(settings, "LOCAL_DEMO_STAFF_PASSWORD", "")
        if password and RoleAssignment.objects.filter(
            facility=facility, user__username="synthetic-demo", user__is_active=True,
            user__is_superuser=False,
        ).exists():
            options["staff"] = {"username": "synthetic-demo", "password": password}
        return Response(options)
    if not facility:
        raise Http404
    if not isinstance(request.data, dict):
        raise serializers.ValidationError("Invalid request.")
    register = serializers.ChoiceField(choices=["register", "login"]).run_validation(request.data.get("mode")) == "register"
    facility = Facility.objects.select_for_update().get(pk=facility.pk)
    if register:
        data = clean(DemoRegistration, request.data)
        data["phone"] = mobile(data["phone"])
        data["email"] = data["email"].lower()
        duplicate = Q(name__iexact=data["name"], birth_date=data["birth_date"]) | Q(phone=data["phone"])
        if data["email"]:
            duplicate |= Q(patientportalaccount__user__email__iexact=data["email"])
        if Patient.objects.filter(duplicate, facility=facility).exists():
            return conflict("Registration unavailable. Try logging in or contact reception.")
        payload = [facility.pk, "register", data]
    else:
        identifier = serializers.CharField(max_length=254).run_validation(request.data.get("identifier")).lower()
        identifier = serializers.EmailField().run_validation(identifier) if "@" in identifier else mobile(identifier)
        account = lookup(facility, identifier)
        if not account:
            return conflict("No matching demo login. Register or use your existing password.")
        payload = [facility.pk, "login", account.pk, identifier]

    # Only a random handle goes in the session. A resend invalidates the previous code.
    handle = request.session.get("demo_handle")
    if "code" not in request.data:
        if handle:
            cache.delete(handle)
        handle = "demo-otp:" + secrets.token_hex(24)
        request.session["demo_handle"] = handle
        code = f"{secrets.randbelow(1000000):06d}"
        cache.set(handle, digest(payload, code), TTL)
        cache.set(handle + ":attempts", 0, TTL)
        return Response({"demo_code": code, "expires_in": TTL})

    code = serializers.RegexField(r"^[0-9]{6}$").run_validation(request.data["code"])
    expected = cache.get(handle) if handle else None
    if not expected:
        return conflict("Code expired. Request another OTP.")
    try:
        attempts = cache.incr(handle + ":attempts")
    except ValueError:
        return conflict("Code expired. Request another OTP.")
    if not secrets.compare_digest(expected, digest(payload, code)):
        if attempts >= 5:
            cache.delete(handle)
        return conflict("Incorrect OTP. Request a new one after five attempts.")
    if attempts > 5 or not cache.delete(handle):
        return conflict("Request a new OTP.")
    request.session.pop("demo_handle", None)
    if register:
        account = create_demo(facility, **data)
    login(request, account.user)
    AuditEvent.objects.create(facility=facility, actor=account.user, action="portal.demo_login", subject_id=account.pk)
    return Response({"signed_in": True}, status=201 if register else 200)
