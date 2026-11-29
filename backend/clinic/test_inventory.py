from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase

from .access import grant_role
from .models import AuditEvent, Department, Facility, Organization, RoleAssignment, Supply, SupplyMovement


class InventoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model()
        cls.clerk = users.objects.create_user(username="synthetic-inventory")
        cls.reception = users.objects.create_user(username="synthetic-reception")
        hospital = Organization.objects.create(name="Synthetic Stock Hospital")
        cls.facility = Facility.objects.create(organization=hospital, name="Main")
        cls.satellite = Facility.objects.create(organization=hospital, name="Satellite")
        other = Organization.objects.create(name="Other Synthetic Hospital")
        cls.external = Facility.objects.create(organization=other, name="Main")
        cls.department = Department.objects.create(facility=cls.facility, name="OPD")
        cls.foreign = Department.objects.create(facility=cls.satellite, name="Stores")
        role = RoleAssignment.Role
        for facility in (cls.facility, cls.satellite):
            grant_role(user=cls.clerk, facility=facility, role=role.INVENTORY)
        grant_role(user=cls.reception, facility=cls.facility, role=role.RECEPTION)

    def call(self, path, values=None, *, expected=200, facility=None, user=None):
        facility = facility or self.facility
        self.client.force_login(user or self.clerk)
        root = f"/api/v1/organizations/{facility.organization_id}/facilities/{facility.pk}/inventory/"
        response = self.client.get(root + path) if values is None else self.client.post(
            root + path, values, content_type="application/json",
        )
        self.assertEqual(response.status_code, expected, response.content)
        return response.json()

    def test_receive_issue_retry_and_insufficient_stock(self):
        form = {"name": "Synthetic supply", "unit": "box"}
        supply = self.call("supplies/", form, expected=201)
        self.assertEqual(self.call("supplies/", form)["id"], supply["id"])
        path = f"supplies/{supply['id']}/movements/"
        receipt = {"quantity": 10, "request_id": str(uuid4())}
        self.assertEqual(self.call(path, receipt, expected=201)["remaining"], 10)
        self.call(path, receipt)
        issue = {"quantity": 3, "request_id": str(uuid4()), "department": self.department.pk}
        issued = self.call(path, issue, expected=201)
        self.assertEqual(issued["remaining"], 7)
        self.assertEqual(self.call(path, issue), issued)
        self.call(path, {**issue, "quantity": 2}, expected=409)
        self.call(path, {**issue, "quantity": 8, "request_id": str(uuid4())}, expected=409)
        self.call(path, {**issue, "quantity": 0, "request_id": str(uuid4())}, expected=400)
        self.assertEqual(self.call("supplies/")[0]["stock"], 7)
        self.assertEqual(SupplyMovement.objects.count(), 2)
        self.assertEqual(self.call("history/")[0]["department"], "OPD")
        self.assertEqual(AuditEvent.objects.filter(action="inventory.issued").count(), 1)

    def test_permissions_and_department_scope(self):
        item = Supply.objects.create(facility=self.facility, name="Synthetic supplies", unit="box", stock=10)
        path = f"supplies/{item.pk}/movements/"
        body = {"quantity": 1, "request_id": str(uuid4()), "department": self.foreign.pk}
        self.call("supplies/", user=self.reception, expected=403)
        self.call("history/", facility=self.external, expected=403)
        self.call(path, body, facility=self.satellite, expected=404)
        self.call(path, body, expected=404)
        item.refresh_from_db()
        self.assertEqual(item.stock, 10)
        self.assertEqual(self.call("history/"), [])
