from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from clinic.access import grant_role
from clinic.availability import IST
from clinic.demo_otp import demo_facility
from clinic.models import ChartEntry, ClinicHours, Department, FollowUp, Note, Patient, Visit


class Command(BaseCommand):
    help = "Create isolated portal samples in the synthetic demo facility only."

    @transaction.atomic
    def handle(self, *args, **kwargs):
        f = demo_facility()
        if not f or not get_user_model().objects.filter(username="synthetic-demo", roleassignment__facility=f).exists():
            raise CommandError("Requires synthetic-demo, local demo mode and its synthetic main facility.")
        if get_user_model().objects.filter(username="synthetic-chart-doctor").exists():
            raise CommandError("Sample already exists. No changes made.")
        doc = get_user_model().objects.create_user(username="synthetic-chart-doctor", first_name="Dr Synthetic", last_name="Chart")
        assignment = grant_role(user=doc, facility=f, role="doctor")
        unit = Department.objects.get(facility=f, name="General Medicine")
        today = timezone.now().astimezone(IST).date()
        ClinicHours.objects.create(assignment=assignment, department=unit, location="Demo OPD 1", minutes=20,
                                   weekly=["09:00-12:00 14:00-16:00"]*5+["09:00-11:00",""],
                                   exceptions={str(today+timedelta(days=1)):""})
        a, b = [Patient.objects.create(facility=f, name="Synthetic Chart "+x, birth_date="1990-01-01") for x in "AB"]
        v = Visit.objects.create(patient=a, department=unit, doctor=doc, scheduled_at=timezone.now()-timedelta(days=90),
                                 status="complete")
        Note.objects.create(visit=v, text="Synthetic internal note", signed_by=doc, signed_at=timezone.now())
        follow = FollowUp.objects.create(patient=a, assignee=doc, due_date=today+timedelta(days=5))
        ChartEntry.objects.create(visit=v, kind="Follow-up", title="Demo follow-up", day=follow.due_date,
                                  instructions="Bring the demo visit summary.", status="Due", followup=follow, published=True)
        ChartEntry.objects.create(visit=v, kind="Summary", title="Private sample draft", day=today, status="Recorded")
        self.stdout.write(f"Created synthetic patient numbers {a.pk} and {b.pk}. Issue invitations at reception.")
