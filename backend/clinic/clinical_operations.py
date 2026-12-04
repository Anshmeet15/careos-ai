from uuid import uuid4

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .access import facility_scope
from .inpatient import facility_lock
from .models import (
    Admission, ConsentRecord, ConsentTemplate, Department, EquipmentAsset, EquipmentTicket, RoleAssignment,
    TheatreBooking, TheatreRoom, TransportRequest, Visit,
)
from .private_upload import download, evidence_bytes
from .shift_operations import staff_list, team
from .workflow import clean, conflict, event, visits_at

Role = RoleAssignment.Role
ASSET_MANAGERS = {Role.ADMIN, Role.BIOMEDICAL}
THEATRE_MANAGERS = {Role.ADMIN, Role.THEATRE}
CONSENT_TEAM = {Role.CONSENT, Role.DOCTOR, Role.REVIEWER}
TRANSPORT_REQUESTERS = {Role.ADMIN, Role.INPATIENT, Role.RECEPTION}
TRANSPORT_TEAM = TRANSPORT_REQUESTERS | {Role.TRANSPORT}


class AssetForm(serializers.ModelSerializer):
    department = serializers.IntegerField(min_value=1)

    class Meta:
        model = EquipmentAsset
        fields = ("asset_id", "name", "department", "location", "service_due")


class IssueForm(serializers.Serializer):
    description = serializers.CharField(max_length=1000)


class ServiceForm(serializers.Serializer):
    technician = serializers.IntegerField(min_value=1, required=False)
    maintenance_date = serializers.DateField()
    resolution = serializers.CharField(max_length=500, allow_blank=True, default="")
    next_due = serializers.DateField(required=False)


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def equipment(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id)
    rows = EquipmentAsset.objects.filter(facility=facility).select_related("department")
    if request.method == "POST":
        if not roles & ASSET_MANAGERS:
            raise PermissionDenied()
        values = clean(AssetForm, request.data)
        facility_lock(facility)
        department = get_object_or_404(Department, facility=facility, pk=values.pop("department"))
        row, created = EquipmentAsset.objects.get_or_create(facility=facility, asset_id=values.pop("asset_id"),
                                                             defaults={**values, "department": department})
        if not created:
            return conflict("This asset identifier already exists.")
        event(request, facility, "equipment.asset_added", row)
        return Response({"id": row.pk}, status=201)
    return Response({"assets": [{"id": row.pk, "asset_id": row.asset_id, "name": row.name,
        "department": row.department.name, "location": row.location, "service_due": row.service_due,
        "operational": row.operational, "overdue": row.service_due < timezone.localdate()}
        for row in rows.order_by("service_due", "pk")[:250]], "may_manage": bool(roles & ASSET_MANAGERS)})


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def equipment_ticket(request, organization_id, facility_id, asset_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id)
    asset = get_object_or_404(EquipmentAsset, facility=facility, pk=asset_id)
    if request.method == "POST":
        values = clean(IssueForm, request.data)
        facility_lock(facility)
        row = EquipmentTicket.objects.create(asset=asset, reporter=request.user, **values)
        asset.operational = False
        asset.save(update_fields=["operational"])
        event(request, facility, "equipment.breakdown_reported", row)
        return Response({"id": row.pk}, status=201)
    if not roles & ASSET_MANAGERS:
        raise PermissionDenied()
    rows = EquipmentTicket.objects.filter(asset=asset).select_related("reporter", "technician").order_by("-pk")
    return Response({"technicians": staff_list(team(facility, {Role.BIOMEDICAL})), "tickets": [
        {"id": row.pk, "description": row.description, "reporter": row.reporter.get_username(),
         "technician": row.technician.get_username() if row.technician else None, "maintenance_date": row.maintenance_date,
         "resolution": row.resolution, "completed_at": row.completed_at}
        for row in rows[:100]
    ]})


