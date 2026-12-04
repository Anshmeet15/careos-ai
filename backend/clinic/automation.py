from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .access import facility_scope
from .models import RoleAssignment, WorkflowRule, WorkflowTask
from .workflow import clean, conflict, event

Role = RoleAssignment.Role


class RuleInput(serializers.Serializer):
    trigger = serializers.ChoiceField(choices=WorkflowRule.Trigger.choices)
    enabled = serializers.BooleanField()
    offset_minutes = serializers.IntegerField(min_value=0, max_value=10080)


class TaskOutcome(serializers.Serializer):
    outcome = serializers.CharField(max_length=500)


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def rules(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.ADMIN})
    if request.method == "POST":
        values = clean(RuleInput, request.data)
        trigger = values.pop("trigger")
        rule, _ = WorkflowRule.objects.update_or_create(facility=facility, trigger=trigger, defaults=values)
        if not rule.enabled:
            WorkflowTask.objects.filter(rule=rule, completed_at__isnull=True).update(cancelled=True)
        event(request, facility, "automation.rule_saved", rule)
    configured = {row.trigger: row for row in WorkflowRule.objects.filter(facility=facility)}
    return Response([
        {"trigger": value, "label": label, "enabled": configured[value].enabled if value in configured else False,
         "offset_minutes": configured[value].offset_minutes if value in configured else 0}
        for value, label in WorkflowRule.Trigger.choices
    ])


@never_cache
@api_view(["GET"])
def tasks(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})
    rows = WorkflowTask.objects.filter(rule__facility=facility, visit__patient__facility=facility, cancelled=False)
    rows = rows.select_related("rule", "visit__patient").order_by(F("completed_at").asc(nulls_first=True), "due_at", "pk")
    return Response([
        {"id": row.pk, "trigger": row.rule.get_trigger_display(), "visit_id": row.visit_id,
         "patient": row.visit.patient.name, "due_at": row.due_at,
         "completed_at": row.completed_at, "outcome": row.outcome}
        for row in rows[:150]
    ])


@never_cache
@api_view(["POST"])
@transaction.atomic
def complete(request, organization_id, facility_id, task_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})
    row = get_object_or_404(WorkflowTask.objects.select_for_update(of=("self",)), pk=task_id,
                            rule__facility=facility, visit__patient__facility=facility)
    result = clean(TaskOutcome, request.data)["outcome"]
    if row.completed_at and row.outcome == result:
        return Response({"id": row.pk})
    if row.cancelled or row.completed_at:
        return conflict("This task is already closed.")
    if row.due_at > timezone.now():
        return conflict("This task is not due yet.")
    row.outcome = result
    row.completed_at = timezone.now()
    row.save(update_fields=["outcome", "completed_at"])
    event(request, facility, "automation.task_completed", row)
    return Response({"id": row.pk})
