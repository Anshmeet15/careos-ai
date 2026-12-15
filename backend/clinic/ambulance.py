"""Facility-scoped ambulance dispatch and confidential guest status tracking."""
from hashlib import sha256
from uuid import uuid4

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from .access import facility_scope
from .models import AmbulanceRequest, AuditEvent, Facility, HospitalProfile, RoleAssignment
from .workflow import clean, conflict

S = AmbulanceRequest.Status
ROLES = {RoleAssignment.Role.ADMIN, RoleAssignment.Role.RECEPTION}
ACTIVE_VEHICLE = (S.ASSIGNED, S.DISPATCHED, S.ARRIVED)
TRANSITIONS = {
    S.RECEIVED: (S.PENDING, S.ASSIGNED, S.UNAVAILABLE),
    S.PENDING: (S.ASSIGNED, S.UNAVAILABLE),
    S.ASSIGNED: (S.DISPATCHED, S.UNAVAILABLE),
    S.DISPATCHED: (S.ARRIVED,),
    S.ARRIVED: (S.PICKED_UP,),
}
TYPES = ("Accident / Trauma", "Cardiac Emergency", "Breathing Difficulty", "Critical Patient",
         "Pregnancy Emergency", "Other")


class IntakeThrottle(AnonRateThrottle):
    scope = "ambulance_intake"
    rate = "20/min"


class StatusThrottle(AnonRateThrottle):
    scope = "ambulance_status"
    rate = "120/min"


class TrackingForm(serializers.Serializer):
    token = serializers.UUIDField()

    def validate_token(self, value):
        if value.version != 4:
            raise serializers.ValidationError("A random request key is required.")
        return sha256(value.bytes).hexdigest()


class IntakeForm(TrackingForm):
    name = serializers.CharField(max_length=150)
    phone = serializers.RegexField(r"^\+?[0-9]{7,15}$")
    alternate_phone = serializers.RegexField(r"^\+?[0-9]{7,15}$", required=False, allow_blank=True)
    address = serializers.CharField(max_length=300)
    locality = serializers.CharField(max_length=150)
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90, required=False)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180, required=False)
    emergency_type = serializers.ChoiceField(TYPES)
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True)

    def validate(self, data):
        if ("latitude" in data) != ("longitude" in data):
            raise serializers.ValidationError("Provide both coordinates or use the pickup address alone.")
        return data


class TransitionForm(serializers.Serializer):
    status = serializers.ChoiceField(S.values)
    expected = serializers.ChoiceField(S.values)
    vehicle = serializers.RegexField(r"^[a-zA-Z0-9 -]+$", max_length=24, required=False)
    driver = serializers.CharField(max_length=120, required=False)
    driver_phone = serializers.RegexField(r"^\+?[0-9]{7,15}$", required=False)

    def validate(self, data):
        fields = ("vehicle", "driver", "driver_phone")
        if data["status"] == S.ASSIGNED and not all(data.get(field) for field in fields):
            raise serializers.ValidationError("Enter the vehicle registration, driver name and driver phone.")
        return data


def history_entry(status):
    return {"status": status, "at": timezone.now().isoformat()}


def status_data(row):
    data = {"reference": str(row.reference), "status": row.status, "history": row.history}
    if row.status in (*ACTIVE_VEHICLE, S.PICKED_UP):
        data["assignment"] = {"vehicle": row.vehicle, "driver": row.driver, "driver_phone": row.driver_phone}
    return data


@never_cache
@api_view(["GET", "POST"])
@permission_classes([AllowAny])
@throttle_classes([IntakeThrottle])
@csrf_protect
def intake(request):
    facility = Facility.objects.filter(pk=settings.AMBULANCE_FACILITY_ID).first()
    if request.method == "GET":
        profile = HospitalProfile.objects.filter(facility=facility).first() if facility else None
        published = profile is not None and settings.PUBLIC_HOSPITAL_PROFILE
        return Response({"enabled": facility is not None, "phone": profile.emergency_phone if profile else "",
                         "address": profile.address if published else "",
                         "hospital_name": profile.name if published else "",
                         "support_24h": bool(facility and settings.AMBULANCE_SUPPORT_24H)})
    if not facility:
        return Response({"detail": "Online ambulance requests are unavailable. Call emergency services."}, status=503)
    data = clean(IntakeForm, request.data)
    token = data.pop("token")
    row, created = AmbulanceRequest.objects.get_or_create(
        tracking_digest=token, defaults={**data, "facility": facility, "reference": uuid4(),
                                         "history": [history_entry(S.RECEIVED)]},
    )
    if row.facility_id != facility.pk:
        return conflict("Request already exists. Check its status.")
    return Response(status_data(row), status=201 if created else 200)


@never_cache
@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([StatusThrottle])
@csrf_protect
def tracking(request):
    digest = clean(TrackingForm, request.data)["token"]
    return Response(status_data(get_object_or_404(AmbulanceRequest, tracking_digest=digest)))


@never_cache
@api_view(["GET"])
def desk(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles=ROLES)
    rows = AmbulanceRequest.objects.filter(facility=facility)
    outstanding = rows.filter(status__in=[S.RECEIVED, S.PENDING]).count()
    if request.query_params.get("summary") == "1":
        return Response({"outstanding": outstanding})
    active = rows.exclude(status__in=[S.PICKED_UP, S.UNAVAILABLE]).order_by("created_at")
    history = rows.filter(status__in=[S.PICKED_UP, S.UNAVAILABLE]).order_by("-created_at")
    return Response({"outstanding": outstanding, "requests": [{
        **status_data(row), "name": row.name, "phone": row.phone, "alternate_phone": row.alternate_phone,
        "address": row.address, "locality": row.locality, "latitude": row.latitude, "longitude": row.longitude,
        "emergency_type": row.emergency_type, "notes": row.notes, "created_at": row.created_at,
        "allowed_statuses": TRANSITIONS.get(row.status, ()),
    } for row in [*active, *history[:100]]]})


@never_cache
@api_view(["POST"])
@transaction.atomic
def update(request, organization_id, facility_id, reference):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles=ROLES)
    data = clean(TransitionForm, request.data)
    Facility.objects.select_for_update().get(pk=facility.pk)
    row = get_object_or_404(AmbulanceRequest.objects.select_for_update(), facility=facility, reference=reference)
    target = data["status"]
    if row.status == target:
        return Response(status_data(row))
    if row.status != data["expected"] or target not in TRANSITIONS.get(row.status, ()):
        return conflict("Status changed or this transition is unavailable. Refresh and try again.")
    fields = ["status", "history"]
    if target == S.ASSIGNED:
        vehicle = data["vehicle"].upper().replace(" ", "").replace("-", "")
        if not vehicle:
            raise serializers.ValidationError({"vehicle": "Enter a vehicle registration."})
        if AmbulanceRequest.objects.filter(facility=facility, vehicle=vehicle, status__in=ACTIVE_VEHICLE).exists():
            return conflict("This ambulance is already assigned to another active request.")
        row.vehicle, row.driver, row.driver_phone = vehicle, data["driver"], data["driver_phone"]
        fields += ["vehicle", "driver", "driver_phone"]
    row.status = target
    row.history = [*row.history, history_entry(target)]
    row.save(update_fields=fields)
    AuditEvent.objects.create(facility=facility, actor=request.user, subject_id=row.pk,
                              action="ambulance.status_changed", details={"status": target})
    return Response(status_data(row))
