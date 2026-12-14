from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import serializers

from .models import ClinicHours, Visit

IST = ZoneInfo("Asia/Kolkata")
WINDOW = 30


def intervals(value):
    for span in value.split():
        start, end = map(time.fromisoformat, span.split("-"))
        if start >= end or any(t.second or t.microsecond or t.tzinfo for t in (start, end)):
            raise ValueError
        yield start, end


class HoursForm(serializers.Serializer):
    department = serializers.IntegerField(min_value=1)
    location = serializers.CharField(max_length=100)
    minutes = serializers.IntegerField(min_value=5, max_value=240)
    weekly = serializers.ListField(child=serializers.CharField(allow_blank=True, max_length=150),
                                   min_length=7, max_length=7)
    exceptions = serializers.DictField(child=serializers.CharField(allow_blank=True, max_length=150))
    staff_only = serializers.BooleanField(default=False)

    def validate(self, data):
        try:
            for day in data["exceptions"]:
                if datetime.strptime(day, "%Y-%m-%d").date().isoformat() != day:
                    raise ValueError
            for value in [*data["weekly"], *data["exceptions"].values()]:
                list(intervals(value))
        except (TypeError, ValueError):
            raise serializers.ValidationError("Use YYYY-MM-DD dates and HH:MM-HH:MM time ranges.")
        return data


def lock_doctor(uid):
    get_user_model().objects.select_for_update(no_key=True).get(pk=uid)


def openings(rule, exclude=None, *, conflicts=False):
    now = timezone.now().astimezone(IST)
    duration = timedelta(minutes=rule.minutes)
    slots = set()
    for offset in range(WINDOW):
        day = now.date() + timedelta(days=offset)
        spans = rule.exceptions.get(day.isoformat(), rule.weekly[day.weekday()])
        for start, end in intervals(spans):
            at = datetime.combine(day, start, IST)
            while at + duration <= datetime.combine(day, end, IST):
                if at > now:
                    slots.add(at)
                at += duration
    uid = rule.assignment.user_id
    lengths = dict(ClinicHours.objects.filter(assignment__user_id=uid).values_list("assignment__facility_id", "minutes"))
    busy = Visit.objects.filter(doctor_id=uid, scheduled_at__range=(now-timedelta(days=1), now+timedelta(days=WINDOW)))
    busy = busy.exclude(status__in=["cancelled", "no_show"]).exclude(pk=exclude)
    problems = []
    available = slots.copy()
    for pk, start, branch, state in busy.values_list("pk", "scheduled_at", "patient__facility_id", "status"):
        if branch == rule.assignment.facility_id and state == "booked" and start > now and start not in slots:
            problems.append(pk)
        end = start + timedelta(minutes=lengths.get(branch, rule.minutes))
        available = {at for at in available if at >= end or at + duration <= start}
    return problems if conflicts else sorted(available)


def allowed(facility, uid, department, at, exclude=None, *, patient=False):
    # Call inside the same transaction as the visit write, after locking the facility.
    lock_doctor(uid)
    rule = ClinicHours.objects.filter(assignment__facility=facility, assignment__user_id=uid,
                                      assignment__role="doctor").first()
    if not rule:
        if patient or ClinicHours.objects.filter(assignment__user_id=uid).exists():
            return False
        return True  # Legacy reception calendar until OPD hours are configured.
    return (department == rule.department_id and not (patient and rule.staff_only)
            and at in openings(rule, exclude))
