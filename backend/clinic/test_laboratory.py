from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from .access import grant_role
from .models import AuditEvent, Department, Facility, LabOrder, Organization, Patient, RoleAssignment, Visit

Role = RoleAssignment.Role


class LaboratoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        clinic = Organization.objects.create(name="Synthetic Lab Clinic")
        other = Organization.objects.create(name="Synthetic Other Clinic")
        cls.facility = Facility.objects.create(organization=clinic, name="Main")
        cls.satellite = Facility.objects.create(organization=clinic, name="Satellite")
        cls.external = Facility.objects.create(organization=other, name="Other")
        users = get_user_model()
        cls.doctor = users.objects.create_user(username="synthetic-ordering-doctor")
        cls.unassigned_doctor = users.objects.create_user(username="synthetic-other-doctor")
        cls.tech = users.objects.create_user(username="synthetic-lab-tech")
        cls.reviewer = users.objects.create_user(username="synthetic-reviewer")
        cls.reception = users.objects.create_user(username="synthetic-reception")
        for user, role in [(cls.doctor, Role.DOCTOR), (cls.unassigned_doctor, Role.DOCTOR), (cls.tech, Role.LAB),
                           (cls.reviewer, Role.REVIEWER), (cls.reception, Role.RECEPTION)]:
            grant_role(user=user, facility=cls.facility, role=role)
        grant_role(user=cls.tech, facility=cls.satellite, role=Role.LAB)
        patient = Patient.objects.create(facility=cls.facility, name="Synthetic Patient", birth_date="1990-01-01")
        dept = Department.objects.create(facility=cls.facility, name="Outpatient")
        cls.visit = Visit.objects.create(patient=patient, department=dept, doctor=cls.doctor,
                                         scheduled_at=timezone.now(), status=Visit.Status.CONSULTATION)

    def request(self, user, suffix="", *, data=None, facility=None, expected=200):
        self.client.force_login(user)
        facility = facility or self.facility
        path = f"/api/v1/organizations/{facility.organization_id}/facilities/{facility.pk}/laboratory/orders/{suffix}"
        response = self.client.get(path) if data is None else self.client.post(path, data, content_type="application/json")
        self.assertEqual(response.status_code, expected, response.content)
        return response.json()

    def order(self, **values):
        return {"visit": self.visit.pk, "name": "Synthetic Lab Test", "request_id": str(uuid4()), **values}

    def test_order_result_review_and_permissions(self):
        order = self.order()
        self.request(self.reception, data=order, expected=403)
        self.request(self.unassigned_doctor, data=order, expected=404)
        record = self.request(self.doctor, data=order, expected=201)
        self.assertEqual(self.request(self.doctor, data=order)["id"], record["id"])
        self.request(self.doctor, data={**order, "name": "Different"}, expected=409)
        self.assertEqual(LabOrder.objects.count(), 1)
        self.assertEqual(self.request(self.unassigned_doctor)["orders"], [])
        order_id = record["id"]
        result = f"{order_id}/result/"
        review = f"{order_id}/review/"
        self.request(self.tech, result, data={"result": "Synthetic result", "version": 0}, facility=self.satellite, expected=404)
        self.request(self.tech, facility=self.external, expected=403)
        self.request(self.doctor, result, data={"result": "Denied", "version": 0}, expected=403)
        self.request(self.reviewer, review, data={"version": 0}, expected=409)
        result_record = self.request(self.tech, result, data={"result": "Synthetic result", "version": 0})
        self.assertEqual(result_record["status"], "resulted")
        self.request(self.tech, result, data={"result": "Stale", "version": 0}, expected=409)
        self.request(self.tech, review, data={"version": 1}, expected=403)
        grant_role(user=self.tech, facility=self.facility, role=Role.REVIEWER)
        self.request(self.tech, review, data={"version": 1}, expected=403)
        reviewed = self.request(self.reviewer, review, data={"version": 1})
        self.assertEqual(reviewed["status"], "reviewed")
        self.request(self.tech, result, data={"result": "Locked", "version": 1}, expected=409)
        actions = list(AuditEvent.objects.filter(action__startswith="lab.").order_by("pk").values_list("action", flat=True))
        self.assertEqual(actions, ["lab.ordered", "lab.result_saved", "lab.reviewed"])

    def test_pagination_and_status_constraint(self):
        self.visit.status = Visit.Status.WAITING
        self.visit.save(update_fields=["status"])
        self.request(self.doctor, data=self.order(), expected=409)
        LabOrder.objects.bulk_create([LabOrder(visit=self.visit, name=f"Synthetic {index}", request_id=uuid4(),
                                              ordered_by=self.doctor) for index in range(51)])
        page = self.request(self.tech)
        self.assertEqual(len(page["orders"]), 50)
        older = self.request(self.tech, f"?before={page['next_before']}")
        self.assertEqual(len(older["orders"]), 1)
        self.assertIsNone(older["next_before"])
