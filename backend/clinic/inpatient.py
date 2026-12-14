from django.db import transaction
from django.db.models import Exists, OuterRef
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .access import facility_scope
from .automation_queue import schedule
from .models import (
    Admission, AuditEvent, Bed, BedTurnover, Bill, DischargeTask, EncounterInvoice, Facility, RoleAssignment, Visit, WorkflowRule,
)
from .workflow import clean, conflict

ELIGIBLE = {Visit.Status.WAITING, Visit.Status.CONSULTATION, Visit.Status.COMPLETE}


class BedForm(serializers.Serializer):
    room = serializers.CharField(max_length=60, allow_blank=True, default="")
    ward = serializers.CharField(max_length=100)
    label = serializers.CharField(max_length=60)


class AdmitForm(serializers.Serializer):
    visit = serializers.IntegerField(min_value=1)
    bed = serializers.IntegerField(min_value=1)


class ChangeForm(serializers.Serializer):
    action = serializers.ChoiceField(choices=["transfer", "discharge"])
    version = serializers.IntegerField(min_value=1)
    bed = serializers.IntegerField(min_value=1, required=False)

    def validate(self, data):
        if (data["action"] == "transfer") != ("bed" in data):
            raise serializers.ValidationError({"bed": "Provide a destination bed for a transfer."})
        return data


def scope(request, organization_id, facility_id):
    role = RoleAssignment.Role
    facility, _ = facility_scope(request.user, organization_id, facility_id,
                                 allowed_roles={role.ADMIN, role.INPATIENT})
    return facility


def facility_lock(facility):
    Facility.objects.select_for_update(no_key=True).get(pk=facility.pk)


def audit(request, facility, action, subject, **details):
    AuditEvent.objects.create(actor=request.user, facility=facility, action=action,
                              subject_id=subject.pk, details=details)


def present(row):
    return {
        "id": row.pk, "visit": row.visit_id, "patient": row.patient.name,
        "bed": row.bed_id, "bed_label": row.bed.label, "ward": row.bed.ward,
        "admitted_at": row.admitted_at, "discharged_at": row.discharged_at, "version": row.version,
    }


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def beds(request, organization_id, facility_id):
    facility = scope(request, organization_id, facility_id)
    if request.method == "POST":
        data = clean(BedForm, request.data)
        room = data.pop("room")
        bed, created = Bed.objects.get_or_create(facility=facility, **data, defaults={"room": room})
        if room and room != bed.room:
            return conflict("This bed already exists. Verify the room before assigning.")
        if created:
            audit(request, facility, "ipd.bed_added", bed)
        return Response({"id": bed.pk, "ward": bed.ward, "label": bed.label}, status=201 if created else 200)
    occupied = Admission.objects.filter(bed_id=OuterRef("pk"), discharged_at__isnull=True)
    turnover = BedTurnover.objects.filter(bed_id=OuterRef("pk")).exclude(status=BedTurnover.Status.READY)
    rows = Bed.objects.filter(facility=facility).annotate(occupied=Exists(occupied), needs_cleaning=Exists(turnover))
    return Response(list(rows.order_by("ward", "label", "pk").values("id", "ward", "room", "label", "occupied", "needs_cleaning")))


@never_cache
@api_view(["GET"])
def visits(request, organization_id, facility_id):
    facility = scope(request, organization_id, facility_id)
    active = Admission.objects.filter(patient_id=OuterRef("patient_id"), discharged_at__isnull=True)
    rows = Visit.objects.filter(patient__facility=facility, status__in=ELIGIBLE, admission__isnull=True)
    return Response(list(rows.filter(~Exists(active)).order_by("-pk").values("id", "patient__name")[:100]))


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def admissions(request, organization_id, facility_id):
    facility = scope(request, organization_id, facility_id)
    rows = Admission.objects.filter(patient__facility=facility).select_related("patient", "bed")
    if request.method == "GET":
        active = rows.filter(discharged_at__isnull=True).order_by("-pk")
        recent = rows.filter(discharged_at__isnull=False).order_by("-discharged_at", "-pk")[:50]
        return Response({"active": [present(row) for row in active], "recent": [present(row) for row in recent]})
    data = clean(AdmitForm, request.data)
    facility_lock(facility)
    visit = get_object_or_404(Visit.objects.select_related("patient").select_for_update(of=("self",)),
                             pk=data["visit"], patient__facility=facility)
    bed = get_object_or_404(Bed, pk=data["bed"], facility=facility)
    prior = rows.filter(visit=visit).first()
    if prior:
        if prior.bed_id == bed.pk and prior.version == 1:
            return Response(present(prior))
        return conflict("This visit already has an admission record.")
    if visit.status not in ELIGIBLE:
        return conflict("Check in the visit before admitting the patient.")
    if rows.filter(patient=visit.patient, discharged_at__isnull=True).exists():
        return conflict("This patient already has an active admission.")
    if rows.filter(bed=bed, discharged_at__isnull=True).exists():
        return conflict("This bed is occupied. Choose an available bed.")
    if BedTurnover.objects.filter(bed=bed).exclude(status=BedTurnover.Status.READY).exists():
        return conflict("This bed has not been cleared by housekeeping.")
    row = Admission.objects.create(visit=visit, patient=visit.patient, bed=bed)
    audit(request, facility, "ipd.admitted", row, bed_id=bed.pk)
    return Response(present(row), status=201)


