from uuid import uuid4

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from clinic.models import AuditEvent, Facility, LabOrder, Medicine, Note, Prescription, Visit

EVENT = "demo.portal_examples_seeded"


class Command(BaseCommand):
    help = "Add simulated released reports and prescriptions to imported demo patients."

    @transaction.atomic
    def handle(self, *args, **options):
        facility = Facility.objects.select_for_update().filter(
            organization__name="Synthetic Demo Hospital", name="Demo Main Facility",
        ).first()
        if not facility:
            raise CommandError("Run seed_demo_workspace first.")
        if AuditEvent.objects.filter(facility=facility, action=EVENT).exists():
            self.stdout.write("Portal examples already exist.")
            return
        imports = AuditEvent.objects.filter(facility=facility, action="demo.synthea_patient_imported")
        visits = list(Visit.objects.filter(
            patient__facility=facility, patient_id__in=imports.values("subject_id"),
            status=Visit.Status.COMPLETE,
        ).select_related("doctor").order_by("pk")[:3])
        if not visits:
            raise CommandError("No completed synthetic visits were found.")
        medicine, _ = Medicine.objects.get_or_create(facility=facility, name="Demo pharmacy sample")
        now = timezone.now()
        prescriptions = 0
        for visit in visits:
            LabOrder.objects.create(
                visit=visit, request_id=uuid4(), ordered_by=visit.doctor, name="Demo laboratory report",
                collected_at=now, result="Synthetic training report. No clinical findings are recorded.",
                version=1, resulted_by=visit.doctor, resulted_at=now, reviewed_by=visit.doctor,
                reviewed_at=now, released_at=now,
            )
            note, created = Note.objects.get_or_create(
                visit=visit, defaults={
                    "text": "Synthetic training encounter. No clinical findings are recorded.",
                    "signed_by": visit.doctor, "signed_at": now,
                },
            )
            if created or note.signed_at:
                Prescription.objects.get_or_create(
                    visit=visit, medicine=medicine, defaults={
                        "quantity": 1, "author": visit.doctor,
                        "instructions": "Training placeholder. Do not dispense or take.",
                    },
                )
                prescriptions += 1
        AuditEvent.objects.create(facility=facility, action=EVENT, subject_id=facility.pk,
                                  details={"reports": len(visits), "prescription_examples": prescriptions})
        self.stdout.write(f"Added {len(visits)} synthetic reports and {prescriptions} prescription examples.")
