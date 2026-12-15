from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .access import grant_role
from .models import AmbulanceRequest, Facility, Organization, RoleAssignment


class AmbulanceWorkflowTests(TestCase):
    def setUp(self):
        org = Organization.objects.create(name="Synthetic ambulance organization")
        self.facility = Facility.objects.create(organization=org, name="Synthetic Dispatch")
        self.other = Facility.objects.create(organization=org, name="Other Dispatch")
        self.scope = f"/api/v1/organizations/{org.pk}/facilities/{self.facility.pk}/ambulance/"
        self.intake = "/api/v1/hospital/ambulance/"
        self.public = APIClient(enforce_csrf_checks=True)
        csrf = self.public.get("/api/v1/auth/session/").json()["csrfToken"]
        self.public.credentials(HTTP_X_CSRFTOKEN=csrf)
        self.staff = APIClient()
        user = get_user_model().objects.create_user(username="synthetic-dispatcher")
        grant_role(user=user, facility=self.facility, role=RoleAssignment.Role.RECEPTION)
        self.staff.force_login(user)
        self.payload = {"token": str(uuid4()), "name": "Test Patient", "phone": "2025550110",
                        "address": "Sample pickup", "locality": "Sample city", "latitude": "28.610000",
                        "longitude": "77.210000", "emergency_type": "Accident / Trauma"}

    def test_intake_tracking_and_dispatch(self):
        with override_settings(AMBULANCE_FACILITY_ID=self.facility.pk):
            self.assertEqual(self.public.post(self.intake, {**self.payload, "latitude": 100}, format="json").status_code, 400)
            self.assertEqual(APIClient(enforce_csrf_checks=True).post(self.intake, self.payload, format="json").status_code, 403)
            created = self.public.post(self.intake, self.payload, format="json")
            self.assertEqual(created.status_code, 201, created.content)
            reference = created.json()["reference"]
            retry = self.public.post(self.intake, self.payload, format="json")
            self.assertEqual(retry.json()["reference"], reference)
            self.assertEqual(AmbulanceRequest.objects.count(), 1)
            address_only = {key: value for key, value in self.payload.items() if key not in ("latitude", "longitude")}
            address_only["token"] = str(uuid4())
            self.assertEqual(self.public.post(self.intake, {**address_only, "latitude": "20"}, format="json").status_code, 400)
            second = self.public.post(self.intake, address_only, format="json")
            self.assertEqual(second.status_code, 201, second.content)
            other_request = second.json()
        track = self.intake + "status/"
        self.assertEqual(self.public.post(track, {"token": str(uuid4())}, format="json").status_code, 404)
        self.assertEqual(self.public.get(self.scope).status_code, 403)
        other_scope = self.scope.replace(f"/facilities/{self.facility.pk}/", f"/facilities/{self.other.pk}/")
        self.assertEqual(self.staff.get(other_scope).status_code, 403)
        self.assertEqual(self.staff.get(self.scope + "?summary=1").json(), {"outstanding": 2})
        self.assertEqual(self.staff.get(self.scope).json()["requests"][0]["phone"], self.payload["phone"])
        address_row = next(row for row in self.staff.get(self.scope).json()["requests"]
                           if row["reference"] == other_request["reference"])
        self.assertIsNone(address_row["latitude"])
        self.assertIsNone(address_row["longitude"])
        route = self.scope + reference + "/"
        self.assertEqual(self.staff.post(route, {"expected": "received", "status": "dispatched"}, format="json").status_code, 409)
        assignment = {"vehicle": "DEMO-12", "driver": "Demo Driver", "driver_phone": "2025550111"}
        previous = "received"
        for status in ("pending", "assigned", "dispatched", "arrived", "picked_up"):
            data = {"expected": previous, "status": status}
            reply = self.staff.post(route, {**data, **(assignment if status == "assigned" else {})}, format="json")
            self.assertEqual(reply.status_code, 200, reply.content)
            public = self.public.post(track, {"token": self.payload["token"]}, format="json").json()
            self.assertEqual(public["status"], status)
            self.assertNotIn("address", public)
            if status == "assigned":
                self.assertEqual(public["assignment"]["driver_phone"], assignment["driver_phone"])
                other_route = self.scope + other_request["reference"] + "/"
                self.assertEqual(self.staff.post(other_route, {"expected": "received", "status": "assigned", **assignment}, format="json").status_code, 409)
                self.assertEqual(self.staff.post(other_route, {"expected": "received", "status": "unavailable"}, format="json").status_code, 200)
            previous = status
        self.assertEqual(len(public["history"]), 6)

    @override_settings(AMBULANCE_FACILITY_ID=None)
    def test_disabled_intake(self):
        self.assertFalse(self.public.get(self.intake).json()["enabled"])
        self.assertEqual(self.public.post(self.intake, self.payload, format="json").status_code, 503)
