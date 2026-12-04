from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from .access import facility_scope
from .inpatient import facility_lock
from .models import Bed, BedTurnover, Department, Handover, RoleAssignment
from .workflow import clean, conflict, event

Role = RoleAssignment.Role
HANDOVER_ROLES = {Role.ADMIN, Role.RECEPTION, Role.INPATIENT, Role.DOCTOR, Role.REVIEWER}
HOUSEKEEPING_ROLES = {Role.ADMIN, Role.HOUSEKEEPING, Role.INPATIENT}
IST = ZoneInfo("Asia/Kolkata")


class HandoverForm(serializers.Serializer):
    department = serializers.IntegerField(min_value=1)
    ward = serializers.CharField(max_length=100, allow_blank=True, default="")
    shift = serializers.ChoiceField(choices=Handover.Shift.choices)
    shift_date = serializers.DateField()
    owner = serializers.IntegerField(min_value=1)
    title = serializers.CharField(max_length=150)
    notes = serializers.CharField(max_length=1000, allow_blank=True, default="")
    due_at = serializers.DateTimeField()


class HandoverFilter(serializers.Serializer):
    department = serializers.IntegerField(min_value=1, required=False)
    ward = serializers.CharField(max_length=100, required=False)
    shift = serializers.ChoiceField(choices=Handover.Shift.choices, required=False)
    date = serializers.DateField(required=False)


class HandoverAction(serializers.Serializer):
    action = serializers.ChoiceField(choices=["acknowledge", "complete"])


class TurnoverAction(serializers.Serializer):
    action = serializers.ChoiceField(choices=["assign", "start", "ready"])
    assignee = serializers.IntegerField(min_value=1, required=False)


def team(facility, roles):
    return RoleAssignment.objects.filter(facility=facility, role__in=roles, user__is_active=True)


def staff_list(roles):
    return list(roles.order_by("user__username").values("user_id", "user__username").distinct())


def present_handover(row, roles, user):
    return {"id": row.pk, "title": row.title, "notes": row.notes, "ward": row.ward, "department": row.department.name,
            "shift": row.get_shift_display(), "shift_date": row.shift_date, "owner": row.owner.get_username(),
            "author": row.author.get_username(), "due_at": row.due_at, "acknowledged_at": row.acknowledged_at,
            "acknowledged_by": row.acknowledged_by.get_username() if row.acknowledged_at else None,
            "completed_at": row.completed_at, "overdue": not row.completed_at and row.due_at < timezone.now(),
            "can_update": Role.ADMIN in roles or row.owner_id == user.pk}


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def handover(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles=HANDOVER_ROLES)
    owners = team(facility, HANDOVER_ROLES)
    rows = Handover.objects.filter(facility=facility).select_related("department", "owner", "author", "acknowledged_by")
    if request.method == "POST":
        values = clean(HandoverForm, request.data)
        department = get_object_or_404(Department, facility=facility, pk=values.pop("department"))
        owner = get_object_or_404(owners.values("user_id").distinct(), user_id=values.pop("owner"))
        if values["ward"]:
            get_object_or_404(Bed.objects.filter(facility=facility).values("ward").distinct(), ward=values["ward"])
        if owner["user_id"] == request.user.pk:
            raise serializers.ValidationError({"owner": "Choose a separate incoming staff member."})
        row = Handover.objects.create(facility=facility, author=request.user, department=department,
                                      owner_id=owner["user_id"], **values)
        event(request, facility, "handover.created", row)
        return Response({"id": row.pk}, status=201)
    filters = clean(HandoverFilter, request.query_params)
    date = filters.pop("date", timezone.localdate(timezone=IST))
    shift = filters.pop("shift", None)
    if "department" in filters:
        get_object_or_404(Department, facility=facility, pk=filters["department"])
    if shift:
        order = [item for item, _ in Handover.Shift.choices]
        earlier_shifts = order[:order.index(shift)]
        rows = rows.filter(Q(shift=shift, shift_date=date) | Q(completed_at__isnull=True) &
                           (Q(shift_date__lt=date) | Q(shift_date=date, shift__in=earlier_shifts)))
    else:
        rows = rows.filter(Q(shift_date=date) | Q(shift_date__lt=date, completed_at__isnull=True))
    rows = rows.filter(**filters).order_by("due_at", "pk")
    return Response({"tasks": [present_handover(row, roles, request.user) for row in rows[:150]],
                     "owners": staff_list(owners), "wards": list(Bed.objects.filter(facility=facility).order_by("ward")
                                                                 .values_list("ward", flat=True).distinct())})


