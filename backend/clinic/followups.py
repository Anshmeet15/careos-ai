from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .access import facility_scope
from .front_desk import CLINIC_TIME
from .models import Facility, FollowUp, Patient, RoleAssignment
from .workflow import clean, conflict, event

Role = RoleAssignment.Role


class CreateFollowUp(serializers.Serializer):
    patient = serializers.IntegerField(min_value=1)
    assignee = serializers.IntegerField(min_value=1)
    due_date = serializers.DateField()
    reason = serializers.CharField(max_length=240, required=False, allow_blank=True)


class CompleteFollowUp(serializers.Serializer):
    outcome = serializers.CharField(max_length=2000)


def present(row):
    return {
        "id": row.pk, "patient_id": row.patient_id, "patient": row.patient.name,
        "assignee": row.assignee.get_username(), "due_date": row.due_date,
        "visit": row.visit_id, "reason": row.reason, "outcome": row.outcome, "completed_at": row.completed_at,
    }


def visible_followups(request, facility, roles):
    rows = FollowUp.objects.filter(patient__facility=facility).select_related("patient", "assignee")
    if Role.RECEPTION not in roles:
        rows = rows.filter(assignee=request.user)
    return rows


def active_staff(facility):
    return get_user_model().objects.filter(is_active=True, roleassignment__facility=facility).distinct()


@never_cache
@api_view(["GET"])
def assignees(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})
    return Response(list(active_staff(facility).order_by("username").values("id", "username")))


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def collection(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id)
    if request.method == "POST":
        if Role.RECEPTION not in roles:
            raise PermissionDenied()
        data = clean(CreateFollowUp, request.data)
        patient = get_object_or_404(Patient, facility=facility, pk=data.pop("patient"))
        assignee = get_object_or_404(active_staff(facility), pk=data.pop("assignee"))
        row = FollowUp.objects.create(patient=patient, assignee=assignee, **data)
        event(request, facility, "followup.created", row)
        return Response(present(row), status=201)

    today = timezone.localdate(timezone=CLINIC_TIME)
    period = request.query_params.get("view", "today")
    rows = visible_followups(request, facility, roles)
    if period == "completed":
        rows = rows.filter(completed_at__isnull=False).order_by("-completed_at", "-pk")
    else:
        date_filters = {"today": {"due_date": today}, "overdue": {"due_date__lt": today},
                        "upcoming": {"due_date__gt": today}}
        if period not in date_filters:
            raise ValidationError({"view": "Select today, overdue, upcoming or completed."})
        rows = rows.filter(completed_at__isnull=True, **date_filters[period]).order_by("due_date", "pk")
    return Response([present(row) for row in rows])


@never_cache
@api_view(["POST"])
@transaction.atomic
def complete(request, organization_id, facility_id, followup_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id)
    row = get_object_or_404(visible_followups(request, facility, roles).select_for_update(of=("self",)),
                            pk=followup_id)
    outcome = clean(CompleteFollowUp, request.data)["outcome"]
    if row.completed_at:
        if row.outcome == outcome:
            return Response(present(row))
        return conflict("This follow-up has already been completed.")
    row.outcome = outcome
    row.completed_at = timezone.now()
    row.save(update_fields=["outcome", "completed_at"])
    event(request, facility, "followup.completed", row)
    return Response(present(row))


class ReminderChange(serializers.Serializer):
    due_date = serializers.DateField(required=False)


@never_cache
@api_view(["POST"])
@transaction.atomic
def reminder_change(request, organization_id, facility_id, followup_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id,
                                     allowed_roles={Role.RECEPTION, Role.DOCTOR})
    Facility.objects.select_for_update(no_key=True).get(pk=facility.pk)
    rows = FollowUp.objects.select_for_update(of=("self",)).filter(patient__facility=facility, visit__isnull=False)
    if Role.RECEPTION not in roles:
        rows = rows.filter(visit__doctor=request.user)
    row = get_object_or_404(rows, pk=followup_id)
    if row.completed_at:
        return conflict("This follow-up is already closed.")
    data = clean(ReminderChange, request.data)
    if "due_date" not in data:
        row.completed_at, row.outcome = timezone.now(), "Reminder cancelled."
        row.save(update_fields=["completed_at", "outcome"])
        event(request, facility, "followup.cancelled", row)
    else:
        if data["due_date"] < timezone.localdate(timezone=CLINIC_TIME):
            raise ValidationError({"due_date": "Choose today or a later date."})
        row.due_date = data["due_date"]
        row.save(update_fields=["due_date"])
        event(request, facility, "followup.rescheduled", row)
    return Response(present(row))
