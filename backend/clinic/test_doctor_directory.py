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


class DoctorDirectoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        org = Organization.objects.create(name="Synthetic medical center")
        cls.facility = Facility.objects.create(organization=org, name="Main")
        other = Facility.objects.create(organization=org, name="Other")
        for name, role in (("admin", Role.ADMIN), ("doctor", Role.DOCTOR), ("assistant", Role.RECEPTION),
                           ("requester", Role.RECEPTION), ("unrelated", Role.RECEPTION), ("other", Role.RECEPTION)):
            user = get_user_model().objects.create_user(username=f"synthetic-{name}")
            setattr(cls, name, user)
            grant_role(user=user, facility=other if name == "other" else cls.facility, role=role)

    def call(self, user, path, data=None, status=200):
        client = APIClient()
        client.force_login(user)
        url = f"/api/v1/organizations/{self.facility.organization_id}/facilities/{self.facility.pk}/{path}"
        response = client.get(url) if data is None else client.post(url, data, format="json")
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def test_directory_and_private_assistant_conversation(self):
        path = f"doctor-directory/{self.doctor.pk}/"
        values = {"display_name": "Dr. Synthetic", "specialty": "Internal Medicine", "assistant_id": self.assistant.pk}
        initial = self.call(self.requester, "doctor-directory/")["doctors"][0]
        self.assertFalse(initial["has_assistant"])
        self.call(self.requester, path + "profile/", values, status=403)
        self.call(self.admin, path + "profile/", {**values, "assistant_id": self.other.pk}, status=404)
        self.call(self.admin, path + "profile/", values)
        listed = self.call(self.requester, "doctor-directory/")["doctors"][0]
        self.assertEqual(listed["name"], "Dr. Synthetic")
        self.assertTrue(listed["has_assistant"])
        self.assertNotIn("assistant_id", listed)
        chat = self.call(self.requester, path + "chat/", {})
        self.assertEqual(self.call(self.requester, path + "chat/", {}), chat)
        messages = f"consultation-chats/{chat['id']}/messages/"
        self.call(self.requester, messages, {"text": "Synthetic consultation availability?"}, status=201)
        self.call(self.unrelated, messages, status=404)
        self.call(self.other, messages, status=403)
        self.assertEqual(self.call(self.assistant, "consultation-chats/")[0]["id"], chat["id"])
        self.call(self.assistant, messages, {"text": "Synthetic reply"}, status=201)
        self.assertEqual([row["mine"] for row in self.call(self.requester, messages)], [True, False])
        self.assertEqual(AuditEvent.objects.filter(action="consultation_message.sent", details={}).count(), 2)

    def test_profile_photo_and_experience_are_facility_scoped(self):
        storage = self.enterContext(TemporaryDirectory())
        self.enterContext(self.settings(MEDIA_ROOT=storage))
        prefix = f"/api/v1/organizations/{self.facility.organization_id}/facilities/{self.facility.pk}/"
        path = f"doctor-directory/{self.doctor.pk}/profile/"
        payload = BytesIO()
        Image.new("RGB", (32, 32), "navy").save(payload, "PNG")
        client = APIClient()
        client.force_login(self.admin)
        response = client.post(prefix + path, {
            "experience_years": "12", "subspecialty": "Synthetic focus", "assistant_id": "",
            "photo": SimpleUploadedFile("synthetic.png", payload.getvalue(), content_type="image/png"),
        }, format="multipart")
        self.assertEqual(response.status_code, 200, response.content)
        doctor = self.call(self.requester, "doctor-directory/")["doctors"][0]
        self.assertEqual(doctor["experience_years"], 12)
        self.assertEqual(doctor["subspecialty"], "Synthetic focus")
        client.force_login(self.other)
        self.assertEqual(client.get(prefix + doctor["photo"]).status_code, 403)
        client.force_login(self.requester)
        image = client.get(prefix + doctor["photo"])
        self.assertEqual(image.status_code, 200)
        self.assertIn("no-store", image.headers["Cache-Control"])
        self.assertEqual(b"".join(image.streaming_content), payload.getvalue())
