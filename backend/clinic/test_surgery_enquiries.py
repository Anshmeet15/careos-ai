from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from .models import AuditEvent, Enquiry, Facility, Organization, RoleAssignment, Patient


class SurgeryTests(TestCase):
    url = "/api/v1/hospital/surgeries/"

    def setUp(self):
        org = Organization.objects.create(name="Synthetic demo")
        self.site = Facility.objects.create(name="Synthetic site", organization=org)
        self.other = Facility.objects.create(name="Other", organization=org)
        self.enterContext(self.settings(PATIENT_PORTAL_FACILITY_ID=self.site.pk))
        self.client = APIClient(enforce_csrf_checks=True)
        self.token = self.client.get("/api/v1/auth/session/").json()["csrfToken"]
        self.data = dict(name="Synthetic guest", city="Demo city", phone="9000000010",
                         reason="Cost estimate", procedure="Hernia repair")
        for facility in [self.other, self.site]:
            user = get_user_model().objects.create_user(username=f"synthetic-reception-{facility.pk}")
            RoleAssignment.objects.create(facility=facility, user=user, role=RoleAssignment.Role.RECEPTION)

    def send(self, **changes):
        return self.client.post(self.url, {**self.data, **changes}, HTTP_X_CSRFTOKEN=self.token)

    def test_callback(self):
        self.assertEqual(self.client.post(self.url, self.data).status_code, 403)
        response = self.send(facility=self.other.pk)
        self.assertEqual(response.status_code, 201)
        row = Enquiry.objects.get(pk=response.json()["id"])
        self.assertEqual(row.facility, self.site)
        self.assertEqual(row.assignee.roleassignment_set.get().facility, self.site)
        self.assertIn("Surgery callback · Cost estimate · Hernia repair", row.notes)
        self.assertTrue(AuditEvent.objects.filter(action="surgery.callback_requested", facility=self.site).exists())
        self.assertFalse(Patient.objects.exists())
        self.assertIsNone(self.client.get("/api/v1/auth/session/").json()["username"])
        options = self.client.get(self.url).json()
        self.assertEqual(set(options), {"groups", "reasons", "unsure"})
        self.assertEqual(self.send(procedure=options["unsure"], city="").status_code, 201)

    def test_validation_and_unavailable_reception(self):
        for change in [{"procedure": "Unknown"}, {"phone": "1234"}, {"reason": "other"}, {"name": ""}]:
            self.assertEqual(self.send(**change).status_code, 400)
        RoleAssignment.objects.filter(facility=self.site).delete()
        self.assertEqual(self.send().status_code, 409)
        self.assertFalse(Enquiry.objects.exists())
