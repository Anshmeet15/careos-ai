from datetime import timedelta
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from .access import grant_role
from .models import AuditEvent, Facility, LabRequest, Organization, Patient, PatientPortalAccount, RoleAssignment


@override_settings(DEMO_OTP=True)
class LabRequestTests(TestCase):
    url = "/api/v1/patient-portal/lab-requests/"

    def setUp(self):
        org = Organization.objects.create(name="Synthetic Demo Hospital")
        self.facility = Facility.objects.create(organization=org, name="Demo Main Facility")
        self.enterContext(self.settings(PATIENT_PORTAL_FACILITY_ID=self.facility.pk))
        self.desk = f"/api/v1/organizations/{org.pk}/facilities/{self.facility.pk}/lab-requests/"
        self.client = APIClient()
        self.user = self.patient("synthetic-one")
        self.client.force_login(self.user)
        self.staff = get_user_model().objects.create_user(username="reception-demo")
        grant_role(user=self.staff, facility=self.facility, role=RoleAssignment.Role.RECEPTION)
        self.data = dict(mode="home", codes=["cbc", "basic"], address="Synthetic address",
                         phone="9000000001", preferred=(timezone.now() + timedelta(days=2)).isoformat())

    def patient(self, name):
        user = get_user_model().objects.create_user(username=name)
        patient = Patient.objects.create(facility=self.facility, name=name, birth_date="1990-01-01")
        PatientPortalAccount.objects.create(user=user, patient=patient)
        return user

    def test_public_catalogue_contains_no_patient_data(self):
        self.assertEqual(self.client.post(self.url, self.data).status_code, 201)
        url = "/api/v1/hospital/lab-catalogue/"
        guest = APIClient()
        data = guest.get(url).json()
        self.assertEqual(set(data), {"catalogue"})
        self.assertTrue(data["catalogue"])
        self.assertEqual(data, self.client.get(url).json())
        self.assertEqual(guest.post(url, self.data).status_code, 405)
        self.assertIn(guest.get(self.url).status_code, [401, 403])
        with self.settings(DEMO_OTP=False):
            self.assertEqual(guest.get(url).json(), {"catalogue": []})

    def test_price_and_transition(self):
        result = self.client.post(self.url, {**self.data, "price": 1})
        self.assertEqual(result.status_code, 201, result.content)
        self.assertEqual(result.json()["items"][0]["price"], 350)
        pk = result.json()["id"]
        self.assertEqual(self.client.post(self.url, self.data).status_code, 409)
        self.assertEqual(self.client.get(self.desk).status_code, 403)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.get(self.desk).json()[0]["id"], pk)
        self.assertEqual(self.client.post(self.desk, {"id": pk, "status": "completed"}).status_code, 409)
        self.assertEqual(self.client.post(self.desk, {"id": pk, "status": "confirmed"}).status_code, 200)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(f"{self.url}{pk}/cancel/").status_code, 409)
        self.assertEqual(self.client.get(self.url).json()["requests"][0]["status"], "confirmed")
        self.assertTrue(AuditEvent.objects.filter(action="lab_request.confirmed").exists())

    def test_private_callback(self):
        image = BytesIO()
        Image.new("RGB", (2, 2)).save(image, "PNG")
        result = self.client.post(self.url, dict(mode="callback", phone="9000000001",
                                  prescription=SimpleUploadedFile("sample.png", image.getvalue())))
        self.assertEqual(result.status_code, 201, result.content)
        pk = result.json()["id"]
        download = f"{self.desk}{pk}/prescription/"
        self.client.force_login(self.patient("synthetic-two"))
        self.assertEqual(self.client.get(self.url).json()["requests"], [])
        self.assertEqual(self.client.post(f"{self.url}{pk}/cancel/").status_code, 404)
        self.assertEqual(self.client.get(download).status_code, 403)
        other = Facility.objects.create(organization=self.facility.organization, name="Other")
        wrong = f"/api/v1/organizations/{other.organization_id}/facilities/{other.pk}/lab-requests/"
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(wrong).status_code, 403)
        grant_role(user=self.staff, facility=other, role=RoleAssignment.Role.RECEPTION)
        self.assertEqual(self.client.get(wrong).json(), [])
        self.assertEqual(self.client.get(f"{wrong}{pk}/prescription/").status_code, 404)
        response = self.client.get(download)
        self.assertEqual(response.content, image.getvalue())
        self.assertIn("no-store", response["Cache-Control"])
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(f"{self.url}{pk}/cancel/").status_code, 200)

    def test_validation(self):
        for change in ({"codes": ["ct"]}, {"codes": ["invalid"]}, {"address": ""},
                       {"preferred": "2020-01-01T10:00:00Z"}, {"prescription": SimpleUploadedFile("bad.jpg", b"bad")}):
            self.assertEqual(self.client.post(self.url, {**self.data, **change}).status_code, 400)
        with self.settings(DEMO_OTP=False):
            self.assertFalse(self.client.get(self.url).json()["catalogue"])
            self.assertEqual(self.client.post(self.url, self.data).status_code, 400)
        self.assertFalse(LabRequest.objects.exists())
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(self.url, self.data).status_code, 403)

    def test_guest_session_isolation(self):
        url = "/api/v1/hospital/lab-requests/"
        guest = APIClient(enforce_csrf_checks=True)
        data = {**self.data, "name": "Synthetic Guest"}
        self.assertEqual(guest.post(url, data).status_code, 403)
        token = guest.get("/api/v1/auth/session/").json()["csrfToken"]
        response = guest.post(url, data, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 201, response.content)
        pk = response.json()["id"]
        self.assertIsNone(LabRequest.objects.get(pk=pk).patient_id)
        self.assertEqual(guest.get(url).json()["requests"][0]["id"], pk)
        other = APIClient()
        self.assertEqual(other.get(url).json()["requests"], [])
        self.assertEqual(other.post(f"{url}{pk}/cancel/").status_code, 404)
        self.assertEqual(guest.post(f"{url}{pk}/cancel/", HTTP_X_CSRFTOKEN=token).status_code, 200)

    def test_guest_visit(self):
        url = "/api/v1/hospital/appointments/"
        data = dict(name="Synthetic Guest", phone="9000000001", preferred=self.data["preferred"])
        guest = APIClient()
        self.assertEqual(guest.post(url, {**data, "doctor": 999}).status_code, 404)
        self.assertEqual(guest.post(url, data).status_code, 201)
        self.assertIsNone(guest.get("/api/v1/auth/session/").json()["username"])

    def test_guest_doctors_only_include_active_local_demo_profiles(self):
        from .models import DoctorProfile
        url = "/api/v1/hospital/appointments/"
        guest = APIClient()
        doctor = get_user_model().objects.create_user(username="demo-clinician")
        assignment = RoleAssignment.objects.create(user=doctor, role=RoleAssignment.Role.DOCTOR,
                                                   facility=self.facility)
        profile = DoctorProfile.objects.create(assignment=assignment, display_name="Synthetic clinician",
                                               experience_years=12, specialty="General")
        photo = f"/api/v1/hospital/doctors/{profile.pk}/photo/"
        self.assertEqual(guest.get(url).json(), [])
        self.assertEqual(guest.get(photo).status_code, 404)
        profile.demo = True
        profile.save()
        self.assertEqual(guest.get(url).json()[0]["experience_years"], 12)
        from .models import ClinicHours, Department
        unit = Department.objects.create(facility=self.facility, name="Synthetic outpatient")
        rule = ClinicHours.objects.create(assignment=assignment, department=unit, location="Private location",
                                          minutes=30, weekly=["09:00-12:00"] * 7, staff_only=True)
        with self.settings(PUBLIC_DEPARTMENTS=[]):
            self.assertNotIn("department", guest.get(url).json()[0])
        with self.settings(PUBLIC_DEPARTMENTS=[unit.name]):
            self.assertNotIn("next_opening", guest.get(url).json()[0])
            rule.staff_only = False
            rule.save()
            listing = guest.get(url).json()[0]
            self.assertEqual(listing["department"], unit.pk)
            self.assertTrue(listing["next_opening"])
            self.assertNotIn("Private location", str(listing))
        with self.settings(DEMO_OTP=False):
            self.assertEqual(guest.get(url).json(), [])
        with self.settings(PATIENT_PORTAL_FACILITY_ID=Facility.objects.create(
                organization=self.facility.organization, name="Other").pk):
            self.assertEqual(guest.get(url).json(), [])
        doctor.is_active = False
        doctor.save()
        self.assertEqual(guest.get(url).json(), [])

    def test_video_request(self):
        from .models import Department, Enquiry
        url = "/api/v1/hospital/appointments/"
        data = dict(mode="video", name="Synthetic caller", phone="9000000001", specialty="General Medicine")
        guest = APIClient(enforce_csrf_checks=True)
        self.assertEqual(guest.post(url, data).status_code, 403)
        token = guest.get("/api/v1/auth/session/").json()["csrfToken"]
        Department.objects.create(facility=self.facility, name=data["specialty"])
        self.assertEqual(guest.post(url, data, HTTP_X_CSRFTOKEN=token).status_code, 409)
        with self.settings(PUBLIC_DEPARTMENTS=[data["specialty"]]):
            for changes, status in [({"preferred": "2021-01-01T12:00:00Z"}, 409), ({"doctor": 999}, 404),
                                    ({"mode": "clinic"}, 400), ({}, 201), ({"preferred": self.data["preferred"]}, 201)]:
                response = guest.post(url, {**data, **changes}, HTTP_X_CSRFTOKEN=token)
                self.assertEqual(response.status_code, status, response.content)
        rows = Enquiry.objects.filter(facility=self.facility, assignee=self.staff).order_by("pk")
        self.assertEqual(rows.count(), 2)
        self.assertIn("Video consultation request · First available", rows[0].notes)
        self.assertIn("IST", rows[1].notes)
        self.assertEqual(AuditEvent.objects.filter(action="video_consult.requested").count(), 2)
        self.assertIsNone(guest.get("/api/v1/auth/session/").json()["username"])
