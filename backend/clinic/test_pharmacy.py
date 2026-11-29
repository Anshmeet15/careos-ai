from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from .access import grant_role
from .models import AuditEvent, Department, Facility, Medicine, Note, Organization, Patient, PharmacyMovement, RoleAssignment, Visit

Role = RoleAssignment.Role


class PharmacyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model()
        cls.user = users.objects.create_user(username="synthetic-pharmacist")
        cls.other = users.objects.create_user(username="synthetic-receptionist")
        organization = Organization.objects.create(name="Synthetic Pharmacy")
        external = Organization.objects.create(name="Synthetic External Pharmacy")
        cls.facility = Facility.objects.create(organization=organization, name="Main")
        cls.satellite = Facility.objects.create(organization=organization, name="Satellite")
        cls.external = Facility.objects.create(organization=external, name="External")
        grant_role(user=cls.user, facility=cls.facility, role=Role.PHARMACY)
        grant_role(user=cls.user, facility=cls.satellite, role=Role.PHARMACY)
        grant_role(user=cls.other, facility=cls.facility, role=Role.RECEPTION)

        for facility in (cls.facility, cls.satellite):
            patient = Patient.objects.create(facility=facility, name="Synthetic patient", birth_date="1990-01-01")
            department = Department.objects.create(facility=facility, name="Outpatient")
            visit = Visit.objects.create(patient=patient, department=department, doctor=cls.other,
                                         scheduled_at=timezone.now(), status=Visit.Status.COMPLETE)
            Note.objects.create(visit=visit, text="Synthetic note", signed_at=timezone.now(), signed_by=cls.user)
            if facility == cls.facility:
                cls.visit = visit
                cls.pending = Visit.objects.create(patient=patient, department=department, doctor=cls.other,
                                                    scheduled_at=timezone.now())
            else:
                cls.foreign_visit = visit

    def call(self, route, values=None, *, facility=None, user=None, status=200):
        facility = facility or self.facility
        self.client.force_login(user or self.user)
        prefix = f"/api/v1/organizations/{facility.organization_id}/facilities/{facility.pk}/pharmacy/"
        response = self.client.get(prefix + route) if values is None else self.client.post(
            prefix + route, values, content_type="application/json",
        )
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def test_catalog_receiving_dispensing_and_retries(self):
        named = {"name": "Synthetic item"}
        medicine = self.call("medicines/", named, status=201)
        self.assertEqual(self.call("medicines/", named)["id"], medicine["id"])
        path = f"medicines/{medicine['id']}/movements/"
        receiving = {"quantity": 10, "request_id": str(uuid4())}
        self.assertEqual(self.call(path, receiving, status=201)["remaining"], 10)
        self.assertEqual(self.call(path, receiving)["remaining"], 10)
        dispensing = {"quantity": 3, "request_id": str(uuid4()), "visit": self.visit.pk}
        movement = self.call(path, dispensing, status=201)
        self.assertEqual(movement["remaining"], 7)
        self.assertEqual(self.call(path, dispensing), movement)
        self.call(path, {**dispensing, "quantity": 4}, status=409)
        self.call(path, {**dispensing, "quantity": 8, "request_id": str(uuid4())}, status=409)
        self.call(path, {**dispensing, "quantity": 0, "request_id": str(uuid4())}, status=400)
        self.assertEqual(self.call("medicines/")[0]["stock"], 7)
        self.assertEqual(PharmacyMovement.objects.count(), 2)
        self.assertEqual(self.call("history/")[0]["visit"], self.visit.pk)
        self.assertEqual(AuditEvent.objects.filter(action="pharmacy.dispensed").count(), 1)

    def test_permissions_and_signed_visit_scope(self):
        medicine = Medicine.objects.create(facility=self.facility, name="Synthetic stock", stock=10)
        path = f"medicines/{medicine.pk}/movements/"
        base = {"quantity": 1, "request_id": str(uuid4())}
        self.call("medicines/", user=self.other, status=403)
        self.call("medicines/", facility=self.external, status=403)
        self.call(path, base, facility=self.satellite, status=404)
        self.call(path, {**base, "visit": self.foreign_visit.pk}, status=404)
        self.call(path, {**base, "visit": self.pending.pk}, status=404)
        self.assertEqual([row["id"] for row in self.call("visits/")], [self.visit.pk])
        self.assertEqual(self.call("history/"), [])
        medicine.refresh_from_db()
        self.assertEqual(medicine.stock, 10)