@never_cache
@api_view(["POST"])
@transaction.atomic
def service(request, organization_id, facility_id, ticket_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles=ASSET_MANAGERS)
    facility_lock(facility)
    row = get_object_or_404(EquipmentTicket.objects.select_for_update(of=("self",)).select_related("asset"),
                            asset__facility=facility, pk=ticket_id)
    if row.completed_at:
        return conflict("This service ticket is closed.")
    data = clean(ServiceForm, request.data)
    if "technician" in data:
        technician = get_object_or_404(team(facility, {Role.BIOMEDICAL}).values("user_id").distinct(),
                                       user_id=data["technician"])
        row.technician_id = technician["user_id"]
    if not row.technician_id:
        raise ValidationError({"technician": "Assign a technician."})
    row.maintenance_date = data["maintenance_date"]
    row.resolution = data["resolution"]
    if "next_due" in data:
        if not row.resolution or row.maintenance_date > timezone.localdate() or data["next_due"] < row.maintenance_date:
            raise ValidationError({"resolution": "Record completed work, a valid service date, and the next due date."})
        row.completed_at = timezone.now()
        row.asset.operational = not EquipmentTicket.objects.filter(asset=row.asset, completed_at__isnull=True).exclude(pk=row.pk).exists()
        row.asset.service_due = data["next_due"]
        row.asset.save(update_fields=["operational", "service_due"])
    row.save(update_fields=["technician", "maintenance_date", "resolution", "completed_at"])
    event(request, facility, "equipment.service_completed" if row.completed_at else "equipment.maintenance_scheduled", row)
    return Response({"id": row.pk})


class TheatreInput(serializers.Serializer):
    theatre = serializers.IntegerField(min_value=1)
    visit = serializers.IntegerField(min_value=1)
    admission = serializers.IntegerField(min_value=1, required=False)
    surgeon = serializers.IntegerField(min_value=1)
    anaesthetist = serializers.IntegerField(min_value=1)
    equipment = serializers.ListField(child=serializers.IntegerField(min_value=1), default=list, max_length=20)
    procedure = serializers.CharField(max_length=150)
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField()
    preop_ready = serializers.BooleanField(default=False)

    def validate(self, values):
        if values["starts_at"] >= values["ends_at"]:
            raise ValidationError({"ends_at": "End must be after the start."})
        if values["surgeon"] == values["anaesthetist"]:
            raise ValidationError({"anaesthetist": "Select a different clinician for anaesthesia."})
        return values


class TheatreUpdate(serializers.Serializer):
    action = serializers.ChoiceField(choices=["reschedule", "cancel", "postpone", "checklist"])
    starts_at = serializers.DateTimeField(required=False)
    ends_at = serializers.DateTimeField(required=False)
    reason = serializers.CharField(max_length=500, required=False)
    preop_ready = serializers.BooleanField(required=False)

    def validate(self, values):
        if values["action"] == "checklist":
            if "preop_ready" not in values:
                raise ValidationError({"preop_ready": "Select a checklist status."})
        elif not values.get("reason"):
            raise ValidationError({"reason": "Record a reason for this schedule change."})
        if values["action"] == "reschedule" and (
            "starts_at" not in values or "ends_at" not in values or values["starts_at"] >= values["ends_at"]
        ):
            raise ValidationError({"ends_at": "Provide a valid start and end time."})
        return values


class RoomInput(serializers.Serializer):
    name = serializers.CharField(max_length=100)


def overlapping(rows, *, opening, closing, theatre, clinicians, patient, equipment_ids, skip=None):
    candidates = rows.filter(status=TheatreBooking.Status.BOOKED, starts_at__lt=closing, ends_at__gt=opening)
    if skip:
        candidates = candidates.exclude(pk=skip)
    return candidates.filter(Q(theatre=theatre) | Q(surgeon_id__in=clinicians) | Q(anaesthetist_id__in=clinicians)
                             | Q(visit__patient=patient) | Q(equipment__in=equipment_ids)).exists()


def theatre_scope(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id,
                                     allowed_roles=THEATRE_MANAGERS | {Role.DOCTOR})
    rows = TheatreBooking.objects.filter(theatre__facility=facility, visit__patient__facility=facility)
    if not roles & THEATRE_MANAGERS:
        rows = rows.filter(Q(surgeon=request.user) | Q(anaesthetist=request.user))
    return facility, roles, rows