@never_cache
@api_view(["POST"])
@transaction.atomic
def handover_action(request, organization_id, facility_id, task_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles=HANDOVER_ROLES)
    row = get_object_or_404(Handover.objects.select_for_update(), facility=facility, pk=task_id)
    if Role.ADMIN not in roles and row.owner_id != request.user.pk:
        raise PermissionDenied()
    action = clean(HandoverAction, request.data)["action"]
    if action == "acknowledge" and not row.acknowledged_at:
        if row.author_id == request.user.pk:
            return conflict("Ask the incoming staff member to acknowledge this handover.")
        row.acknowledged_at, row.acknowledged_by = timezone.now(), request.user
        row.save(update_fields=["acknowledged_at", "acknowledged_by"])
        event(request, facility, "handover.acknowledged", row)
    if action == "complete" and not row.completed_at:
        if not row.acknowledged_at:
            return conflict("Acknowledge the handover before completing it.")
        row.completed_at = timezone.now()
        row.save(update_fields=["completed_at"])
        event(request, facility, "handover.completed", row)
    return Response({"id": row.pk})


@never_cache
@api_view(["GET"])
def housekeeping(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles=HOUSEKEEPING_ROLES)
    rows = BedTurnover.objects.filter(bed__facility=facility).select_related(
        "bed", "assignee", "started_by", "finished_by",
    ).order_by("-pk")
    return Response({
        "tasks": [{"id": row.pk, "bed": row.bed.label, "ward": row.bed.ward, "status": row.status,
                   "can_clean": Role.ADMIN in roles or (Role.HOUSEKEEPING in roles and row.assignee_id == request.user.pk),
                   "assignee": row.assignee_id, "assignee_name": row.assignee.get_username() if row.assignee else None,
                   "started_at": row.started_at, "started_by": row.started_by.get_username() if row.started_by else None,
                   "finished_at": row.finished_at, "finished_by": row.finished_by.get_username() if row.finished_by else None}
                  for row in rows[:150]],
        "staff": staff_list(team(facility, {Role.HOUSEKEEPING, Role.ADMIN})),
        "may_assign": bool(roles & {Role.ADMIN, Role.INPATIENT}),
    })


@never_cache
@api_view(["POST"])
@transaction.atomic
def turnover_action(request, organization_id, facility_id, task_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles=HOUSEKEEPING_ROLES)
    values = clean(TurnoverAction, request.data)
    facility_lock(facility)
    row = get_object_or_404(BedTurnover.objects.select_for_update(of=("self",)), bed__facility=facility, pk=task_id)
    action = values["action"]
    if action == "assign" and row.status == BedTurnover.Status.AWAITING:
        if not roles & {Role.ADMIN, Role.INPATIENT}:
            raise PermissionDenied()
        assignee = get_object_or_404(team(facility, {Role.HOUSEKEEPING, Role.ADMIN}).values("user_id").distinct(),
                                     user_id=values.get("assignee"))
        row.assignee_id = assignee["user_id"]
        row.save(update_fields=["assignee"])
    elif action in {"start", "ready"}:
        if Role.ADMIN not in roles and (Role.HOUSEKEEPING not in roles or row.assignee_id != request.user.pk):
            raise PermissionDenied()
        if action == "start" and row.status == BedTurnover.Status.AWAITING:
            row.status, row.started_at, row.started_by = BedTurnover.Status.CLEANING, timezone.now(), request.user
            row.save(update_fields=["status", "started_at", "started_by"])
        elif action == "ready" and row.status == BedTurnover.Status.CLEANING:
            row.status, row.finished_at, row.finished_by = BedTurnover.Status.READY, timezone.now(), request.user
            row.save(update_fields=["status", "finished_at", "finished_by"])
        else:
            return conflict("This cleaning step is not available for the current status.")
    else:
        return conflict("This cleaning step is not available for the current status.")
    event(request, facility, f"housekeeping.{action}", row)
    return Response({"id": row.pk, "status": row.status})
