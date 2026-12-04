from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from .access import grant_role
from .models import AuditEvent, Bill, Department, Facility, Organization, RoleAssignment

R = RoleAssignment.Role


class WorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        org = Organization.objects.create(name="Synthetic clinic")
        other = Organization.objects.create(name="Synthetic foreign organization")
        cls.facility = Facility.objects.create(organization=org, name="Main")
        cls.satellite = Facility.objects.create(organization=org, name="Satellite")
        cls.foreign = Facility.objects.create(organization=other, name="Foreign")
        cls.staff = {}
        for role in (R.ADMIN, R.RECEPTION, R.DOCTOR, R.REVIEWER, R.BILLING):
            user = get_user_model().objects.create_user(username=f"synthetic-{role}")
            cls.staff[role] = user
            grant_role(user=user, facility=cls.facility, role=role)
        cls.foreign_department = Department.objects.create(facility=cls.satellite, name="Other unit")

    def call(self, role, path, data=None, expected=200, facility=None):
        self.client.force_login(self.staff[role])
        facility = facility or self.facility
        base = f"/api/v1/organizations/{facility.organization_id}/facilities/{facility.pk}/"
        if data is None:
            response = self.client.get(base + path)
        else:
            response = self.client.post(base + path, data, content_type="application/json")
        self.assertEqual(response.status_code, expected, response.content)
        return response.json()

    def test_schedule_date_range_uses_ist_and_facility_permissions(self):
        department = self.call(R.ADMIN, "departments/", {"name": "Outpatient"}, 201)
        patient = self.call(R.RECEPTION, "patients/", {"name": "Synthetic schedule", "birth_date": "1990-04-19"}, 201)
        booking = {"patient": patient["id"], "department": department["id"], "doctor": self.staff[R.DOCTOR].pk}
        visits = [
            self.call(R.RECEPTION, "appointments/", {**booking, "scheduled_at": slot}, 201)["id"]
            for slot in ("2027-01-01T18:29:00Z", "2027-01-01T18:30:00Z", "2027-01-02T18:30:00Z")
        ]
        day = "appointments/?from=2027-01-02&days=1"
        week = "appointments/?from=2027-01-02&days=7"
        self.assertEqual([row["id"] for row in self.call(R.RECEPTION, day)], visits[1:2])
        self.assertEqual([row["id"] for row in self.call(R.RECEPTION, week)], visits[1:])
        self.call(R.RECEPTION, "appointments/?from=invalid", expected=400)
        self.call(R.RECEPTION, "appointments/?from=2027-01-02&days=30", expected=400)
        self.call(R.RECEPTION, day, expected=403, facility=self.satellite)
        self.assertEqual(self.call(R.DOCTOR, day), [])

    def test_registration_to_receipt_and_audit(self):
        department = self.call(R.ADMIN, "departments/", {"name": "Synthetic outpatient"}, 201)
        self.call(R.RECEPTION, "departments/", {"name": "Denied"}, 403)
        self.call(R.ADMIN, "staff/", {
            "username": "synthetic-clerk", "password": "Synthetic-Long-4827-Password", "role": R.RECEPTION,
        }, 201)
        data = {"name": "Synthetic patient", "birth_date": "1990-04-19", "phone": "0000000000"}
        self.call(R.ADMIN, "patients/", data, 403)
        patient = self.call(R.RECEPTION, "patients/", data, 201)
        self.assertEqual(self.call(R.RECEPTION, "patient-search/", {"query": f"P-{patient['id']}"}), [patient])
        self.assertEqual(self.call(R.RECEPTION, "patient-search/", {"query": "unmatched"}), [])
        for facility in (self.satellite, self.foreign):
            self.call(R.RECEPTION, "patient-search/", {"query": "Synthetic"}, 403, facility)
        booking = {"patient": patient["id"], "department": department["id"], "doctor": self.staff[R.DOCTOR].pk,
                   "scheduled_at": timezone.now().isoformat()}
        self.call(R.RECEPTION, "appointments/", {**booking, "department": self.foreign_department.pk}, 404)
        cancelled = self.call(R.RECEPTION, "appointments/", booking, 201)
        cancel_path = f"appointments/{cancelled['id']}/change/"
        self.assertEqual(self.call(R.RECEPTION, cancel_path, {"action": "cancel"})["status"], "cancelled")
        self.call(R.RECEPTION, cancel_path, {"action": "check-in"}, 409)
        appointment = self.call(R.RECEPTION, "appointments/", booking, 201)
        path = f"appointments/{appointment['id']}/"
        self.call(R.RECEPTION, path + "change/", {"action": "reschedule", "scheduled_at": booking["scheduled_at"]})
        first = self.call(R.RECEPTION, path + "change/", {"action": "check-in"})
        self.assertEqual(self.call(R.RECEPTION, path + "change/", {"action": "check-in"}), first)
        self.assertEqual(self.call(R.RECEPTION, "dashboard/")["waiting"], 1)
        self.call(R.DOCTOR, path + "change/", {"action": "start"})
        self.assertEqual(self.call(R.DOCTOR, "dashboard/")["consultation"], 1)
        note = self.call(R.DOCTOR, path + "note/", {"text": "Synthetic draft", "version": 0})
        self.call(R.DOCTOR, path + "note/", {"text": "Stale draft", "version": 0}, 409)
        self.call(R.DOCTOR, path + "sign/", {"version": note["version"]}, 403)
        grant_role(user=self.staff[R.DOCTOR], facility=self.facility, role=R.REVIEWER)
        self.call(R.DOCTOR, path + "sign/", {"version": note["version"]}, 403)
        items = {"items": [{"description": "Synthetic service", "amount": "125.50"}]}
        self.call(R.BILLING, path + "bill/", items, 409)
        self.call(R.REVIEWER, path + "sign/", {"version": note["version"]})
        bill = self.call(R.BILLING, path + "bill/", items, 201)
        self.assertEqual(bill["total"], "125.50")
        self.assertEqual(self.call(R.BILLING, path + "bill/", items), bill)
        self.call(R.BILLING, path + "bill/", {"items": [{"description": "Different", "amount": "1.00"}]}, 409)
        self.assertEqual(Bill.objects.count(), 1)
        self.assertEqual(self.call(R.BILLING, path + "bill/")["bill"], bill)
        audit = self.call(R.ADMIN, "audit/")
        self.assertTrue({"patient.registered", "note.signed", "receipt.issued"}.issubset({row["action"] for row in audit}))
        self.assertEqual(AuditEvent.objects.filter(action="appointment.checked_in").count(), 1)
