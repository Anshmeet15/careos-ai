import io
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image

from .access import grant_role
from .models import Attachment, Facility, Organization, Patient, RoleAssignment
from .tasks import extract_document

R = RoleAssignment.Role


class DocumentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        organization = Organization.objects.create(name="Synthetic OCR")
        cls.facility = Facility.objects.create(organization=organization, name="Main")
        other = Facility.objects.create(organization=organization, name="Other")
        cls.patient = Patient.objects.create(facility=cls.facility, name="Synthetic patient", birth_date="1990-01-01")
        cls.foreign_patient = Patient.objects.create(facility=other, name="Synthetic other", birth_date="1990-01-01")
        cls.users = {}
        for role in (R.RECEPTION, R.DOCTOR, R.REVIEWER, R.BILLING):
            user = get_user_model().objects.create_user(username=f"synthetic-document-{role}")
            cls.users[role] = user
            grant_role(user=user, facility=cls.facility, role=role)

    def setUp(self):
        storage = self.enterContext(TemporaryDirectory())
        self.enterContext(self.settings(MEDIA_ROOT=storage))
        self.enqueue = self.enterContext(patch("clinic.documents.enqueue"))
        self.path = f"/api/v1/organizations/{self.facility.organization_id}/facilities/{self.facility.pk}/documents/patients/"
        self.collection = f"{self.path}{self.patient.pk}/"
        buffer = io.BytesIO()
        Image.new("L", (120, 90), 255).save(buffer, "PNG")
        self.image = buffer.getvalue()

    def upload(self, value):
        return self.client.post(self.collection, {"title": "Synthetic source",
            "image": SimpleUploadedFile("scan.png", value, content_type="image/png")})

    def test_validation_and_access(self):
        self.client.force_login(self.users[R.RECEPTION])
        invalid = self.upload(b"not a PNG")
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("valid PNG or JPEG", invalid.json()["image"])
        self.assertFalse(Attachment.objects.exists())
        self.assertEqual(self.client.get(f"{self.path}{self.foreign_patient.pk}/").status_code, 404)
        self.client.force_login(self.users[R.REVIEWER])
        self.assertEqual(self.upload(self.image).status_code, 403)
        self.client.force_login(self.users[R.BILLING])
        self.assertEqual(self.client.get(self.collection).status_code, 403)

    def test_draft_and_retry_keep_original(self):
        self.client.force_login(self.users[R.DOCTOR])
        upload = self.upload(self.image)
        self.assertEqual(upload.status_code, 202, upload.content)
        data = upload.json()
        self.assertEqual(data["status"], "queued")
        first_job = data["job"]
        detail = f"{self.collection}{data['id']}/"
        with patch("clinic.tasks.subprocess.run", side_effect=OSError):
            extract_document(first_job)
        self.assertEqual(self.client.get(detail).json()["status"], "failed")
        retry = self.client.post(detail + "retry/", {}, content_type="application/json").json()
        self.assertNotEqual(retry["job"], first_job)
        with patch("clinic.tasks.subprocess.run") as run:
            run.return_value.stdout = b"SYNTHETIC OCR"
            extract_document(retry["job"])
        record = self.client.get(detail).json()
        self.assertEqual(record["text"], "SYNTHETIC OCR")
        self.client.force_login(self.users[R.RECEPTION])
        self.assertNotIn("text", self.client.get(detail).json())
        self.assertEqual(self.client.post(detail, {"text": "Denied", "version": 1},
                                          content_type="application/json").status_code, 403)
        self.client.force_login(self.users[R.REVIEWER])
        self.assertEqual(self.client.post(detail, {"text": "Corrected", "version": 1},
                                          content_type="application/json").json()["version"], 2)
        self.assertEqual(self.client.post(detail, {"text": "Stale", "version": 1},
                                          content_type="application/json").status_code, 409)
        original = self.client.get(detail + "original/")
        self.assertEqual(b"".join(original.streaming_content), self.image)
        self.assertIn("no-store", original.headers["Cache-Control"])
        self.assertEqual(Attachment.objects.count(), 1)
