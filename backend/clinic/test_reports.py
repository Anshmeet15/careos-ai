from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone as django_timezone

from .access import grant_role
from .models import Bill, Department, Facility, Medicine, Organization, Patient, RoleAssignment, Visit


class ReportsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        org = Organization.objects.create(name="Synthetic Reports")
        cls.facility = Facility.objects.create(organization=org, name="Main")
        cls.other = Facility.objects.create(organization=org, name="Satellite")
        users = get_user_model()
        cls.admin = users.objects.create_user(username="synthetic-report-admin")
        cls.reception = users.objects.create_user(username="synthetic-report-reception")
        grant_role(user=cls.admin, facility=cls.facility, role=RoleAssignment.Role.ADMIN)
        grant_role(user=cls.reception, facility=cls.facility, role=RoleAssignment.Role.RECEPTION)
        for facility in (cls.facility, cls.other):
            patient = Patient.objects.create(facility=facility, name="Synthetic report patient", birth_date="1990-01-01")
            dept = Department.objects.create(facility=facility, name="Synthetic ward")
            times = [datetime(2026, 11, 29, 18, 29, tzinfo=timezone.utc),
                     datetime(2026, 11, 29, 18, 30, tzinfo=timezone.utc),
                     datetime(2026, 11, 30, 18, 30, tzinfo=timezone.utc)]
            for scheduled in times:
                visit = Visit.objects.create(patient=patient, department=dept, doctor=cls.reception,
                                             scheduled_at=scheduled, status=Visit.Status.COMPLETE)
                bill = Bill.objects.create(visit=visit, items=[], total=Decimal("125.50"))
                Bill.objects.filter(pk=bill.pk).update(issued_at=scheduled)
            Medicine.objects.create(facility=facility, name="Synthetic medicine", stock=0)

    def call(self, *, user=None, facility=None, **params):
        facility = facility or self.facility
        self.client.force_login(user or self.admin)
        root = f"/api/v1/organizations/{facility.organization_id}/facilities/{facility.pk}/"
        return self.client.get(root + "reports/summary/", params)

    def test_inclusive_local_date_scoped_totals_and_current_stock(self):
        response = self.call(start="2026-11-30", end="2026-11-30")
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(data["appointments"], {"total": 1, "cancelled": 0, "completed": 1})
        self.assertEqual(data["billing"], {"issued": 1, "total": "125.50"})
        self.assertEqual(data["pharmacy"], {"items": 1, "out_of_stock": 1, "dispenses": 0})
        empty = self.call(start="2026-01-01", end="2026-01-02").json()
        self.assertEqual(empty["billing"], {"issued": 0, "total": "0.00"})
        self.assertEqual(empty["pharmacy"]["out_of_stock"], 1)
        self.assertEqual(self.call().json()["end"], django_timezone.localdate(
            timezone=ZoneInfo("Asia/Kolkata")).isoformat())

    def test_permissions_and_date_validation(self):
        self.assertEqual(self.call(user=self.reception).status_code, 403)
        self.assertEqual(self.call(facility=self.other).status_code, 403)
        self.assertEqual(self.call(start="2026-11-30", end="2026-11-29").status_code, 400)
        self.assertEqual(self.call(start="2026-02-31").status_code, 400)