@never_cache
@api_view(["POST"])
@transaction.atomic
def rooms(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.ADMIN})
    room, created = TheatreRoom.objects.get_or_create(facility=facility, **clean(RoomInput, request.data))
    if created:
        event(request, facility, "theatre.room_added", room)
    return Response({"id": room.pk}, status=201 if created else 200)


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def theatre(request, organization_id, facility_id):
    facility, roles, rows = theatre_scope(request, organization_id, facility_id)
    managers = bool(roles & THEATRE_MANAGERS)
    clinicians = team(facility, {Role.DOCTOR})
    if request.method == "POST":
        if not managers:
            raise PermissionDenied()
        facility_lock(facility)
        data = clean(TheatreInput, request.data)
        room = get_object_or_404(TheatreRoom, pk=data.pop("theatre"), facility=facility)
        visit = get_object_or_404(visits_at(facility), pk=data.pop("visit"))
        admission = get_object_or_404(Admission, pk=data.pop("admission"), visit=visit, bed__facility=facility) if "admission" in data else None
        surgeon = get_object_or_404(clinicians, user_id=data.pop("surgeon"))
        anaesthetist = get_object_or_404(clinicians, user_id=data.pop("anaesthetist"))
        asset_ids = set(data.pop("equipment"))
        assets = EquipmentAsset.objects.filter(facility=facility, pk__in=asset_ids, operational=True)
        if assets.count() != len(asset_ids):
            raise ValidationError({"equipment": "Choose available equipment from this facility."})
        if overlapping(rows, opening=data["starts_at"], closing=data["ends_at"], theatre=room,
                       clinicians=[surgeon.user_id, anaesthetist.user_id], patient=visit.patient, equipment_ids=asset_ids):
            return conflict("The theatre, care team, equipment, or patient is already booked for that time.")
        row = TheatreBooking.objects.create(theatre=room, visit=visit, admission=admission,
                                             surgeon=surgeon.user, anaesthetist=anaesthetist.user, **data)
        row.equipment.set(assets)
        event(request, facility, "theatre.booked", row)
        return Response({"id": row.pk}, status=201)
    calendar = rows.select_related("theatre", "visit__patient", "surgeon", "anaesthetist").prefetch_related("equipment")
    records = ConsentRecord.objects.filter(procedure_id=OuterRef("pk"), withdrawn_at__isnull=True)
    calendar = calendar.annotate(has_consent=Exists(records)).order_by("starts_at", "pk")
    return Response({"may_manage": managers, "may_add_room": Role.ADMIN in roles,
        "rooms": list(TheatreRoom.objects.filter(facility=facility).order_by("name").values("id", "name")),
        "staff": staff_list(clinicians) if managers else [],
        "equipment": list(EquipmentAsset.objects.filter(facility=facility, operational=True).values("id", "name")) if managers else [],
        "visits": list(visits_at(facility).exclude(status__in=[Visit.Status.CANCELLED, Visit.Status.NO_SHOW])
                       .order_by("-pk").values("id", "patient__name", "admission__id")[:100]) if managers else [],
        "bookings": [{"id": row.pk, "theatre": row.theatre.name, "visit": row.visit_id, "procedure": row.procedure,
            "patient": row.visit.patient.name, "surgeon": row.surgeon.get_username(), "anaesthetist": row.anaesthetist.get_username(),
            "equipment": [asset.name for asset in row.equipment.all()], "starts_at": row.starts_at, "ends_at": row.ends_at,
            "status": row.get_status_display(), "preop_ready": row.preop_ready,
            "consent": "Recorded" if row.has_consent else "Missing or withdrawn", "reason": row.reason}
            for row in calendar[:150]],
    })


@never_cache
@api_view(["POST"])
@transaction.atomic
def theatre_change(request, organization_id, facility_id, booking_id):
    facility, roles, rows = theatre_scope(request, organization_id, facility_id)
    if not roles & THEATRE_MANAGERS:
        raise PermissionDenied()
    facility_lock(facility)
    row = get_object_or_404(rows.select_for_update(of=("self",)).select_related("visit__patient", "theatre"), pk=booking_id)
    if row.status == TheatreBooking.Status.CANCELLED:
        return conflict("This booking was cancelled.")
    values = clean(TheatreUpdate, request.data)
    action = values["action"]
    if action == "checklist":
        row.preop_ready = values["preop_ready"]
    else:
        row.reason = values["reason"]
        if action == "reschedule":
            assets = list(row.equipment.values_list("pk", flat=True))
            if row.equipment.filter(operational=False).exists() or overlapping(
                rows, opening=values["starts_at"], closing=values["ends_at"], theatre=row.theatre,
                clinicians=[row.surgeon_id, row.anaesthetist_id], patient=row.visit.patient, equipment_ids=assets, skip=row.pk,
            ):
                return conflict("The requested theatre slot or equipment is unavailable.")
            row.starts_at, row.ends_at = values["starts_at"], values["ends_at"]
            row.status = TheatreBooking.Status.BOOKED
        else:
            row.status = TheatreBooking.Status.CANCELLED if action == "cancel" else TheatreBooking.Status.POSTPONED
    row.save(update_fields=["preop_ready", "reason", "starts_at", "ends_at", "status"])
    event(request, facility, f"theatre.{action}", row)
    return Response({"id": row.pk})


