from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from .access import grant_role
from .models import AuditEvent, Bill, Department, Facility, InsuranceClaim, Organization, Patient, RoleAssignment, Visit

R = RoleAssignment.Role


class InsuranceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        org = Organization.objects.create(name="Synthetic Insurance")
        external = Organization.objects.create(name="Synthetic Other")
        cls.facility = Facility.objects.create(organization=org, name="Main")
        cls.other_facility = Facility.objects.create(organization=org, name="Satellite")
        cls.external = Facility.objects.create(organization=external, name="Other")
        users = get_user_model()
        cls.desk = users.objects.create_user(username="synthetic-insurance")
        cls.billing = users.objects.create_user(username="synthetic-billing")
        grant_role(user=cls.desk, facility=cls.facility, role=R.INSURANCE)
        grant_role(user=cls.desk, facility=cls.other_facility, role=R.INSURANCE)
        grant_role(user=cls.billing, facility=cls.facility, role=R.BILLING)
        cls.person, cls.bill = cls.make_bill(cls.facility)
        cls.foreign, cls.foreign_bill = cls.make_bill(cls.other_facility)

    @classmethod
    def make_bill(cls, facility):
        patient = Patient.objects.create(facility=facility, name="Synthetic Insured", birth_date="1990-01-01")
        department = Department.objects.create(facility=facility, name="Synthetic unit")
        visit = Visit.objects.create(patient=patient, department=department, doctor=cls.billing,
                                     scheduled_at=timezone.now(), status=Visit.Status.COMPLETE)
        return patient, Bill.objects.create(visit=visit, total="125.50", items=[])

    def call(self, route, body=None, *, status=200, facility=None, user=None):
        facility = facility or self.facility
        self.client.force_login(user or self.desk)
        url = f"/api/v1/organizations/{facility.organization_id}/facilities/{facility.pk}/insurance/{route}"
        response = self.client.get(url) if body is None else self.client.post(url, body, content_type="application/json")
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def create_policy(self, patient=None, **kwargs):
        return self.call("coverage/", {"patient": (patient or self.person).pk, "payer": "Synthetic Payer",
                                       "member_number": "SYN-4826"}, status=201, **kwargs)["id"]

    def test_coverage_claim_and_transition_retries(self):
        policy = self.create_policy()
        self.assertEqual(self.call(f"coverage/?patient={self.person.pk}")[0]["id"], policy)
        self.assertEqual(self.call("patient-search/", {"query": f"P-{self.person.pk}"})[0]["id"], self.person.pk)
        self.assertEqual([row["id"] for row in self.call("bills/")], [self.bill.pk])
        draft = {"bill": self.bill.pk, "coverage": policy}
        claim = self.call("claims/", draft, status=201)
        self.assertEqual(self.call("claims/", draft)["id"], claim["id"])
        self.assertEqual(claim["amount"], "125.50")
        self.assertEqual(self.call("bills/"), [])
        path = f"claims/{claim['id']}/status/"
        self.call(path, {"status": "approved"}, status=409)
        self.call(path, {"status": "submitted"}, status=400)
        external = {"status": "submitted", "reference": "SYN-CLAIM-01"}
        self.call(path, external)
        self.call(path, external)
        denied = self.call(path, {"status": "denied"})
        self.assertEqual(denied["reference"], "SYN-CLAIM-01")
        self.call(path, {"status": "approved"}, status=409)
        self.assertEqual(InsuranceClaim.objects.count(), 1)
        self.assertEqual(AuditEvent.objects.filter(action="insurance.claim_submitted").count(), 1)

    def test_scope_and_approved_decision(self):
        coverage = self.create_policy()
        self.call("coverage/", user=self.billing, status=403)
        self.call("claims/", facility=self.external, status=403)
        self.call("coverage/", {"patient": self.foreign.pk, "payer": "Outside", "member_number": "No"}, status=404)
        foreign_policy = self.create_policy(patient=self.foreign, facility=self.other_facility)
        self.call("claims/", {"bill": self.bill.pk, "coverage": foreign_policy}, status=404)
        self.call("claims/", {"bill": self.foreign_bill.pk, "coverage": coverage}, status=404)
        claim = self.call("claims/", {"bill": self.bill.pk, "coverage": coverage}, status=201)
        path = f"claims/{claim['id']}/status/"
        self.call(path, {"status": "submitted", "reference": "SYN-CLAIM-02"}, facility=self.other_facility, status=404)
        self.call(path, {"status": "submitted", "reference": "SYN-CLAIM-02"})
        self.call(path, {"status": "approved", "reference": "changed"}, status=409)
        self.assertEqual(self.call(path, {"status": "approved"})["status"], "approved")
