import json
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import OperationalError
from django.test import Client, TestCase

from .access import grant_role
from .models import AuditEvent, Department, Facility, Organization, Patient, PatientPortalAccount, RoleAssignment


class FoundationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model()
        cls.admin = users.objects.create_user(username="synthetic-admin", password="Synthetic-test-password-41")
        cls.reception = users.objects.create_user(username="synthetic-reception")
        cls.org = Organization.objects.create(name="Synthetic hospital")
        cls.other_org = Organization.objects.create(name="Synthetic external")
        cls.main = Facility.objects.create(organization=cls.org, name="Main")
        cls.other = Facility.objects.create(organization=cls.org, name="Satellite")
        cls.external = Facility.objects.create(organization=cls.other_org, name="External")
        Department.objects.create(facility=cls.main, name="Synthetic outpatient")
        Department.objects.create(facility=cls.other, name="Other department")
        grant_role(user=cls.admin, facility=cls.main, role=RoleAssignment.Role.ADMIN)
        grant_role(user=cls.reception, facility=cls.main, role=RoleAssignment.Role.RECEPTION)
        grant_role(user=cls.reception, facility=cls.external, role=RoleAssignment.Role.RECEPTION)

    def scope(self, facility, suffix, organization=None):
        org = organization or facility.organization
        return f"/api/v1/organizations/{org.pk}/facilities/{facility.pk}/{suffix}/"

    def test_session_requires_csrf_and_rotates_token(self):
        client = Client(enforce_csrf_checks=True)
        base = "/api/v1/auth/"
        initial = client.get(base + "session/")
        token = initial.json()["csrfToken"]
        credentials = {"username": "synthetic-admin", "password": "Synthetic-test-password-41"}
        self.assertIsNone(initial.json()["username"])
        self.assertIn("no-store", initial.headers["Cache-Control"])
        self.assertEqual(client.post(base + "login/", credentials, content_type="application/json").status_code, 403)
        headers = {"HTTP_X_CSRFTOKEN": token}
        self.assertEqual(client.post(base + "login/", {**credentials, "password": "wrong"},
                                     content_type="application/json", **headers).status_code, 401)
        result = client.post(base + "login/", json.dumps(credentials), content_type="application/json", **headers)
        self.assertEqual(result.json()["username"], "synthetic-admin")
        self.assertNotEqual(result.json()["csrfToken"], token)
        self.assertEqual(client.post(base + "logout/", **headers).status_code, 403)
        self.assertEqual(client.post(base + "logout/", HTTP_X_CSRFTOKEN=result.json()["csrfToken"]).status_code, 200)
        self.assertIsNone(client.get(base + "session/").json()["username"])

    def test_sign_in_keeps_patient_accounts_out_of_staff_workspace(self):
        patient = Patient.objects.create(facility=self.main, name="Synthetic patient", birth_date="1990-06-12")
        password = "Synthetic-test-password-41"
        user = get_user_model().objects.create_user(username="synthetic-patient", password=password)
        PatientPortalAccount.objects.create(user=user, patient=patient)
        url = "/api/v1/auth/login/"

        def sign_in(username, workspace):
            return self.client.post(url, {"username": username, "password": password, "workspace": workspace},
                                    content_type="application/json")

        self.assertEqual(sign_in(user.username, "staff").status_code, 403)
        self.assertTrue(sign_in(user.username, "patient").json()["patientPortal"])
        self.assertEqual(sign_in(self.admin.username, "patient").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/auth/session/").json()["username"], user.username)
        self.assertFalse(sign_in(self.admin.username, "staff").json()["patientPortal"])
        self.assertEqual(self.client.get("/api/v1/facilities/").json()[0]["id"], self.main.pk)

    def test_facilities_and_departments_are_scoped(self):
        self.assertEqual(self.client.get("/api/v1/facilities/").status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual([row["id"] for row in self.client.get("/api/v1/facilities/").json()], [self.main.pk])
        workspace = self.client.get(self.scope(self.main, "workspace"))
        self.assertEqual(workspace.json()["roles"], ["admin"])
        self.assertEqual([row["name"] for row in workspace.json()["departments"]], ["Synthetic outpatient"])
        self.assertIn("no-store", workspace.headers["Cache-Control"])
        self.assertEqual(self.client.get(self.scope(self.other, "workspace")).status_code, 403)
        self.assertEqual(self.client.get(self.scope(self.external, "workspace")).status_code, 403)

    def test_organization_must_match_even_with_roles_in_both(self):
        self.client.force_login(self.reception)
        self.assertEqual(self.client.get(self.scope(self.external, "workspace")).status_code, 200)
        self.assertEqual(self.client.get(self.scope(self.external, "workspace", organization=self.org)).status_code, 404)

    def test_audit_requires_facility_admin_and_roles_are_idempotent(self):
        grant_role(user=self.admin, facility=self.main, role=RoleAssignment.Role.ADMIN)
        self.assertEqual(AuditEvent.objects.filter(facility=self.main).count(), 2)
        self.client.force_login(self.reception)
        self.assertEqual(self.client.get(self.scope(self.main, "audit")).status_code, 403)
        self.client.force_login(self.admin)
        result = self.client.get(self.scope(self.main, "audit"))
        self.assertEqual(result.status_code, 200)
        self.assertEqual([row["action"] for row in result.json()], ["role.granted", "role.granted"])
        self.assertEqual(self.client.get(self.scope(self.external, "audit")).status_code, 403)

    def test_health_and_database_readiness_are_independent(self):
        self.assertEqual(self.client.get("/api/v1/health/").json(), {"status": "ok"})
        self.assertEqual(self.client.get("/api/v1/ready/").json(), {"database": "ok"})
        with patch("clinic.views.connection.cursor", side_effect=OperationalError):
            self.assertEqual(self.client.get("/api/v1/ready/").status_code, 503)
            self.assertEqual(self.client.get("/api/v1/health/").status_code, 200)