class TemplateInput(serializers.Serializer):
    title = serializers.CharField(max_length=120)
    language = serializers.CharField(max_length=30)
    body = serializers.CharField(max_length=8000)


class ConsentInput(serializers.Serializer):
    visit = serializers.IntegerField(min_value=1)
    procedure = serializers.IntegerField(min_value=1, required=False)
    template = serializers.IntegerField(min_value=1)
    signer = serializers.CharField(max_length=150)
    relationship = serializers.CharField(max_length=80, allow_blank=True, default="")
    signed_at = serializers.DateTimeField()
    evidence = serializers.FileField()

    def validate_signed_at(self, value):
        if value > timezone.now():
            raise ValidationError("Enter the actual signing time, which cannot be in the future.")
        return value


class ReasonInput(serializers.Serializer):
    reason = serializers.CharField(max_length=500)


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def templates(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles=CONSENT_TEAM | {Role.ADMIN})
    rows = ConsentTemplate.objects.filter(facility=facility)
    if request.method == "POST":
        if Role.ADMIN not in roles:
            raise PermissionDenied()
        facility_lock(facility)
        data = clean(TemplateInput, request.data)
        latest = rows.filter(title=data["title"], language=data["language"]).order_by("-version").first()
        row = ConsentTemplate.objects.create(facility=facility, version=(latest.version if latest else 0) + 1, **data)
        event(request, facility, "consent.template_created", row)
        return Response({"id": row.pk}, status=201)
    if Role.ADMIN not in roles:
        rows = rows.filter(approved_at__isnull=False)
    return Response(list(rows.order_by("title", "language", "-version").values(
        "id", "title", "language", "version", "body", "approved_at",
    )))


@never_cache
@api_view(["POST"])
@transaction.atomic
def approve_template(request, organization_id, facility_id, template_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.ADMIN})
    row = get_object_or_404(ConsentTemplate.objects.select_for_update(), facility=facility, pk=template_id)
    if not row.approved_at:
        row.approved_at, row.approved_by = timezone.now(), request.user
        row.save(update_fields=["approved_at", "approved_by"])
        event(request, facility, "consent.template_approved", row)
    return Response({"id": row.pk})


def consent_scope(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles=CONSENT_TEAM)
    visits = visits_at(facility)
    if not roles & {Role.CONSENT, Role.REVIEWER}:
        visits = visits.filter(doctor=request.user)
    return facility, visits, ConsentRecord.objects.filter(visit__in=visits)


@never_cache
@api_view(["GET", "POST"])
def consents(request, organization_id, facility_id):
    facility, visits, rows = consent_scope(request, organization_id, facility_id)
    if request.method == "POST":
        data = clean(ConsentInput, request.data)
        content, ext, mime = evidence_bytes(data.pop("evidence"))
        visit = get_object_or_404(visits, pk=data.pop("visit"))
        procedure = get_object_or_404(TheatreBooking, pk=data.pop("procedure"), visit=visit,
                                      theatre__facility=facility) if "procedure" in data else None
        template = get_object_or_404(ConsentTemplate, facility=facility, pk=data.pop("template"), approved_at__isnull=False)
        name = default_storage.save(f"consent/{uuid4().hex}.{ext}", ContentFile(content))
        try:
            with transaction.atomic():
                row = ConsentRecord.objects.create(visit=visit, procedure=procedure, template=template,
                                                    recorded_by=request.user, evidence=name, mime=mime, **data)
                event(request, facility, "consent.signed_recorded", row)
        except Exception:
            default_storage.delete(name)
            raise
        return Response({"id": row.pk}, status=201)
    return Response({
        "setup": "Digital signature provider awaiting setup",
        "visits": list(visits.order_by("-pk").values("id", "patient__name")[:100]),
        "procedures": list(TheatreBooking.objects.filter(visit__in=visits, theatre__facility=facility)
                           .order_by("-pk").values("id", "visit_id", "procedure")[:100]),
        "records": [{"id": row.pk, "visit": row.visit_id, "patient": row.visit.patient.name,
                     "template": row.template.title, "version": row.template.version, "language": row.template.language,
                     "signer": row.signer, "relationship": row.relationship, "signed_at": row.signed_at,
                     "withdrawn_at": row.withdrawn_at, "withdrawal_reason": row.withdrawal_reason}
                    for row in rows.select_related("template", "visit__patient").order_by("-pk")[:150]],
    })


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def consent_record(request, organization_id, facility_id, record_id):
    facility, _, rows = consent_scope(request, organization_id, facility_id)
    row = get_object_or_404(rows.select_for_update(of=("self",)), pk=record_id)
    if request.method == "GET":
        response = download(row.evidence, row.mime)
        event(request, facility, "consent.evidence_downloaded", row)
        return response
    if not row.withdrawn_at:
        row.withdrawal_reason = clean(ReasonInput, request.data)["reason"]
        row.withdrawn_at, row.withdrawn_by = timezone.now(), request.user
        row.save(update_fields=["withdrawal_reason", "withdrawn_at", "withdrawn_by"])
        event(request, facility, "consent.withdrawn", row)
    return Response({"id": row.pk})


