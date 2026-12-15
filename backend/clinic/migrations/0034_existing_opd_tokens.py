from zoneinfo import ZoneInfo

from django.db import migrations
from django.db.models import Q
from django.utils import timezone


def assign_existing(apps, schema_editor):
    visit_model = apps.get_model("clinic", "Visit")
    session_model = apps.get_model("clinic", "OPDSession")
    token_model = apps.get_model("clinic", "OPDToken")
    db = schema_editor.connection.alias
    ist = ZoneInfo("Asia/Kolkata")
    now = timezone.now()
    start = now.astimezone(ist).replace(hour=0, minute=0, second=0, microsecond=0)
    visits = visit_model.objects.using(db).filter(
        Q(status="booked", scheduled_at__gte=now)
        | Q(status__in=["waiting", "consultation"], scheduled_at__gte=start),
    ).select_related("patient").order_by("scheduled_at", "pk")
    for visit in visits.iterator():
        at = visit.scheduled_at.astimezone(ist)
        session, _ = session_model.objects.using(db).get_or_create(
            facility_id=visit.patient.facility_id, department_id=visit.department_id,
            doctor_id=visit.doctor_id, day=at.date(), period="AM" if at.hour < 12 else "PM",
        )
        session.last_number += 1
        session.save(using=db, update_fields=["last_number"])
        token_model.objects.using(db).create(
            visit=visit, session=session, number=session.last_number,
            started_at=visit.checked_in_at if visit.status == "consultation" else None,
        )


class Migration(migrations.Migration):
    dependencies = [("clinic", "0033_smart_patient_automation")]
    operations = [migrations.RunPython(assign_existing, migrations.RunPython.noop)]
