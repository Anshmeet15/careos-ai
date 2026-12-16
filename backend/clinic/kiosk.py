import secrets
from zoneinfo import ZoneInfo

from django.core import signing
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .access import facility_scope
from .automation_queue import cancel_pending
from .models import AuditEvent, CheckInPass, Department, Facility, RoleAssignment, Visit, WorkflowRule
from .smart_opd import assign_token
from .workflow import clean, event, visits_at

Role = RoleAssignment.Role
IST = ZoneInfo("Asia/Kolkata")
STATION_SALT = "careos.station.v1"
STATION_SECONDS = 12 * 60 * 60


class StationInput(serializers.Serializer):
    mode = serializers.ChoiceField(choices=["kiosk", "display"])
    department = serializers.IntegerField(min_value=1, required=False)
    room = serializers.CharField(max_length=60, allow_blank=True, default="")

    def validate(self, data):
        if data["mode"] == "display" and "department" not in data:
            raise ValidationError({"department": "Select a queue for this display."})
        return data


class StationProof(serializers.Serializer):
    station = serializers.CharField(max_length=512)


class CheckInInput(StationProof):
    reference = serializers.RegexField(r"^[A-Za-z0-9_-]{24}$")
    birth_date = serializers.DateField()


def verify_station(data, mode, organization_id, facility_id):
    try:
        ticket = signing.loads(data["station"], salt=STATION_SALT, max_age=STATION_SECONDS)
    except signing.BadSignature as error:
        raise PermissionDenied("This station link is invalid or expired. Ask staff to reopen it.") from error
    if ticket["scope"] != [organization_id, facility_id, mode]:
        raise PermissionDenied("This station link does not match this facility or display.")
    return ticket


def today():
    return timezone.localdate(timezone=IST)


@never_cache
@api_view(["POST"])
def station(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION, Role.ADMIN})
    data = clean(StationInput, request.data)
    department = get_object_or_404(Department, facility=facility, pk=data["department"]) if "department" in data else None
    if department and data["mode"] == "kiosk":
        raise ValidationError({"department": "Kiosk links are facility-wide."})
    ticket = signing.dumps({"scope": [organization_id, facility_id, data["mode"]],
                            "department": department.pk if department else None, "room": data["room"]}, salt=STATION_SALT)
    event(request, facility, f"opd.{data['mode']}_station_created", department or facility)
    return Response({"station": ticket})


@never_cache
@api_view(["POST"])
@transaction.atomic
def pass_issue(request, organization_id, facility_id, visit_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})
    visit = get_object_or_404(visits_at(facility).select_for_update(of=("self",)), pk=visit_id,
                             status=Visit.Status.BOOKED, walk_in=False)
    regenerate = request.data.get("reset") is True
    record, created = CheckInPass.objects.get_or_create(visit=visit, defaults={"reference": secrets.token_urlsafe(18)})
    if regenerate and not created:
        record.reference = secrets.token_urlsafe(18)
        record.failed_attempts = 0
        record.save(update_fields=["reference", "failed_attempts"])
    if created or regenerate:
        event(request, facility, "opd.check_in_pass_issued", visit)
    return Response({"reference": record.reference})


@never_cache
@api_view(["POST"])
@permission_classes([AllowAny])
@transaction.atomic
def check_in(request, organization_id, facility_id):
    data = clean(CheckInInput, request.data)
    verify_station(data, "kiosk", organization_id, facility_id)
    record = CheckInPass.objects.filter(reference=data["reference"], visit__patient__facility_id=facility_id,
                                        visit__patient__facility__organization_id=organization_id).first()
    denied = {"detail": "Check-in could not be verified. Please see reception."}
    if not record:
        return Response(denied, status=400)
    Facility.objects.select_for_update(no_key=True).get(pk=facility_id, organization_id=organization_id)
    visit = Visit.objects.select_for_update(of=("self",)).select_related("patient", "department").get(pk=record.visit_id)
    record.refresh_from_db()
    if (record.reference != data["reference"] or record.failed_attempts >= 5
            or timezone.localdate(visit.scheduled_at, IST) != today()
            or visit.status in [Visit.Status.CANCELLED, Visit.Status.NO_SHOW]):
        return Response(denied, status=400)
    if visit.patient.birth_date != data["birth_date"]:
        record.failed_attempts += 1
        record.save(update_fields=["failed_attempts"])
        return Response(denied, status=400)
    if not visit.checked_in_at:
        if visit.status != Visit.Status.BOOKED:
            return Response(denied, status=400)
        visit.status, visit.checked_in_at = Visit.Status.WAITING, timezone.now()
        visit.save(update_fields=["status", "checked_in_at"])
        assign_token(visit)
        cancel_pending(visit, WorkflowRule.Trigger.CONFIRMATION, WorkflowRule.Trigger.REMINDER)
        AuditEvent.objects.create(facility_id=facility_id, action="opd.kiosk_checked_in", subject_id=visit.pk)
    return Response({"token": f"V-{visit.pk}", "queue": visit.department.name})


@never_cache
@api_view(["POST"])
@permission_classes([AllowAny])
def display(request, organization_id, facility_id):
    data = clean(StationProof, request.data)
    ticket = verify_station(data, "display", organization_id, facility_id)
    department = get_object_or_404(Department, pk=ticket["department"], facility_id=facility_id,
                                    facility__organization_id=organization_id)
    rows = Visit.objects.filter(department=department, patient__facility_id=facility_id,
                                status__in=[Visit.Status.WAITING, Visit.Status.CONSULTATION])
    return Response({"queue": department.name, "tokens": [
        {"token": f"V-{visit_id}", "room": ticket["room"] or department.name, "status": "In consultation" if state == Visit.Status.CONSULTATION else "Waiting"}
        for visit_id, state in rows.order_by("checked_in_at", "pk").values_list("pk", "status")[:30]
    ]})