class TransportInput(serializers.Serializer):
    department = serializers.IntegerField(min_value=1)
    visit = serializers.IntegerField(min_value=1, required=False)
    mode = serializers.ChoiceField(choices=[key for key, _ in TransportRequest._meta.get_field("mode").choices])
    pickup = serializers.CharField(max_length=120)
    destination = serializers.CharField(max_length=120)
    requested_at = serializers.DateTimeField()


class TransportAction(serializers.Serializer):
    action = serializers.ChoiceField(choices=["assign", "pickup", "arrive", "cancel"])
    assignee = serializers.IntegerField(min_value=1, required=False)
    reason = serializers.CharField(max_length=240, required=False)


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def transport(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles=TRANSPORT_TEAM)
    manages = bool(roles & TRANSPORT_REQUESTERS)
    rows = TransportRequest.objects.filter(facility=facility).select_related("department", "assignee")
    if request.method == "POST":
        if not manages:
            raise PermissionDenied()
        data = clean(TransportInput, request.data)
        department = get_object_or_404(Department, facility=facility, pk=data.pop("department"))
        visit = get_object_or_404(Visit, patient__facility=facility, pk=data.pop("visit")) if "visit" in data else None
        row = TransportRequest.objects.create(facility=facility, department=department, visit=visit, requester=request.user, **data)
        event(request, facility, "transport.requested", row)
        return Response({"id": row.pk}, status=201)
    if not manages:
        rows = rows.filter(assignee=request.user)
    return Response({"may_manage": manages, "staff": staff_list(team(facility, {Role.TRANSPORT})) if manages else [],
                     "tasks": [{"id": row.pk, "mode": row.get_mode_display(), "pickup": row.pickup, "destination": row.destination,
                                "status": row.status, "status_label": row.get_status_display(), "requested_at": row.requested_at,
                                "department": row.department.name, "visit": row.visit_id,
                                "assignee": row.assignee.get_username() if row.assignee else None,
                                "reason": row.cancellation_reason}
                               for row in rows.order_by("requested_at", "pk")[:150]]})


@never_cache
@api_view(["POST"])
@transaction.atomic
def transport_change(request, organization_id, facility_id, task_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles=TRANSPORT_TEAM)
    row = get_object_or_404(TransportRequest.objects.select_for_update(), facility=facility, pk=task_id)
    data = clean(TransportAction, request.data)
    action = data["action"]
    status = TransportRequest.Status
    if action in {"assign", "cancel"}:
        if not roles & TRANSPORT_REQUESTERS:
            raise PermissionDenied()
        if action == "assign" and row.status in {status.REQUESTED, status.ASSIGNED}:
            owner = get_object_or_404(team(facility, {Role.TRANSPORT}).values("user_id").distinct(), user_id=data.get("assignee"))
            row.assignee_id, row.status = owner["user_id"], status.ASSIGNED
        elif action == "cancel" and row.status in {status.REQUESTED, status.ASSIGNED, status.PICKED_UP}:
            if not data.get("reason"):
                raise ValidationError({"reason": "Enter a cancellation reason."})
            row.cancellation_reason, row.status = data["reason"], status.CANCELLED
        else:
            return conflict("The transport request is already closed or underway.")
    else:
        if row.assignee_id != request.user.pk or Role.TRANSPORT not in roles:
            raise PermissionDenied()
        if action == "pickup" and row.status == status.ASSIGNED:
            row.status = status.PICKED_UP
        elif action == "arrive" and row.status == status.PICKED_UP:
            row.status = status.ARRIVED
        else:
            return conflict("This transport step is not available.")
    row.save(update_fields=["assignee", "status", "cancellation_reason"])
    event(request, facility, f"transport.{action}", row)
    return Response({"id": row.pk, "status": row.status})
