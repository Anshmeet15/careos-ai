from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .access import grant_role
from .front_desk import CLINIC_TIME
from .models import (
    Attachment, AuditEvent, Bed, Bill, Coverage, Department, Facility, InsuranceClaim, Organization, Patient,
    RoleAssignment,
)

Role = RoleAssignment.Role


class FrontDeskTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        org = Organization.objects.create(name="Synthetic clinic")
        cls.facility = Facility.objects.create(organization=org, name="Main")
        cls.other = Facility.objects.create(organization=org, name="Other")
        cls.foreign = Facility.objects.create(
            organization=Organization.objects.create(name="Synthetic external"), name="External",
        )
        cls.department = Department.objects.create(facility=cls.facility, name="General")
        cls.reception = get_user_model().objects.create_user(username="synthetic-reception")
        cls.doctor = get_user_model().objects.create_user(username="synthetic-doctor")
        cls.billing = get_user_model().objects.create_user(username="synthetic-billing")
        cls.outsider = get_user_model().objects.create_user(username="synthetic-other")
        for user, facility, role in [
            (cls.reception, cls.facility, Role.RECEPTION), (cls.doctor, cls.facility, Role.DOCTOR),
            (cls.billing, cls.facility, Role.BILLING), (cls.outsider, cls.other, Role.RECEPTION),
        ]:
            grant_role(user=user, facility=facility, role=role)
        cls.patient = Patient.objects.create(
            facility=cls.facility, name="Synthetic existing", birth_date="1994-03-01", phone="00012345",
        )
        cls.other_patient = Patient.objects.create(
            facility=cls.other, name="Synthetic outside", birth_date="1994-03-01", phone="00012345",
        )

    def call(self, user, path, data=None, *, status=200, facility=None):
        facility = facility or self.facility
        prefix = f"/api/v1/organizations/{facility.organization_id}/facilities/{facility.pk}/"
        client = APIClient()
        client.force_login(user)
        response = client.get(prefix + path) if data is None else client.post(prefix + path, data, format="json")
        self.assertEqual(response.status_code, status)
        self.assertIn("no-store", response.headers.get("Cache-Control", ""))
        return response.json()

    def test_directory_profile_and_shift_flow(self):
        reception = self.reception
        for query in ("existing", f"P-{self.patient.pk}", self.patient.phone):
            result = self.call(reception, "patient-directory/", {"query": query})
            self.assertEqual([row["id"] for row in result["records"]], [self.patient.pk])
        self.call(self.billing, "patient-directory/", {}, status=403)
        for facility in (self.other, self.foreign):
            self.call(reception, "patient-directory/", {}, facility=facility, status=403)
        self.call(reception, f"patients/{self.other_patient.pk}/", status=404)

        values = {"name": "Synthetic relative", "birth_date": "2000-03-01", "phone": self.patient.phone}
        matches = self.call(reception, "patient-duplicates/", values)
        self.assertEqual([row["id"] for row in matches], [self.patient.pk])
        patient = self.call(reception, "patients/", values, status=201)
        scheduled = timezone.now() + timedelta(minutes=1)
        booking = self.call(reception, "appointments/", {
            "patient": patient["id"], "department": self.department.pk, "doctor": self.doctor.pk,
            "scheduled_at": scheduled.isoformat(),
        }, status=201)
        directory = self.call(reception, "patient-directory/", {"query": f"P-{patient['id']}"})
        self.assertIsNotNone(directory["records"][0]["next_appointment"])
        self.call(self.billing, f"appointments/{booking['id']}/change/", {"action": "check-in"}, status=403)
        self.call(reception, f"appointments/{booking['id']}/change/", {"action": "check-in"})
        shift = self.call(reception, "shift/")
        self.assertEqual(shift["counts"]["waiting"], 1)
        self.assertEqual(shift["worklist"][0]["status"], "waiting")
        self.assertIsNone(self.call(self.billing, "shift/")["worklist"])
        Attachment.objects.create(patient_id=patient["id"], title="Synthetic form", original="synthetic.png", mime="PNG")
        for role in (Role.INPATIENT, Role.INSURANCE):
            grant_role(user=reception, facility=self.facility, role=role)
        bed = Bed.objects.create(facility=self.facility, ward="Synthetic ward", label="A1")
        Bed.objects.create(facility=self.facility, ward="Synthetic ward", label="A2")
        Bed.objects.create(facility=self.other, ward="Synthetic other ward", label="A1")
        admission = self.call(reception, "inpatient/admissions/", {
            "visit": booking["id"], "bed": bed.pk,
        }, status=201)
        bill = Bill.objects.create(visit_id=booking["id"], items=[], total="100.00")
        coverage = Coverage.objects.create(patient_id=patient["id"], payer="Synthetic insurer", member_number="S001")
        claim = InsuranceClaim.objects.create(bill=bill, coverage=coverage)
        counts = self.call(reception, "shift/")["counts"]
        self.assertEqual({key: counts[key] for key in ("occupied", "available", "insurance")},
                         {"occupied": 1, "available": 1, "insurance": 1})
        self.assertEqual(self.call(reception, "insurance/claims/?status=pending")[0]["id"], claim.pk)
        self.call(reception, f"inpatient/admissions/{admission['id']}/change/", {
            "action": "discharge", "version": admission["version"],
        })
        profile = self.call(reception, f"patients/{patient['id']}/")
        self.assertEqual({row["label"] for row in profile["timeline"]},
                         {"Appointment", "OPD check-in", "Admitted", "Discharged", "Document uploaded"})
        self.call(self.doctor, f"patients/{patient['id']}/", status=403)
        directory = self.call(reception, "patient-directory/", {"query": f"P-{patient['id']}"})
        self.assertIsNotNone(directory["records"][0]["last_visit"])
        self.assertIsNone(directory["records"][0]["next_appointment"])

    def test_follow_up_permissions_and_completion_retry(self):
        today = timezone.localdate(timezone=CLINIC_TIME)
        payload = {"patient": self.patient.pk, "assignee": self.doctor.pk, "due_date": today.isoformat()}
        staff = self.call(self.reception, "follow-ups/assignees/")
        self.assertNotIn(self.outsider.pk, [row["id"] for row in staff])
        self.call(self.doctor, "follow-ups/", payload, status=403)
        self.call(self.reception, "follow-ups/", {**payload, "assignee": self.outsider.pk}, status=404)
        self.call(self.reception, "follow-ups/", {**payload, "patient": self.other_patient.pk}, status=404)
        row = self.call(self.reception, "follow-ups/", payload, status=201)
        for view, date in [("overdue", today - timedelta(days=1)), ("upcoming", today + timedelta(days=1))]:
            created = self.call(self.reception, "follow-ups/", {**payload, "due_date": date.isoformat()}, status=201)
            self.assertEqual(self.call(self.doctor, f"follow-ups/?view={view}"), [created])
        self.assertEqual(self.call(self.doctor, "follow-ups/?view=today"), [row])
        self.assertEqual(self.call(self.billing, "follow-ups/?view=today"), [])
        path = f"follow-ups/{row['id']}/complete/"
        self.call(self.billing, path, {"outcome": "Synthetic outcome"}, status=404)
        self.call(self.outsider, path, {"outcome": "Synthetic outcome"}, facility=self.other, status=404)
        completed = self.call(self.doctor, path, {"outcome": "Synthetic outcome"})
        self.assertEqual(completed, self.call(self.doctor, path, {"outcome": "Synthetic outcome"}))
        self.call(self.doctor, path, {"outcome": "Different"}, status=409)
        self.assertEqual(self.call(self.reception, "follow-ups/?view=completed"), [completed])
        self.assertEqual(AuditEvent.objects.filter(action="followup.completed", subject_id=row["id"]).count(), 1)
