import csv
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from clinic.access import grant_role
from clinic.models import (
    Admission, AuditEvent, Bed, Coverage, Department, DischargeTask, Facility,
    HospitalProfile, InsuranceClaim, LabOrder, RoleAssignment, Supply,
)
from clinic.operations_models import (
    BedTurnover, ConsentTemplate, EquipmentAsset, EquipmentTicket, Handover,
    Incident, InternationalCase, InternationalDeskSetting, PurchaseRequest,
    Supplier, SupplierQuote, TheatreBooking, TheatreRoom, TransportRequest,
)
from clinic.workflow_models import (
    EncounterInvoice, Enquiry, FollowUp, InvoiceTransaction, Patient,
    PatientFeedback, Referral, ReferralContact, Visit,
)

SOURCE = "https://synthetichealth.github.io/downloads.html"
SEED_EVENT = "demo.synthetic_workspace_seeded"
FACILITY_ZONE = ZoneInfo("Asia/Kolkata")


class Command(BaseCommand):
    help = "Populate Demo Main Facility with offline Synthea patients and linked demo workflows."

    def add_arguments(self, parser):
        parser.add_argument("--staff", default="synthetic-demo")
        parser.add_argument("--grant-demo-roles", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        facility = Facility.objects.select_for_update().filter(
            organization__name="Synthetic Demo Hospital", name="Demo Main Facility",
        ).first()
        if facility is None:
            raise CommandError("Initialize the synthetic facility with seed_demo first.")
        staff = RoleAssignment.objects.filter(
            facility=facility, user__username=options["staff"], user__is_active=True,
            role=RoleAssignment.Role.ADMIN,
        ).select_related("user").first()
        if staff is None or not staff.user.username.startswith("synthetic-"):
            raise CommandError("Choose an existing synthetic- staff administrator at Demo Main Facility.")
        actor = staff.user
        if options["grant_demo_roles"]:
            if RoleAssignment.objects.filter(user=actor).exclude(
                facility__organization=facility.organization,
            ).exists() or actor.is_superuser:
                raise CommandError("Use a dedicated demo-only staff account to grant demo roles.")
            for role in RoleAssignment.Role:
                grant_role(user=actor, facility=facility, role=role, actor=actor)

        if AuditEvent.objects.filter(facility=facility, action=SEED_EVENT).exists():
            self.stdout.write("Demo workspace already seeded. Existing records were preserved.")
            return

        now = timezone.now()
        today = now.astimezone(FACILITY_ZONE).date()

        def at(hour, minute=0, days=0):
            return datetime.combine(today + timedelta(days=days), time(hour, minute), FACILITY_ZONE)

        HospitalProfile.objects.get_or_create(
            facility=facility,
            defaults={"name": "CareOS", "tagline": "Hospital operations demo",
                      "description": "Training facility with synthetic patients and operational records.",
                      "specialties": "General Medicine, Cardiology, Orthopaedics",
                      "opd_hours": "Monday–Saturday, 9 AM–6 PM"},
        )
        departments = [
            Department.objects.get_or_create(facility=facility, name=name)[0]
            for name in ("General Medicine", "Cardiology", "Orthopaedics")
        ]
        doctors = list(RoleAssignment.objects.filter(
            facility=facility, role=RoleAssignment.Role.DOCTOR, user__is_active=True,
        ).exclude(user=actor).select_related("user").order_by("user__username"))
        if not doctors:
            doctors = list(RoleAssignment.objects.filter(
                user=actor, facility=facility, role=RoleAssignment.Role.DOCTOR,
            ).select_related("user"))
        if not doctors:
            raise CommandError("Seed the demo doctors first or use --grant-demo-roles.")

        sample = Path(__file__).resolve().parents[2] / "demo_data" / "synthea_patients.csv"
        with sample.open(encoding="utf-8", newline="") as file:
            source_rows = list(csv.DictReader(file))
        patients = Patient.objects.bulk_create([
            Patient(facility=facility, name=row["name"], birth_date=date.fromisoformat(row["birth_date"]),
                    phone=f"000000{index // 2 + 1:04d}")
            for index, row in enumerate(source_rows)
        ])
        AuditEvent.objects.bulk_create([
            AuditEvent(facility=facility, actor=actor, action="demo.synthea_patient_imported", subject_id=patient.pk,
                       details={"source": "Synthea", "source_url": SOURCE, "source_id": row["source_id"]})
            for patient, row in zip(patients, source_rows, strict=True)
        ])

        visits = []
        for index, patient in enumerate(patients):
            day_offset = 0
            if index < 4:
                status = Visit.Status.COMPLETE
                day_offset = -1
            elif index < 8:
                status = Visit.Status.WAITING
            elif index < 10:
                status = Visit.Status.CONSULTATION
            elif index < 12:
                status = Visit.Status.NO_SHOW
            else:
                status = Visit.Status.BOOKED
                day_offset = int(index >= 20)
            scheduled_at = at(9 + (index % 16) // 2, 30 * (index % 2), day_offset)
            checked_in = status in (Visit.Status.COMPLETE, Visit.Status.WAITING, Visit.Status.CONSULTATION)
            visits.append(Visit(
                patient=patient, department=departments[index % len(departments)],
                doctor=doctors[index % len(doctors)].user,
                scheduled_at=scheduled_at, status=status, walk_in=index in (4, 5),
                checked_in_at=min(now, scheduled_at - timedelta(minutes=5)) if checked_in else None,
            ))
        Visit.objects.bulk_create(visits)
        for index, offset in enumerate((-1, 0, 2, -2)):
            FollowUp.objects.create(
                patient=patients[index], assignee=actor, due_date=today + timedelta(days=offset),
                reason="Demo post-visit callback", completed_at=now if index == 3 else None,
                outcome="Callback completed in training" if index == 3 else "",
            )
        enquiry = Enquiry.objects.create(
            facility=facility, source=Enquiry.Source.WEBSITE, name=patients[12].name,
            patient=patients[12], appointment=visits[12], assignee=actor, due_date=today,
            notes="Synthetic website booking enquiry.", outcome="Appointment booked", completed_at=now,
        )
        international = Enquiry.objects.create(
            facility=facility, source=Enquiry.Source.PHONE, name=patients[13].name,
            patient=patients[13], assignee=actor, due_date=today, notes="Training enquiry.",
        )
        InternationalDeskSetting.objects.get_or_create(facility=facility, defaults={"enabled": True})
        InternationalCase.objects.create(
            enquiry=international, country="Nepal", language="Nepali", interpreter_needed=True,
            requested_appointment="General Medicine consultation", next_action="Confirm interpreter availability",
        )

        ward = "Demo Medical Ward"
        beds = [
            Bed.objects.get_or_create(facility=facility, ward=ward, label=f"DM-{index:02}")[0]
            for index in range(1, 5)
        ]
        discharged = Admission.objects.create(
            visit=visits[0], patient=patients[0], bed=beds[0], discharged_at=now,
        )
        active = Admission.objects.create(visit=visits[1], patient=patients[1], bed=beds[1])
        BedTurnover.objects.create(bed=beds[0], admission=discharged, assignee=actor)
        for admission in (discharged, active):
            for task in DischargeTask.Task:
                DischargeTask.objects.create(
                    admission=admission, task=task, owner=actor,
                    completed_at=now if admission == discharged else None,
                )

        invoices = []
        for index, visit in enumerate(visits[:4]):
            admission = (discharged, active)[index] if index < 2 else None
            total = 4200 if admission else 750
            label = "Demo inpatient stay" if admission else "Demo outpatient consultation"
            invoice = EncounterInvoice.objects.create(
                visit=visit, admission=admission, total=total, issued_at=now,
                items=[{"description": label, "amount": f"{total:.2f}"}],
            )
            invoices.append(invoice)
            if index != 1:
                InvoiceTransaction.objects.create(
                    invoice=invoice, request_id=uuid.uuid4(), kind=InvoiceTransaction.Kind.PAYMENT,
                    amount=total if index != 2 else 300, reference=f"DEMO-{index + 1:03}", actor=actor,
                )
        coverage = Coverage.objects.create(patient=patients[1], payer="Demo Health Plan", member_number="DEMO-001")
        InsuranceClaim.objects.create(
            coverage=coverage, invoice=invoices[1], status=InsuranceClaim.Status.SUBMITTED,
            reference="DEMO-CLAIM-001", missing_documents="Training discharge summary", document_owner=actor,
        )

        for index, name in enumerate(("Demo sample collection", "Demo imaging order")):
            LabOrder.objects.create(
                visit=visits[8 + index], name=name, request_id=uuid.uuid4(), ordered_by=visits[8 + index].doctor,
                modality=(LabOrder.Modality.LAB, LabOrder.Modality.RADIOLOGY)[index],
                collected_at=now if not index else None,
            )
        contact = ReferralContact.objects.create(facility=facility, facility_name="Demo Community Clinic")
        Referral.objects.create(facility=facility, patient=patients[2], contact=contact, direction="inbound",
                                owner=actor, next_action="Review visit feedback", appointment=visits[2])
        PatientFeedback.objects.create(visit=visits[2], satisfaction=4, recommendation=8, owner=actor)

        self.seed_operations(facility, actor, departments[0], ward, visits, today, now, at)
        AuditEvent.objects.create(
            facility=facility, actor=actor, action=SEED_EVENT, subject_id=facility.pk,
            details={"source": SOURCE, "patients": len(patients), "visits": len(visits), "converted_enquiry": enquiry.pk},
        )
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(patients)} synthetic patients and {len(visits)} visits."))

    def seed_operations(self, facility, actor, department, ward, visits, today, now, at):
        Handover.objects.create(
            facility=facility, department=department, ward=ward, shift=Handover.Shift.DAY, shift_date=today,
            author=actor, owner=actor, title="Confirm bed turnover for the afternoon shift",
            notes="Review the housekeeping worklist before assigning beds.", due_at=at(17),
        )
        monitor = EquipmentAsset.objects.create(
            facility=facility, department=department, asset_id="DEMO-BIO-01", name="Demo vital signs monitor",
            location="Demo Medical Ward", service_due=today - timedelta(days=2), operational=False,
        )
        EquipmentTicket.objects.create(asset=monitor, reporter=actor, technician=actor,
                                       description="Training ticket: review power supply", maintenance_date=today)
        theatre, _ = TheatreRoom.objects.get_or_create(facility=facility, name="Demo Theatre 1")
        surgeon = visits[-1].doctor
        anaesthetist = next((visit.doctor for visit in visits if visit.doctor_id != surgeon.pk), None)
        if anaesthetist is not None:
            TheatreBooking.objects.create(
                theatre=theatre, visit=visits[-1], surgeon=surgeon, anaesthetist=anaesthetist,
                procedure="Training theatre reservation", starts_at=at(15, days=1), ends_at=at(16, days=1),
            )
        ConsentTemplate.objects.get_or_create(
            facility=facility, title="Demo consent draft", language="English", version=1,
            defaults={"body": "Unapproved training placeholder. For simulation only."},
        )
        TransportRequest.objects.create(
            facility=facility, department=department, requester=actor, visit=visits[4],
            mode="wheelchair", pickup="OPD reception", destination="Consultation room 2", requested_at=now,
        )
        Incident.objects.create(
            facility=facility, reporter=actor, reviewer=actor, category="near miss", location=ward,
            occurred_at=now, description="Training near miss: entrance temporarily obstructed.",
            corrective_action="Review the simulated corridor checklist.", due_date=today,
        )
        for name, unit, stock in (("Demo examination gloves", "box", 42), ("Demo sterile gauze", "pack", 7),
                                  ("Demo surgical masks", "box", 24)):
            Supply.objects.get_or_create(facility=facility, name=name, unit=unit, defaults={"stock": stock})
        supply = Supply.objects.get(facility=facility, name="Demo sterile gauze", unit="pack")
        supplier, _ = Supplier.objects.get_or_create(facility=facility, name="Demo Medical Supplies")
        purchase = PurchaseRequest.objects.create(supply=supply, requester=actor, quantity=30,
                                                  purpose="Training stock replenishment request")
        SupplierQuote.objects.create(purchase=purchase, supplier=supplier, unit_price=150, reference="DEMO-QUOTE-01")
