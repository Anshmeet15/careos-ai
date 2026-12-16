"""Import the supplied hospital dataset into the local synthetic facility once."""
import random
import uuid
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from clinic.access import grant_role
from clinic.availability import IST, openings
from clinic.demo_otp import demo_facility
from clinic.models import (
    Admission, AuditEvent, Bed, BedTurnover, Bill, Campaign, ClinicHours, Communication, Coverage, Department, DischargeTask,
    DoctorProfile, Enquiry, Facility, FollowUp, InsuranceClaim, LabOrder, Medicine, MedicineBatch,
    MessageTemplate, Note, Patient, PatientFeedback, PatientPortalAccount, PharmacyMovement, Prescription,
    Referral, ReferralContact, RoleAssignment, Supply, SupplyMovement, Visit,
)

SEED_EVENT = "demo.live_dataset_seeded"
R = RoleAssignment.Role
V = Visit.Status
MALE = ["Aarav", "Vivaan", "Arjun", "Rohan", "Karan", "Aditya", "Rahul", "Amit", "Vikram", "Manish", "Deepak", "Suresh"]
FEMALE = ["Ananya", "Diya", "Priya", "Neha", "Sneha", "Pooja", "Kavita", "Anjali", "Riya", "Meera", "Sunita", "Nisha"]
LAST = ["Sharma", "Verma", "Gupta", "Singh", "Kumar", "Yadav", "Mishra", "Jain", "Agarwal", "Chauhan", "Kapoor", "Mehta"]
DEPTS = ["General Medicine", "Cardiology", "Orthopedics", "Pediatrics", "Gynecology", "Dermatology",
         "ENT", "Neurology", "Ophthalmology", "Gastroenterology"]
FEES = {"General Medicine": 500, "Cardiology": 900, "Orthopedics": 800, "Pediatrics": 600, "Gynecology": 800,
        "Dermatology": 700, "ENT": 600, "Neurology": 1000, "Ophthalmology": 700, "Gastroenterology": 900}
DOC_CREDS = ["MBBS, MD", "MBBS, MS", "MBBS, DNB", "MBBS, DM"]
STAFF_ROLES = [R.RECEPTION, R.BILLING, R.LAB, R.PHARMACY, R.INVENTORY, R.INPATIENT, R.INSURANCE, R.REVIEWER]
NOTES = ["Patient stable. Advised rest, fluids and review in 1 week.", "Vitals normal. Medication continued.",
         "Symptoms improving. Advised diet changes and follow-up.", "Examination unremarkable. Tests advised."]
LABS = [("Complete Blood Count", "lab", "Hb 13.1 g/dL, WBC 7.2 x10^3/uL - within range"),
        ("Fasting Glucose", "lab", "108 mg/dL - slightly high"), ("Thyroid Profile (TSH)", "lab", "TSH 2.4 mIU/L - normal"),
        ("Lipid Profile", "lab", "Total cholesterol 214 mg/dL - borderline"), ("Chest X-ray", "radiology", "No acute abnormality"),
        ("Ultrasound Abdomen", "radiology", "Normal study"), ("Vitamin D", "lab", "24 ng/mL - low")]
MEDS = ["Paracetamol 500mg", "Amoxicillin 500mg", "Metformin 500mg", "Amlodipine 5mg", "Pantoprazole 40mg",
        "Cetirizine 10mg", "Atorvastatin 10mg", "Levothyroxine 50mcg", "Ibuprofen 400mg", "ORS Sachet"]
SUPPLIES = [("Surgical gloves", "box"), ("Syringe 5ml", "box"), ("Face masks", "box"), ("Cotton roll", "pack"),
            ("Bandage", "pack"), ("IV set", "piece"), ("Sanitizer 500ml", "bottle"), ("Gauze", "pack")]
PAYERS = ["Star Health", "HDFC Ergo", "ICICI Lombard", "Niva Bupa", "Care Health"]
WARDS = [("General Ward", "G", 12), ("ICU", "ICU", 6), ("Private Room", "P", 8), ("Pediatric Ward", "PED", 6)]


