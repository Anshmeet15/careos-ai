from io import BytesIO
from tempfile import TemporaryDirectory
from uuid import uuid4
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image
from django.utils import timezone
from rest_framework.test import APIClient

from .access import grant_role
from .kiosk import today
from .models import AuditEvent, Bed, BedTurnover, Department, Facility, Organization, Patient, RoleAssignment, Supply, SupplyMovement, Visit

Role = RoleAssignment.Role


class OperationsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        organization = Organization.objects.create(name="Synthetic operations")
        cls.facility = Facility.objects.create(organization=organization, name="Main")
        cls.remote = Facility.objects.create(organization=organization, name="Other")
        cls.department = Department.objects.create(facility=cls.facility, name="Synthetic reception")
        cls.reception = get_user_model().objects.create_user(username="synthetic-operations-reception")
        cls.inpatient = get_user_model().objects.create_user(username="synthetic-operations-inpatient")
        cls.housekeeper = get_user_model().objects.create_user(username="synthetic-operations-cleaning")
        grant_role(user=cls.reception, facility=cls.facility, role=Role.RECEPTION)
        grant_role(user=cls.inpatient, facility=cls.facility, role=Role.INPATIENT)
        grant_role(user=cls.housekeeper, facility=cls.facility, role=Role.HOUSEKEEPING)
        cls.admin = get_user_model().objects.create_user(username="synthetic-operations-admin")
        cls.surgeon = get_user_model().objects.create_user(username="synthetic-operations-surgeon")
        cls.anaesthesia = get_user_model().objects.create_user(username="synthetic-operations-anaesthesia")
        grant_role(user=cls.admin, facility=cls.facility, role=Role.ADMIN)
        grant_role(user=cls.admin, facility=cls.facility, role=Role.CONSENT)
        grant_role(user=cls.surgeon, facility=cls.facility, role=Role.DOCTOR)
        grant_role(user=cls.anaesthesia, facility=cls.facility, role=Role.DOCTOR)
        cls.bed = Bed.objects.create(facility=cls.facility, ward="Synthetic ward", label="A-1")

    def visit(self, status=Visit.Status.BOOKED):
        patient = Patient.objects.create(facility=self.facility, name="Hidden synthetic patient",
                                         birth_date="1995-04-02", phone="0000000845")
        return Visit.objects.create(patient=patient, department=self.department, doctor=self.reception,
                                    scheduled_at=timezone.now(), status=status)

    def call(self, user, path, values=None, status=200, facility=None):
        client = APIClient()
        if user:
            client.force_login(user)
        facility = facility or self.facility
        root = f"/api/v1/organizations/{facility.organization_id}/facilities/{facility.pk}/"
        response = client.get(root + path) if values is None else client.post(root + path, values, format="json")
        self.assertEqual(response.status_code, status, response.content)
        self.assertIn("no-store", response.headers["Cache-Control"])
        return response.json()

    def test_kiosk_retry_and_anonymous_display_expose_only_tokens(self):
        booked = self.visit()
        pass_path = f"appointments/{booked.pk}/check-in-pass/"
        booking = self.call(self.reception, pass_path, {})
        kiosk = self.call(self.reception, "opd/station/", {"mode": "kiosk"})
        display = self.call(self.reception, "opd/station/", {
            "mode": "display", "department": self.department.pk, "room": "Counter 2",
        })
        payload = {**booking, **kiosk, "birth_date": "1995-04-02"}
        self.call(None, "opd/check-in/", payload, status=403, facility=self.remote)
        self.call(None, "opd/check-in/", {**payload, "birth_date": "1995-01-01"}, status=400)
        token = self.call(None, "opd/check-in/", payload)
        self.assertEqual(token, self.call(None, "opd/check-in/", payload))
        self.assertEqual(AuditEvent.objects.filter(action="opd.kiosk_checked_in", subject_id=booked.pk).count(), 1)
        self.call(None, "opd/display/", kiosk, status=403)
        self.assertEqual(self.call(None, "opd/display/", display), {"queue": self.department.name, "tokens": [
            {"token": token["token"], "room": "Counter 2", "status": "Waiting"},
        ]})

    def test_housekeeping_blocks_bed_until_cleared(self):
        visit = self.visit(Visit.Status.WAITING)
        admission = self.call(self.inpatient, "inpatient/admissions/", {"visit": visit.pk, "bed": self.bed.pk}, 201)
        change = f"inpatient/admissions/{admission['id']}/change/"
        self.call(self.inpatient, change, {"action": "discharge", "version": admission["version"]})
        self.call(self.inpatient, change, {"action": "discharge", "version": admission["version"]}, 409)
        self.assertEqual(BedTurnover.objects.count(), 1)
        self.assertTrue(self.call(self.inpatient, "inpatient/beds/")[0]["needs_cleaning"])
        next_visit = self.visit(Visit.Status.WAITING)
        next_admit = {"visit": next_visit.pk, "bed": self.bed.pk}
        self.call(self.inpatient, "inpatient/admissions/", next_admit, 409)
        task = self.call(self.housekeeper, "operations/housekeeping/")["tasks"][0]
        path = f"operations/housekeeping/{task['id']}/"
        self.call(self.inpatient, path, {"action": "assign", "assignee": self.housekeeper.pk})
        self.call(self.housekeeper, path, {"action": "ready"}, 409)
        self.call(self.housekeeper, path, {"action": "start"})
        self.call(self.housekeeper, path, {"action": "ready"})
        self.call(self.inpatient, "inpatient/admissions/", next_admit, 201)

    def test_handover_carries_forward_and_requires_incoming_acknowledgment(self):
        row = self.call(self.reception, "operations/handover/", {
            "department": self.department.pk, "ward": self.bed.ward, "shift": "night",
            "shift_date": (today() - timedelta(days=1)).isoformat(), "owner": self.inpatient.pk,
            "title": "Synthetic task", "notes": "Synthetic non-clinical note",
            "due_at": (timezone.now() - timedelta(hours=1)).isoformat(),
        }, 201)
        path = f"operations/handover/{row['id']}/"
        self.assertTrue(self.call(self.inpatient, "operations/handover/?shift=day")["tasks"][0]["overdue"])
        self.call(self.reception, path, {"action": "acknowledge"}, 403)
        self.call(self.inpatient, path, {"action": "complete"}, 409)
        self.call(self.inpatient, path, {"action": "acknowledge"})
        self.call(self.inpatient, path, {"action": "complete"})
        self.assertEqual(self.call(self.inpatient, "operations/handover/?shift=day")["tasks"], [])
        self.assertEqual(AuditEvent.objects.filter(action="handover.completed").count(), 1)

    def test_theatre_overlap_signed_consent_and_reschedule(self):
        media = self.enterContext(TemporaryDirectory())
        self.enterContext(self.settings(MEDIA_ROOT=media))
        room = self.call(self.admin, "operations/theatre/rooms/", {"name": "Synthetic room"}, 201)
        visit = self.visit()
        now = timezone.now()
        slot = {"theatre": room["id"], "visit": visit.pk, "surgeon": self.surgeon.pk,
                "anaesthetist": self.anaesthesia.pk, "starts_at": (now + timedelta(hours=1)).isoformat(),
                "ends_at": (now + timedelta(hours=2)).isoformat(), "procedure": "Synthetic procedure"}
        booking = self.call(self.admin, "operations/theatre/", slot, 201)
        self.call(self.admin, "operations/theatre/", {**slot, "visit": self.visit().pk}, 409)
        self.call(self.reception, "operations/theatre/", status=403)
        template = self.call(self.admin, "operations/consent/templates/", {
            "title": "Synthetic template", "language": "English", "body": "Synthetic consent content",
        }, 201)
        self.call(self.admin, f"operations/consent/templates/{template['id']}/approve/", {})
        image = BytesIO()
        Image.new("RGB", (32, 32), "white").save(image, "PNG")
        client = APIClient()
        client.force_login(self.admin)
        root = f"/api/v1/organizations/{self.facility.organization_id}/facilities/{self.facility.pk}/operations/consent/"
        response = client.post(root, {"visit": visit.pk, "procedure": booking["id"], "template": template["id"],
                                      "signer": "Synthetic signer", "signed_at": now.isoformat(),
                                      "evidence": SimpleUploadedFile("signed.png", image.getvalue())}, format="multipart")
        self.assertEqual(response.status_code, 201, response.content)
        record = response.json()["id"]
        self.assertEqual(self.call(self.admin, "operations/theatre/")["bookings"][0]["consent"], "Recorded")
        client.force_login(self.reception)
        self.assertEqual(client.get(root + f"{record}/").status_code, 403)
        self.call(self.admin, f"operations/theatre/{booking['id']}/", {
            "action": "reschedule", "reason": "Synthetic schedule change", "starts_at": (now + timedelta(hours=3)).isoformat(),
            "ends_at": (now + timedelta(hours=4)).isoformat(),
        })
        self.call(self.admin, f"operations/consent/{record}/", {"reason": "Synthetic withdrawal"})
        self.assertEqual(self.call(self.admin, "operations/theatre/")["bookings"][0]["consent"], "Missing or withdrawn")

    def test_equipment_return_to_service_and_transport(self):
        technician = get_user_model().objects.create_user(username="synthetic-biomedical")
        porter = get_user_model().objects.create_user(username="synthetic-porter")
        grant_role(user=technician, facility=self.facility, role=Role.BIOMEDICAL)
        grant_role(user=porter, facility=self.facility, role=Role.TRANSPORT)
        asset = self.call(self.admin, "operations/equipment/", {"asset_id": "SYN-001", "name": "Synthetic asset",
            "department": self.department.pk, "location": "Synthetic ward", "service_due": today().isoformat()}, 201)
        ticket = self.call(self.reception, f"operations/equipment/{asset['id']}/tickets/", {"description": "Synthetic fault"}, 201)
        self.assertFalse(self.call(self.admin, "operations/equipment/")["assets"][0]["operational"])
        self.call(technician, f"operations/equipment/tickets/{ticket['id']}/service/", {
            "technician": technician.pk, "maintenance_date": today().isoformat(), "resolution": "Synthetic repair",
            "next_due": (today() + timedelta(days=30)).isoformat(),
        })
        self.assertTrue(self.call(self.admin, "operations/equipment/")["assets"][0]["operational"])
        row = self.call(self.inpatient, "operations/transport/", {"department": self.department.pk, "mode": "porter",
            "pickup": "Synthetic ward", "destination": "Synthetic theatre", "requested_at": timezone.now().isoformat()}, 201)
        path = f"operations/transport/{row['id']}/"
        self.assertEqual(self.call(porter, "operations/transport/")["tasks"], [])
        self.call(self.inpatient, path, {"action": "assign", "assignee": porter.pk})
        self.call(porter, path, {"action": "pickup"})
        self.assertEqual(self.call(porter, path, {"action": "arrive"})["status"], "arrived")

    def test_purchase_approval_partial_delivery_and_stock_retry(self):
        buyer = get_user_model().objects.create_user(username="synthetic-purchasing-buyer")
        grant_role(user=buyer, facility=self.facility, role=Role.INVENTORY)
        item = Supply.objects.create(facility=self.facility, name="Synthetic supply", unit="piece", stock=5)
        path = "operations/purchases/"
        supplier = self.call(buyer, path + "suppliers/", {"name": "Synthetic supplier"}, 201)
        request = self.call(buyer, path, {"supply": item.pk, "quantity": 20, "purpose": "Synthetic restock"}, 201)
        order = f"{path}{request['id']}/"
        quote = self.call(buyer, order + "quote/", {"supplier": supplier["id"], "unit_price": "10.00",
                                                   "reference": "SYN-QUOTE"}, 201)
        self.call(self.admin, order + "approve/", {"quote": quote["id"]}, 409)
        self.call(self.admin, path + "limit/", {"amount": "500.00"})
        self.call(buyer, order + "approve/", {"quote": quote["id"]}, 403)
        self.call(self.admin, order + "approve/", {"quote": quote["id"]})
        delivery = {"request_id": str(uuid4()), "quantity": 7, "invoice_reference": "SYN-INVOICE"}
        first = self.call(buyer, order + "receipt/", delivery, 201)
        self.assertEqual(first, self.call(buyer, order + "receipt/", delivery))
        self.assertEqual(self.call(buyer, path)["orders"][0]["remaining"], 13)
        self.call(buyer, order + "receipt/", {"request_id": str(uuid4()), "quantity": 14}, 409)
        item.refresh_from_db()
        self.assertEqual(item.stock, 12)
        self.assertEqual(SupplyMovement.objects.filter(supply=item).count(), 1)

    def test_incident_and_travel_upload_permissions_and_audit(self):
        media = self.enterContext(TemporaryDirectory())
        self.enterContext(self.settings(MEDIA_ROOT=media))
        reviewer = get_user_model().objects.create_user(username="synthetic-quality")
        grant_role(user=reviewer, facility=self.facility, role=Role.QUALITY)
        incident = self.call(self.reception, "operations/incidents/", {"category": "near miss", "location": "Synthetic reception",
            "occurred_at": timezone.now().isoformat(), "description": "Synthetic identifiable report"}, 201)
        self.assertEqual(self.call(self.inpatient, "operations/incidents/")["cases"], [])
        roots = f"/api/v1/organizations/{self.facility.organization_id}/facilities/{self.facility.pk}/operations/"
        client = APIClient()

        def upload(user, path):
            image = BytesIO()
            Image.new("RGB", (16, 16), "white").save(image, "PNG")
            client.force_login(user)
            response = client.post(roots + path, {
                "label": "Synthetic evidence", "file": SimpleUploadedFile("evidence.png", image.getvalue()),
            }, format="multipart")
            self.assertEqual(response.status_code, 201, response.content)
            return response.json()["id"]

        incident_files = f"incidents/{incident['id']}/files/"
        incident_file = upload(self.reception, incident_files)
        client.force_login(self.inpatient)
        self.assertEqual(client.get(roots + incident_files + f"{incident_file}/").status_code, 404)
        self.call(reviewer, f"operations/incidents/{incident['id']}/review/", {
            "reviewer": reviewer.pk, "corrective_action": "Synthetic corrective action", "due_date": today().isoformat(),
            "close": True,
        })
        case_data = {"name": "Synthetic traveller", "source": "phone", "due_date": today().isoformat(),
                     "coordinator": self.admin.pk, "country": "Synthetic country", "language": "English",
                     "requested_appointment": "Synthetic appointment", "next_action": "Verify documentation"}
        self.call(self.admin, "operations/international/", case_data, 403)
        self.call(self.admin, "operations/international/settings/", {"enabled": True})
        case = self.call(self.admin, "operations/international/", case_data, 201)
        travel_files = f"international/{case['id']}/files/"
        travel_file = upload(self.admin, travel_files)
        client.force_login(self.reception)
        self.assertEqual(client.get(roots + travel_files + f"{travel_file}/").status_code, 403)
        client.force_login(self.admin)
        result = client.get(roots + travel_files + f"{travel_file}/")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(AuditEvent.objects.filter(action="international.travel_document_accessed").count(), 1)
        self.assertTrue(b"".join(result.streaming_content).startswith(b"\x89PNG"))
