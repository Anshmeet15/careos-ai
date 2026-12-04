from datetime import timedelta

from django.utils import timezone

from .models import WorkflowRule, WorkflowTask


def schedule(facility, visit, *triggers):
    for rule in WorkflowRule.objects.filter(facility=facility, enabled=True, trigger__in=triggers):
        is_reminder = rule.trigger == WorkflowRule.Trigger.REMINDER
        offset = timedelta(minutes=rule.offset_minutes)
        due_at = visit.scheduled_at - offset if is_reminder else timezone.now() + offset
        task, created = WorkflowTask.objects.get_or_create(rule=rule, visit=visit, defaults={"due_at": due_at})
        if not created and not task.completed_at:
            task.due_at = due_at
            task.cancelled = False
            task.save(update_fields=["due_at", "cancelled"])


def cancel_pending(visit, *triggers):
    WorkflowTask.objects.filter(visit=visit, completed_at__isnull=True, rule__trigger__in=triggers).update(cancelled=True)