class Command(BaseCommand):
    help = "Add the supplied synthetic hospital records to the configured demo facility."

    def add_arguments(self, parser):
        parser.add_argument("--facility-id", type=int, default=1)
        parser.add_argument("--patients", type=int, default=60)
        parser.add_argument("--doctors", type=int, default=10)
        parser.add_argument("--seed", type=int)

    @transaction.atomic
    def handle(self, *args, **options):
        facility = demo_facility()
        if facility is None or facility.pk != options["facility_id"]:
            raise CommandError("Enable demo mode and select the configured Synthetic Demo Hospital main facility.")
        if options["patients"] < 1 or options["doctors"] < 1:
            raise CommandError("Patient and doctor counts must be positive.")
        self.fac = Facility.objects.select_for_update(no_key=True).get(pk=facility.pk)
        if AuditEvent.objects.filter(facility=self.fac, action=SEED_EVENT).exists():
            self.stdout.write("This dataset is already installed.")
            return
        self.random = random.Random(options["seed"])
        self.users = get_user_model()
        self.bills = []
        self.setup_people(options["doctors"])
        counts = self.seed_all(options["patients"])
        AuditEvent.objects.create(facility=self.fac, action=SEED_EVENT, subject_id=self.fac.pk, details=counts)
        self.stdout.write(self.style.SUCCESS(
            "Imported " + ", ".join(f"{count} {label}" for label, count in counts.items()) + "."
        ))

    def person(self):
        g = self.random.choice("mf")
        return f"{self.random.choice(MALE if g == 'm' else FEMALE)} {self.random.choice(LAST)}"

    def make_user(self, username, full):
        user = self.users.objects.filter(username=username).first()
        if user is None:
            return self.users.objects.create_user(username=username, first_name=full)
        if (not user.is_active or user.has_usable_password() or user.is_staff or user.is_superuser
                or RoleAssignment.objects.filter(user=user).exclude(facility=self.fac).exists()
                or PatientPortalAccount.objects.filter(user=user).exists()):
            raise CommandError(f"Demo username already in use: {username}")
        return user

    # ---------------------------------------------------------------- people
    def setup_people(self, n_doctors):
        self.depts = {n: Department.objects.get_or_create(facility=self.fac, name=n)[0] for n in DEPTS}
        self.staff = {}
        for role in STAFF_ROLES:
            u = self.make_user(f"synthetic-live-{role.value}", f"Demo {role.label}")
            grant_role(user=u, facility=self.fac, role=role)
            self.staff[role] = u
        docs = list(RoleAssignment.objects.filter(
            facility=self.fac, role=R.DOCTOR, user__is_active=True,
        ).select_related("user").order_by("pk"))
        k = 0
        while len(docs) < n_doctors:
            dept = DEPTS[k % len(DEPTS)]
            u = self.make_user(f"synthetic-live-doctor-{k + 1:02d}", f"Dr. {self.person()}")
            ra = grant_role(user=u, facility=self.fac, role=R.DOCTOR)
            if not DoctorProfile.objects.filter(assignment=ra).exists():
                DoctorProfile.objects.create(
                    assignment=ra, display_name=u.first_name, specialty=dept, credentials=self.random.choice(DOC_CREDS),
                    experience_years=self.random.randint(4, 28), demo=True,
                    bio=f"Synthetic demo profile for {dept}.")
            ClinicHours.objects.get_or_create(assignment=ra, defaults={
                "department": self.depts[dept], "location": "OPD", "minutes": 20,
                "weekly": ["09:00-12:00 14:00-17:00"] * 5 + ["09:00-12:00", ""],
            })
            if ra not in docs:
                docs.append(ra)
            k += 1
        self.rules = {r.assignment_id: r for r in ClinicHours.objects.filter(
            assignment__in=docs, department__facility=self.fac,
        ).select_related("department", "assignment__user").order_by("pk")}
        profiles = dict(DoctorProfile.objects.filter(assignment__in=docs).values_list("assignment_id", "specialty"))
        self.doctors, self.doc_dept = [], {}
        for ra in docs:
            self.doctors.append(ra.user)
            rule = self.rules.get(ra.pk)
            self.doc_dept[ra.user_id] = (
                rule.department if rule else self.depts.get(profiles.get(ra.pk), self.depts["General Medicine"])
            )

    # ---------------------------------------------------------------- bulk seed
    def seed_all(self, n_patients):
        self.seed_inventory()
        self.patients = [self.new_patient() for _ in range(n_patients)]
        patient_ids = [p.pk for p in self.patients]
        self.seed_visits()
        self.seed_admissions()
        claims = self.seed_insurance()
        self.seed_engagement()
        preview_visits = self.seed_preview_patient()
        all_visits = Visit.objects.filter(patient__facility=self.fac).filter(
            Q(patient_id__in=patient_ids) | Q(pk__in=preview_visits)
        )
        return {
            "patients": n_patients,
            "visits": all_visits.count(),
            "lab orders": LabOrder.objects.filter(visit__in=all_visits).count(),
            "prescription items": Prescription.objects.filter(visit__in=all_visits).count(),
            "bills": len(self.bills),
            "admissions": Admission.objects.filter(visit__in=all_visits).count(),
            "insurance claims": claims,
        }

    def new_patient(self):
        age = self.random.choice([self.random.randint(1, 12), self.random.randint(18, 45),
                                  self.random.randint(30, 65), self.random.randint(60, 85)])
        dob = timezone.localdate(timezone=IST) - timedelta(days=age * 365 + self.random.randint(0, 364))
        return Patient.objects.create(facility=self.fac, name=self.person(), birth_date=dob)

    def seed_inventory(self):
        self.medicines = []
        self.batches = {}
        for name in MEDS:
            m, _ = Medicine.objects.select_for_update().get_or_create(facility=self.fac, name=name, defaults={"stock": 0})
            total = 0
            for i in range(1, 3):
                qty = self.random.randint(40, 250)
                batch = MedicineBatch.objects.create(
                    medicine=m, lot=f"SYNTH-{uuid.uuid4().hex[:8]}-{i}",
                    expires_on=timezone.localdate(timezone=IST) + timedelta(days=self.random.choice([75, 200, 400])),
                    stock=qty,
                )
                self.batches.setdefault(m.pk, []).append(batch.pk)
                total += qty
            Medicine.objects.filter(pk=m.pk).update(stock=m.stock + total)
            self.medicines.append(m)
        for name, unit in SUPPLIES:
            supply, created = Supply.objects.get_or_create(
                facility=self.fac, name=name, unit=unit, defaults={"stock": self.random.randint(20, 300)},
            )
            if created:
                self.supply_move(supply)
        for ward, code, count in WARDS:
            for i in range(1, count + 1):
                Bed.objects.get_or_create(facility=self.fac, ward=ward, label=f"{code}-{i:02d}", defaults={"room": f"{code}{(i + 1) // 2}"})

    def supply_move(self, supply):
        qty = self.random.randint(1, 10)
        if supply.stock < qty:
            return
        Supply.objects.filter(pk=supply.pk).update(stock=supply.stock - qty)
        SupplyMovement.objects.create(
            supply=supply, department=self.random.choice(list(self.depts.values())), actor=self.staff[R.INVENTORY],
            request_id=uuid.uuid4(), quantity=qty, remaining=supply.stock - qty)

    # ---------------------------------------------------------------- visits
    def make_visit(self, patient, when, status, walk_in=False, doctor=None, preview=False):
        doctor = doctor or self.random.choice(self.doctors)
        checked = when if status in (V.WAITING, V.CONSULTATION, V.COMPLETE) else None
        v = Visit.objects.create(patient=patient, department=self.doc_dept[doctor.pk], doctor=doctor,
                                 scheduled_at=when, status=status, checked_in_at=checked, walk_in=walk_in)
        if status == V.COMPLETE:
            self.finish_visit(v, when + timedelta(minutes=20), preview)
        return v

    def finish_visit(self, v, at, preview):
        doc = v.doctor
        Note.objects.create(visit=v, text="Synthetic training encounter. " + self.random.choice(NOTES),
                            signed_by=doc, signed_at=at)
        fee = FEES.get(v.department.name, 600)
        items = [{"description": "Consultation", "amount": str(fee)}]
        total = Decimal(fee)
        if preview or self.random.random() < 0.4:
            name, mod, res = self.random.choice(LABS)
            self.make_lab(v, name, mod, res, at, preview)
            items.append({"description": name, "amount": "400"})
            total += 400
        bill = Bill.objects.create(visit=v, items=items, total=total)
        Bill.objects.filter(pk=bill.pk).update(issued_at=at)
        self.bills.append(bill)
        if preview or self.random.random() < 0.65:
            for m in self.random.sample(self.medicines, k=self.random.randint(1, 3)):
                rx = Prescription.objects.create(visit=v, medicine=m, quantity=self.random.choice([5, 10, 15, 30]),
                                                 instructions="Synthetic training entry. Do not dispense or take.",
                                                 author=doc)
                if self.random.random() < 0.5:
                    self.dispense(rx)
        if self.random.random() < 0.3:
            PatientFeedback.objects.create(visit=v, satisfaction=self.random.randint(3, 5), recommendation=self.random.randint(6, 10),
                                           complaint=self.random.choice(["", "", "Waiting time was long"]))

    def make_lab(self, v, name, mod, result, at, preview):
        stage = "released" if preview else self.random.choices(["released", "resulted", "pending"], [70, 15, 15])[0]
        lab = LabOrder.objects.create(visit=v, name=name, modality=mod, request_id=uuid.uuid4(), ordered_by=v.doctor)
        fields = {"ordered_at": at}
        if stage != "pending":
            fields.update(collected_at=at + timedelta(minutes=20), result="Synthetic training result. " + result,
                          version=1, resulted_by=self.staff[R.LAB],
                          resulted_at=at + timedelta(hours=3))
        if stage == "released":
            fields.update(reviewed_by=self.staff[R.REVIEWER], reviewed_at=at + timedelta(hours=4), released_at=at + timedelta(hours=4))
        LabOrder.objects.filter(pk=lab.pk).update(**fields)

    def dispense(self, rx):
        batch = MedicineBatch.objects.select_for_update().filter(
            pk__in=self.batches[rx.medicine_id], stock__gte=rx.quantity,
        ).first()
        if not batch:
            return
        MedicineBatch.objects.filter(pk=batch.pk).update(stock=batch.stock - rx.quantity)
        med = Medicine.objects.select_for_update().get(pk=rx.medicine_id)
        left = med.stock - rx.quantity
        Medicine.objects.filter(pk=med.pk).update(stock=left)
        PharmacyMovement.objects.create(medicine=med, visit=rx.visit, batch=batch, prescription=rx,
                                        actor=self.staff[R.PHARMACY], request_id=uuid.uuid4(),
                                        quantity=rx.quantity, remaining=left)

    def seed_visits(self):
        now = timezone.localtime(timezone=IST)
        for patient in self.patients:
            for _ in range(self.random.randint(1, 4)):
                when = (now - timedelta(days=self.random.randint(1, 90))).replace(
                    hour=self.random.randint(9, 17), minute=self.random.choice([0, 15, 30, 45]),
                    second=0, microsecond=0,
                )
                status = self.random.choices([V.COMPLETE, V.CANCELLED, V.NO_SHOW], [82, 10, 8])[0]
                self.make_visit(patient, when, status)
        # Give reception a few arrivals to work through on the current day.
        for index, patient in enumerate(self.patients[:5]):
            status = V.WAITING if index < 3 else V.CONSULTATION
            self.make_visit(patient, now - timedelta(minutes=(index + 1) * 6), status, walk_in=True)
        for patient in self.random.sample(self.patients, k=min(len(self.patients), 20)):
            self.book_visit(patient)

    def book_visit(self, patient):
        rules = [rule for rule in self.rules.values() if not rule.staff_only]
        self.random.shuffle(rules)
        existing = list(Visit.objects.filter(
            patient=patient, status=V.BOOKED, scheduled_at__gte=timezone.now() - timedelta(hours=4),
        ).values_list("scheduled_at", flat=True))
        for rule in rules:
            duration = timedelta(minutes=rule.minutes)
            usable = [
                at for at in openings(rule)
                if all(abs(at - other) >= duration for other in existing)
            ][:20]
            if usable:
                return self.make_visit(patient, self.random.choice(usable), V.BOOKED, doctor=rule.assignment.user)
        return None

    def seed_preview_patient(self):
        account = PatientPortalAccount.objects.select_related("patient").filter(
            patient__facility=self.fac, patient__name="Synthetic Portal Preview",
            user__username="synthetic-patient", user__is_active=True, user__is_staff=False,
            user__is_superuser=False, user__roleassignment__isnull=True, portalaccess__digest="",
        ).first()
        if account is None:
            return []
        historical = self.make_visit(account.patient, timezone.now() - timedelta(days=3), V.COMPLETE, preview=True)
        upcoming = self.book_visit(account.patient)
        return [historical.pk, upcoming.pk] if upcoming else [historical.pk]

    # ---------------------------------------------------------------- IPD, insurance, engagement
    def seed_admissions(self):
        occupied = Admission.objects.filter(bed__facility=self.fac, discharged_at__isnull=True)
        needs_cleaning = BedTurnover.objects.filter(bed__facility=self.fac).exclude(status=BedTurnover.Status.READY)
        beds = list(Bed.objects.filter(facility=self.fac, ward__in=[ward for ward, _, _ in WARDS])
                    .exclude(pk__in=occupied.values("bed_id")).exclude(pk__in=needs_cleaning.values("bed_id")))
        self.random.shuffle(beds)
        pats = self.random.sample(self.patients, k=min(len(self.patients), 7))
        now = timezone.now()
        for i, p in enumerate(pats):
            if i >= len(beds):
                break
            active = i < 4
            admitted_at = now - timedelta(days=self.random.randint(3, 6))
            visit = self.make_visit(p, admitted_at, V.CONSULTATION if active else V.COMPLETE, walk_in=True)
            discharged_at = None if active else now - timedelta(days=self.random.randint(0, 2))
            adm = Admission.objects.create(visit=visit, patient=p, bed=beds[i], discharged_at=discharged_at)
            Admission.objects.filter(pk=adm.pk).update(admitted_at=admitted_at)
            if active:
                for task in DischargeTask.Task.values:
                    DischargeTask.objects.create(admission=adm, task=task, owner=self.staff[R.INPATIENT],
                                                 completed_at=now if self.random.random() < 0.3 else None)

    def seed_insurance(self):
        bills = self.bills
        for b in self.random.sample(bills, k=min(len(bills), 15)):
            cov, _ = Coverage.objects.get_or_create(patient=b.visit.patient, payer=self.random.choice(PAYERS),
                                                    member_number=f"MEM{self.random.randint(100000, 999999)}")
            status = self.random.choice(["draft", "submitted", "submitted", "approved", "denied"])
            InsuranceClaim.objects.create(
                bill=b, coverage=cov, status=status, reference=f"CLM-{self.random.randint(10000, 99999)}",
                settlement_amount=b.total if status == "approved" else None,
                missing_documents="Synthetic discharge summary" if status == "denied" else "")
        return min(len(bills), 15)

    def seed_engagement(self):
        reception = self.staff[R.RECEPTION]
        today = timezone.localdate(timezone=IST)
        for _ in range(12):
            done = self.random.random() < 0.4
            Enquiry.objects.create(
                facility=self.fac, name=self.person(), source=self.random.choice(["phone", "website", "whatsapp"]),
                assignee=reception, due_date=today + timedelta(days=self.random.randint(-2, 4)),
                notes=self.random.choice(["Wants appointment with a cardiologist", "Asking about lab test prices", "Surgery callback request", "Video consultation enquiry"]),
                outcome="Sample enquiry resolved" if done else "", completed_at=timezone.now() if done else None)
        for p in self.random.sample(self.patients, k=min(len(self.patients), 15)):
            done = self.random.random() < 0.3
            FollowUp.objects.create(patient=p, assignee=self.random.choice([reception, self.random.choice(self.doctors)]),
                                    due_date=today + timedelta(days=self.random.randint(-3, 10)),
                                    reason=self.random.choice(["Review reports", "Blood pressure check", "Post-procedure review"]),
                                    outcome="Patient informed" if done else "", completed_at=timezone.now() if done else None)
        for patient in self.random.sample(self.patients, k=min(len(self.patients), 20)):
            Communication.objects.create(
                patient=patient, actor=reception, channel="sms", purpose="care", status="suppressed",
                body="Synthetic appointment reminder.", request_id=uuid.uuid4(),
            )
        template = MessageTemplate.objects.create(
            facility=self.fac, title="Demo health camp invite", language="en",
            body="Synthetic health check-up camp invitation.",
        )
        MessageTemplate.objects.create(
            facility=self.fac, title="Demo health camp invite (Hindi)", language="hi",
            body="डेमो स्वास्थ्य जाँच शिविर का निमंत्रण।",
        )
        Campaign.objects.create(facility=self.fac, title="Demo health camp", template=template, channel="sms",
                                scheduled_at=timezone.now(), executed_at=timezone.now())
        contacts = [ReferralContact.objects.create(facility=self.fac, clinician_name=f"Dr. {self.person()}",
                                                   facility_name=n)
                    for n in ("City Diagnostics", "Apex Heart Institute", "Sunrise Physiotherapy")]
        for p in self.random.sample(self.patients, k=min(len(self.patients), 6)):
            Referral.objects.create(facility=self.fac, patient=p, contact=self.random.choice(contacts),
                                    direction=self.random.choice(["inbound", "outbound"]), owner=reception,
                                    next_action=self.random.choice(["Share reports", "Confirm appointment", "Call patient"]))
