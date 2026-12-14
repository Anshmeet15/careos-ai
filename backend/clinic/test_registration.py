from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from .access import grant_role
from .models import AuditEvent, DoctorProfile, Facility, Organization, Patient, PatientPortalAccount, RoleAssignment


class RegistrationTests(TestCase):
    url = "/api/v1/patient-portal/registration/"
    data = dict(name="Synthetic New", birth_date="2001-01-01", username="new-patient", password="River-Leaf-2794!")

    def setUp(self):
        org = Organization.objects.create(name="Synthetic")
        self.site = Facility.objects.create(organization=org, name="Main")
        self.other = Facility.objects.create(organization=org, name="Other")
        self.enterContext(self.settings(PATIENT_PORTAL_FACILITY_ID=self.site.pk))
        self.client = APIClient(enforce_csrf_checks=True)

    def submit(self, **changes):
        token = self.client.get("/api/v1/auth/session/").json()["csrfToken"]
        return self.client.post(self.url, {**self.data, **changes}, format="json", HTTP_X_CSRFTOKEN=token)

    def test_registration(self):
        self.assertEqual(self.client.post(self.url, self.data, format="json").status_code, 403)
        self.assertEqual(self.submit(facility=self.other.pk).status_code, 201)
        account = PatientPortalAccount.objects.get()
        self.assertEqual(account.patient.facility, self.site)
        self.assertEqual(AuditEvent.objects.filter(actor=account.user, facility=self.site).count(), 2)
        self.assertTrue(self.client.get("/api/v1/auth/session/").json()["patientPortal"])
        self.assertEqual(self.client.get("/api/v1/patient-portal/").json()["patient"], self.data["name"])

    def test_validation_and_existing_record(self):
        self.assertEqual(self.submit(password="123").status_code, 400)
        self.assertEqual(self.submit(birth_date="2999-01-01").status_code, 400)
        Patient.objects.create(facility=self.site, name="SYNTHETIC NEW", birth_date=self.data["birth_date"])
        self.assertEqual(self.submit().status_code, 409)
        self.assertFalse(PatientPortalAccount.objects.exists())
        self.assertFalse(get_user_model().objects.exists())
        with self.settings(PATIENT_PORTAL_FACILITY_ID=None):
            self.assertEqual(self.submit().status_code, 404)

    def test_patient_only_doctors(self):
        for i, facility in enumerate([self.site, self.other, self.site]):
            user = get_user_model().objects.create_user(username=f"private-{i}", is_active=i != 2)
            assignment = grant_role(user=user, facility=facility, role=RoleAssignment.Role.DOCTOR)
            DoctorProfile.objects.create(assignment=assignment, display_name=f"Doctor {i}", specialty="General")
        url = "/api/v1/patient-portal/doctors/"
        self.assertEqual(self.client.get(self.url).json(), {"facility": "Main"})
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.submit().status_code, 201)
        self.client.force_login(get_user_model().objects.get(username="private-0"))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(PatientPortalAccount.objects.get().user)
        with self.settings(PATIENT_PORTAL_FACILITY_ID=self.other.pk):
            doctors = self.client.get(url).json()
        self.assertEqual([d["display_name"] for d in doctors], ["Doctor 0"])
        self.assertEqual(set(doctors[0]), {"display_name", "credentials", "specialty", "experience_years",
                                           "id", "has_photo", "demo", "subspecialty"})

    def test_name_login_requires_password_and_matching_facility(self):
        self.assertEqual(self.submit().status_code, 201)
        self.client.logout()
        url = "/api/v1/patient-portal/name-login/"
        data = {key: self.data[key] for key in ("name", "birth_date", "password")}
        self.assertEqual(self.client.post(url, data, format="json").status_code, 403)
        token = self.client.get("/api/v1/auth/session/").json()["csrfToken"]

        def attempt(**changes):
            return self.client.post(url, {**data, **changes}, format="json", HTTP_X_CSRFTOKEN=token)

        self.assertEqual(attempt(password="incorrect").status_code, 401)
        with self.settings(PATIENT_PORTAL_FACILITY_ID=self.other.pk):
            self.assertEqual(attempt().status_code, 401)
        self.assertEqual(attempt().status_code, 200)
        self.assertTrue(self.client.get("/api/v1/auth/session/").json()["patientPortal"])

    def test_public_directory_and_private_selection(self):
        from .models import Department, HospitalProfile
        main = Department.objects.create(facility=self.site, name="General")
        hidden = Department.objects.create(facility=self.site, name="Internal")
        foreign = Department.objects.create(facility=self.other, name="General")
        HospitalProfile.objects.create(facility=self.site, description="Private draft")
        url = "/api/v1/hospital/"
        self.assertEqual(self.client.get("/api/v1/patient-portal/doctors/1/photo/").status_code, 403)
        with self.settings(PATIENT_PORTAL_FACILITY_ID=None):
            self.assertEqual(self.client.get(url).json(), {"branch": "", "profile": {}, "departments": []})
        with self.settings(PUBLIC_DEPARTMENTS=["General"], PUBLIC_HOSPITAL_PROFILE=False):
            self.assertEqual(self.client.get(url).json(), {"branch": "Main", "profile": {},
                             "departments": [{"id": main.pk, "name": main.name}]})
            self.assertEqual(self.client.post(url, {"department": main.pk}).status_code, 403)
            token = self.client.get("/api/v1/auth/session/").json()["csrfToken"]
            for dept, expected in [(foreign, 404), (hidden, 404), (main, 200)]:
                self.assertEqual(self.client.post(url, {"department": dept.pk}, format="json",
                                                  HTTP_X_CSRFTOKEN=token).status_code, expected)
            self.assertEqual(self.submit().status_code, 201)
            self.assertEqual(self.client.get("/api/v1/patient-portal/").json()["booking_department"], main.pk)

    def test_booking_retry_and_slot_conflict(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import Department, Visit

        department = Department.objects.create(facility=self.site, name="General")
        doctor = get_user_model().objects.create_user(username="synthetic-clinician")
        grant_role(user=doctor, facility=self.site, role=RoleAssignment.Role.DOCTOR)
        self.assertEqual(self.submit().status_code, 201)
        payload = {"doctor": doctor.pk, "department": department.pk,
                   "scheduled_at": (timezone.now() + timedelta(days=1)).isoformat()}

        def book():
            token = self.client.get("/api/v1/auth/session/").json()["csrfToken"]
            return self.client.post("/api/v1/patient-portal/", payload, format="json", HTTP_X_CSRFTOKEN=token)

        first = book()
        self.assertEqual(first.status_code, 201)
        self.assertEqual(book().json(), first.json())
        self.client.logout()
        self.assertEqual(self.submit(name="Synthetic Second", username="second-patient").status_code, 201)
        self.assertEqual(book().status_code, 409)
        self.assertEqual(Visit.objects.count(), 1)
