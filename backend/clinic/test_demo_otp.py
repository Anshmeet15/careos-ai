from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from .access import grant_role
from .models import Department, Facility, Organization, PatientPortalAccount, RoleAssignment


@override_settings(DEMO_OTP=True)
class DemoOTPTests(TestCase):
    url = "/api/v1/auth/demo-otp/"
    registration = {"mode": "register", "phone": "9000000002", "name": "Synthetic Demo Two",
                    "birth_date": "1992-01-01"}

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        org = Organization.objects.create(name="Synthetic Demo Hospital")
        self.facility = Facility.objects.create(organization=org, name="Demo Main Facility")
        self.enterContext(self.settings(PATIENT_PORTAL_FACILITY_ID=self.facility.pk))
        self.client = APIClient(enforce_csrf_checks=True, HTTP_HOST="localhost")

    def post(self, data, url=None):
        token = self.client.get("/api/v1/auth/session/").json()["csrfToken"]
        return self.client.post(url or self.url, data, format="json", HTTP_X_CSRFTOKEN=token)

    def verify(self, data):
        code = self.post(data).json()["demo_code"]
        return self.post({**data, "code": code})

    def test_registration_login_with_phone_and_optional_email(self):
        self.assertEqual(self.verify({**self.registration, "email": "Example@example.test"}).status_code, 201)
        for identifier in ("+91 9000000002", "example@EXAMPLE.test"):
            self.client.logout()
            self.assertEqual(self.verify({"mode": "login", "identifier": identifier}).status_code, 200)
            self.assertEqual(self.client.get("/api/v1/patient-portal/").json()["patient"], "Synthetic Demo Two")
        self.assertEqual(self.post(self.registration).status_code, 409)
        self.assertEqual(PatientPortalAccount.objects.count(), 1)

    def test_gates_and_csrf(self):
        self.assertEqual(self.client.post(self.url, self.registration).status_code, 403)
        with self.settings(DEMO_OTP=False):
            self.assertEqual(self.post(self.registration).status_code, 404)
        with self.settings(PATIENT_PORTAL_FACILITY_ID=None):
            self.assertEqual(self.post(self.registration).status_code, 404)
        self.assertFalse(self.client.get(self.url, REMOTE_ADDR="192.0.2.10").json()["enabled"])
        self.assertEqual(self.post({**self.registration, "phone": ""}).status_code, 400)
        self.assertEqual(self.post({**self.registration, "email": "invalid"}).status_code, 400)

    def test_bound_code_and_attempt_limit(self):
        code = self.post(self.registration).json()["demo_code"]
        for _ in range(5):
            changed = {**self.registration, "phone": "9000000003", "code": code}
            self.assertEqual(self.post(changed).status_code, 409)
        self.assertEqual(self.post({**self.registration, "code": code}).status_code, 409)
        self.assertFalse(PatientPortalAccount.objects.exists())

    def test_replay_and_non_demo_accounts_denied(self):
        self.assertEqual(self.verify(self.registration).status_code, 201)
        self.client.logout()
        login = {"identifier": self.registration["phone"], "mode": "login"}
        code = self.post(login).json()["demo_code"]
        self.assertEqual(self.post({**login, "code": code}).status_code, 200)
        self.assertEqual(self.post({**login, "code": code}).status_code, 409)
        account = PatientPortalAccount.objects.get()
        account.demo_otp = False
        account.save()
        self.assertEqual(self.post(login).status_code, 409)
        account.demo_otp = True
        account.save()
        grant_role(user=account.user, facility=self.facility, role=RoleAssignment.Role.ADMIN)
        self.assertEqual(self.post(login).status_code, 409)

    def test_no_email_booking_visible_in_reception_crm(self):
        self.assertEqual(self.verify(self.registration).status_code, 201)
        doctor = get_user_model().objects.create_user(username="synthetic-clinician")
        reception = get_user_model().objects.create_user(username="synthetic-reception")
        grant_role(user=doctor, facility=self.facility, role=RoleAssignment.Role.DOCTOR)
        grant_role(user=reception, facility=self.facility, role=RoleAssignment.Role.RECEPTION)
        department = Department.objects.create(facility=self.facility, name="General")
        visit = self.post({"doctor": doctor.pk, "department": department.pk,
                           "scheduled_at": (timezone.now() + timedelta(days=1)).isoformat()}, "/api/v1/patient-portal/")
        self.assertEqual(visit.status_code, 201)
        url = f"/api/v1/organizations/{self.facility.organization_id}/facilities/{self.facility.pk}/appointments/"
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(reception)
        item = self.client.get(url).json()[0]
        self.assertEqual(item["id"], visit.json()["id"])
        self.assertEqual(item["patient"], self.registration["name"])

    def test_session_binding_expiry_and_resend(self):
        from unittest.mock import patch

        with patch("clinic.demo_otp.secrets.randbelow", side_effect=[123456, 654321]):
            first = self.post(self.registration).json()["demo_code"]
            second = self.post(self.registration).json()["demo_code"]
        self.assertEqual(self.post({**self.registration, "code": first}).status_code, 409)
        other = APIClient(HTTP_HOST="localhost")
        self.assertEqual(other.post(self.url, {**self.registration, "code": second}, format="json").status_code, 409)
        cache.delete(self.client.session["demo_handle"])
        self.assertEqual(self.post({**self.registration, "code": second}).status_code, 409)
        self.assertFalse(PatientPortalAccount.objects.exists())