@never_cache
@api_view(["POST"])
@transaction.atomic
def change(request, organization_id, facility_id, admission_id):
    facility = scope(request, organization_id, facility_id)
    data = clean(ChangeForm, request.data)
    facility_lock(facility)
    rows = Admission.objects.filter(patient__facility=facility).select_related("patient", "bed")
    row = get_object_or_404(rows, pk=admission_id)
    if row.discharged_at or row.version != data["version"]:
        return conflict("Refresh admissions. This admission has changed or has been discharged.")
    previous = row.bed_id
    row.version += 1
    if data["action"] == "transfer":
        bed = get_object_or_404(Bed, pk=data["bed"], facility=facility)
        if bed.pk == previous or rows.filter(bed=bed, discharged_at__isnull=True).exists():
            return conflict("Choose a different available bed.")
        if BedTurnover.objects.filter(bed=bed).exclude(status=BedTurnover.Status.READY).exists():
            return conflict("This bed has not been cleared by housekeeping.")
        row.bed = bed
        action = "ipd.transferred"
    else:
        checklist = row.dischargetask_set.all()
        if checklist.exists() and (checklist.count() != len(DischargeTask.Task.choices) or
                                    checklist.filter(completed_at__isnull=True).exists()):
            return conflict("Complete all discharge checklist tasks before releasing the bed.")
        row.discharged_at = timezone.now()
        action = "ipd.discharged"
    row.save(update_fields=["version", "bed", "discharged_at"])
    if data["action"] == "discharge":
        task = BedTurnover.objects.create(bed=row.bed, admission=row)
        audit(request, facility, "housekeeping.task_created", task)
        schedule(facility, row.visit, WorkflowRule.Trigger.DISCHARGE)
    audit(request, facility, action, row, previous_bed_id=previous, bed_id=row.bed_id)
    return Response(present(row))


class ChecklistInput(serializers.Serializer):
    task = serializers.ChoiceField(choices=DischargeTask.Task.choices)
    owner = serializers.IntegerField(min_value=1)
    complete = serializers.BooleanField(default=False)
    detail = serializers.CharField(max_length=240, allow_blank=True, default="")


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def checklist(request, organization_id, facility_id, admission_id):
    facility = scope(request, organization_id, facility_id)
    if request.method == "POST":
        facility_lock(facility)
    admission = get_object_or_404(Admission, pk=admission_id, patient__facility=facility, bed__facility=facility)
    staff = RoleAssignment.objects.filter(facility=facility, user__is_active=True)
    if request.method == "POST":
        if admission.discharged_at:
            return conflict("This admission has already been discharged.")
        data = clean(ChecklistInput, request.data)
        owner = staff.filter(user_id=data["owner"]).first()
        if not owner:
            raise serializers.ValidationError({"owner": "Choose an active member of this facility."})
        task = data["task"]
        complete = data["complete"]
        if complete and task == DischargeTask.Task.BILLING:
            has_bill = (EncounterInvoice.objects.filter(admission=admission, issued_at__isnull=False).exists()
                        or Bill.objects.filter(visit=admission.visit).exists())
            if not has_bill:
                return conflict("Issue the invoice or bill before completing final billing.")
        if complete and task == DischargeTask.Task.FOLLOW_UP and not Visit.objects.filter(
            patient=admission.patient, status=Visit.Status.BOOKED, scheduled_at__gte=timezone.now(),
        ).exists():
            return conflict("Book a follow-up appointment before marking this task complete.")
        row, _ = DischargeTask.objects.update_or_create(admission=admission, task=task, defaults={
            "owner": owner.user, "completed_at": timezone.now() if complete else None, "detail": data["detail"],
        })
        audit(request, facility, "ipd.discharge_task_updated", row, task=task, complete=complete, owner=owner.user_id)
    items = {row.task: row for row in admission.dischargetask_set.all()}
    return Response({
        "staff": list(staff.order_by("user__username").values("user_id", "user__username").distinct()),
        "tasks": [{"task": kind, "label": label, "owner": items[kind].owner_id if kind in items else None,
                   "completed_at": items[kind].completed_at if kind in items else None,
                   "detail": items[kind].detail if kind in items else ""}
                  for kind, label in DischargeTask.Task.choices],
    })
