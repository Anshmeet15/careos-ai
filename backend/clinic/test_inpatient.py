from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from .access import grant_role
from .models import Admission, AuditEvent, Bed, Department, Facility, Organization, Patient, RoleAssignment, Visit

R = RoleAssignment.Role


class InpatientTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        org = Organization.objects.create(name="Synthetic IPD")
        outside = Organization.objects.create(name="Synthetic Outside")
        cls.facility = Facility.objects.create(organization=org, name="Main")
        cls.satellite = Facility.objects.create(organization=org, name="Satellite")
        cls.external = Facility.objects.create(organization=outside, name="Foreign")
        users = get_user_model()
        cls.desk = users.objects.create_user(username="synthetic-desk")
        cls.other = users.objects.create_user(username="synthetic-reception")
        grant_role(user=cls.desk, facility=cls.facility, role=R.INPATIENT)
        grant_role(user=cls.desk, facility=cls.satellite, role=R.INPATIENT)
        grant_role(user=cls.other, facility=cls.facility, role=R.RECEPTION)
        cls.department = Department.objects.create(facility=cls.facility, name="Synthetic ward")
        patient = Patient.objects.create(facility=cls.facility, name="Synthetic Patient", birth_date="1990-01-01")
        second = Patient.objects.create(facility=cls.facility, name="Synthetic Second", birth_date="1990-01-01")
        cls.visits = [Visit.objects.create(patient=person, department=cls.department, doctor=cls.other,
                                           scheduled_at=timezone.now(), status=status)
                      for person, status in [(patient, Visit.Status.WAITING), (patient, Visit.Status.CONSULTATION),
                                             (second, Visit.Status.WAITING), (second, Visit.Status.BOOKED)]]

    def call(self, path, body=None, *, status=200, facility=None, user=None):
        facility = facility or self.facility
        self.client.force_login(user or self.desk)
        prefix = f"/api/v1/organizations/{facility.organization_id}/facilities/{facility.pk}/inpatient/"
        response = self.client.get(prefix + path) if body is None else self.client.post(
            prefix + path, body, content_type="application/json",
        )
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def test_admit_transfer_discharge_and_audit(self):
        first = self.call("beds/", {"ward": "Ward A", "label": "A1"}, status=201)["id"]
        second = self.call("beds/", {"ward": "Ward B", "label": "B1"}, status=201)["id"]
        self.call("admissions/", {"visit": self.visits[3].pk, "bed": first}, status=409)
        admit = {"visit": self.visits[0].pk, "bed": first}
        row = self.call("admissions/", admit, status=201)
        self.assertEqual(self.call("admissions/", admit), row)
        self.call("admissions/", {"visit": self.visits[1].pk, "bed": second}, status=409)
        self.call("admissions/", {"visit": self.visits[2].pk, "bed": first}, status=409)
        self.assertEqual([visit["id"] for visit in self.call("visits/")], [self.visits[2].pk])
        path = f"admissions/{row['id']}/change/"
        transfer = self.call(path, {"action": "transfer", "bed": second, "version": 1})
        self.assertEqual(transfer["bed"], second)
        self.assertEqual([bed["occupied"] for bed in self.call("beds/")], [False, True])
        self.call(path, {"action": "discharge", "version": 1}, status=409)
        self.assertTrue(self.call(path, {"action": "discharge", "version": 2})["discharged_at"])
        self.assertEqual([bed["occupied"] for bed in self.call("beds/")], [False, False])
        history = self.call("admissions/")
        self.assertEqual(history["active"], [])
        self.assertEqual(history["recent"][0]["id"], row["id"])
        event = AuditEvent.objects.get(action="ipd.transferred")
        self.assertEqual(event.details, {"previous_bed_id": first, "bed_id": second})
        self.assertEqual(AuditEvent.objects.filter(action="ipd.discharged").count(), 1)
        self.assertEqual(Admission.objects.count(), 1)

    def test_role_and_facility_boundaries(self):
        remote = Bed.objects.create(facility=self.satellite, ward="Satellite", label="S1")
        local = Bed.objects.create(facility=self.facility, ward="Main", label="M1")
        self.call("beds/", user=self.other, status=403)
        self.call("admissions/", facility=self.external, status=403)
        self.call("admissions/", {"visit": self.visits[0].pk, "bed": remote.pk}, status=404)
        self.call("admissions/", {"visit": self.visits[0].pk, "bed": remote.pk}, facility=self.satellite, status=404)
        row = self.call("admissions/", {"visit": self.visits[0].pk, "bed": local.pk}, status=201)
        path = f"admissions/{row['id']}/change/"
        self.call(path, {"action": "transfer", "bed": remote.pk, "version": 1}, status=404)
        self.call(path, {"action": "discharge", "version": 1}, facility=self.satellite, status=404)
        self.assertEqual(self.call("admissions/")["active"][0]["bed"], local.pk)
