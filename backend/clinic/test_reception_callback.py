from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from .models import AuditEvent, Enquiry, Facility, Organization, Patient, RoleAssignment


class ReceptionCallbackTests(TestCase):
    def test_callback_routes_to_configured_reception(self):
        organization = Organization.objects.create(name="Synthetic")
        site = Facility.objects.create(organization=organization, name="Main")
        other = Facility.objects.create(organization=organization, name="Satellite")
        user = get_user_model().objects.create_user(username="synthetic-reception")
        RoleAssignment.objects.create(facility=other, user=user, role=RoleAssignment.Role.RECEPTION)
        self.enterContext(self.settings(PATIENT_PORTAL_FACILITY_ID=site.pk))
        guest = APIClient(enforce_csrf_checks=True)
        url = "/api/v1/hospital/reception-callback/"
        data = {"name": "Synthetic callback", "phone": "9000000000", "facility": other.pk}
        self.assertEqual(guest.post(url, data).status_code, 403)
        csrf = guest.get("/api/v1/auth/session/").json()["csrfToken"]
        self.assertEqual(guest.post(url, {**data, "phone": "123"}, HTTP_X_CSRFTOKEN=csrf).status_code, 400)
        self.assertEqual(guest.post(url, data, HTTP_X_CSRFTOKEN=csrf).status_code, 409)
        RoleAssignment.objects.create(facility=site, user=user, role=RoleAssignment.Role.RECEPTION)
        response = guest.post(url, data, HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code, 201)
        enquiry = Enquiry.objects.get(pk=response.json()["id"])
        self.assertEqual((enquiry.facility, enquiry.assignee), (site, user))
        self.assertEqual(enquiry.notes, "Reception callback · Non-urgent")
        self.assertTrue(AuditEvent.objects.filter(
            action="reception.callback_requested", facility=site, subject_id=enquiry.pk,
        ).exists())
        self.assertFalse(Patient.objects.exists())
