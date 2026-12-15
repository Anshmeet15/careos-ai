from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from .models import AuditEvent, ContactMessage, Facility, Organization, RoleAssignment


class ContactInboxTests(TestCase):
    intake = "/api/v1/hospital/contact/"

    def test_private_inbox_and_idempotent_public_intake(self):
        org = Organization.objects.create(name="Synthetic contact facility")
        facility = Facility.objects.create(organization=org, name="Reception")
        other = Facility.objects.create(organization=org, name="Other reception")
        inbox = f"/api/v1/organizations/{org.pk}/facilities/{facility.pk}/contact-messages/"
        other_inbox = f"/api/v1/organizations/{org.pk}/facilities/{other.pk}/contact-messages/"
        data = {"name": "Demo visitor", "email": "visitor@example.invalid",
                "message": "Synthetic contact enquiry.", "request_key": uuid4().hex}
        guest = APIClient(enforce_csrf_checks=True, REMOTE_ADDR="192.0.2.36")
        with self.settings(PATIENT_PORTAL_FACILITY_ID=facility.pk):
            self.assertEqual(guest.post(self.intake, data).status_code, 403)
            token = guest.get("/api/v1/auth/session/").json()["csrfToken"]
            result = guest.post(self.intake, data, HTTP_X_CSRFTOKEN=token)
            self.assertEqual(result.status_code, 201, result.content)
            retry = guest.post(self.intake, data, HTTP_X_CSRFTOKEN=token)
            self.assertEqual(retry.status_code, 200)
            self.assertEqual(retry.json(), result.json())
        self.assertEqual(ContactMessage.objects.count(), 1)
        self.assertEqual(AuditEvent.objects.get(action="contact.received").details, {})
        self.assertEqual(guest.get(inbox).status_code, 403)
        staff = get_user_model().objects.create_user(username="demo-contact-reception")
        RoleAssignment.objects.create(user=staff, facility=facility, role=RoleAssignment.Role.RECEPTION)
        self.client.force_login(staff)
        response = self.client.get(inbox)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["messages"][0]["message"], data["message"])
        self.assertEqual(self.client.get(other_inbox).status_code, 403)
