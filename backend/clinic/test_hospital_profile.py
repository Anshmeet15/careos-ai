from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image
from rest_framework.test import APIClient

from .access import grant_role
from .models import AuditEvent, Facility, Organization, RoleAssignment

Role = RoleAssignment.Role


class HospitalProfileTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        org = Organization.objects.create(name="Synthetic health system")
        cls.main = Facility.objects.create(organization=org, name="Main")
        cls.other = Facility.objects.create(organization=org, name="Satellite")
        cls.admin = get_user_model().objects.create_user(username="synthetic-admin")
        cls.staff = get_user_model().objects.create_user(username="synthetic-staff")
        for facility in (cls.main, cls.other):
            grant_role(user=cls.admin, facility=facility, role=Role.ADMIN)
        grant_role(user=cls.staff, facility=cls.main, role=Role.RECEPTION)

    def setUp(self):
        storage = self.enterContext(TemporaryDirectory())
        self.enterContext(self.settings(MEDIA_ROOT=storage))
        self.admin_client = APIClient()
        self.admin_client.force_login(self.admin)
        self.staff_client = APIClient()
        self.staff_client.force_login(self.staff)

    @staticmethod
    def url(facility, tail=""):
        return f"/api/v1/organizations/{facility.organization_id}/facilities/{facility.pk}/{tail}"

    @staticmethod
    def image():
        data = BytesIO()
        Image.new("RGB", (24, 16), "indigo").save(data, "PNG")
        return SimpleUploadedFile("synthetic.png", data.getvalue(), content_type="image/png")

    def test_profile_persistence_and_scope(self):
        path = self.url(self.main, "hospital-profile/")
        blank = self.staff_client.get(path).json()
        self.assertEqual(blank["emergency_phone"], "")
        self.assertIsNone(blank["logo"])
        denied = self.staff_client.post(path, {"name": "Denied"}, format="json")
        self.assertEqual(denied.status_code, 403)
        values = {"name": "Synthetic Main Hospital", "tagline": "Synthetic care", "opd_hours": "09:00–15:00"}
        saved = self.admin_client.post(path, {**values, "logo": self.image(), "cover_photo": self.image()},
                                       format="multipart")
        self.assertEqual(saved.status_code, 200, saved.content)
        self.assertEqual(self.staff_client.get(path).json(), saved.json())
        self.assertEqual(self.admin_client.get(self.url(self.other, "hospital-profile/")).json()["name"], "")
        self.assertEqual(self.staff_client.get(self.url(self.other, "hospital-profile/")).status_code, 403)
        logo = saved.json()["logo"]
        image = self.staff_client.get(self.url(self.main, logo))
        self.assertEqual(image.status_code, 200)
        self.assertEqual(image.headers["Content-Type"], "image/png")
        self.assertIn("no-store", image.headers["Cache-Control"])
        self.assertEqual(self.staff_client.get(self.url(self.other, logo)).status_code, 403)
        self.assertEqual(self.admin_client.get(self.url(self.other, logo)).status_code, 404)
        self.assertTrue(AuditEvent.objects.filter(facility=self.main, actor=self.admin,
                                                 action="hospital_profile.updated").exists())

        invalid = SimpleUploadedFile("synthetic.png", b"not an image", content_type="image/png")
        response = self.admin_client.post(path, {"name": "Uncommitted", "logo": invalid}, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.staff_client.get(path).json(), saved.json())
        self.assertEqual(self.admin_client.post(path, {"remove_logo": True}, format="json").status_code, 200)
        self.assertEqual(self.staff_client.get(self.url(self.main, logo)).status_code, 404)
        self.assertEqual(self.staff_client.get(path).json()["name"], values["name"])
        self.assertTrue(b"".join(image.streaming_content).startswith(b"\x89PNG"))
