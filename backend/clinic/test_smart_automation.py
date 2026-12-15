import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from .availability import IST
from .models import (
    ClinicHours, Department, Facility, FollowUp, Medicine, OPDToken, Organization,
    Patient, PatientConsent, PatientNotification, PatientPortalAccount, PortalAccess,
    RoleAssignment, Visit,
)
from .smart_notifications import ProviderRejected, run_due, update_delivery

R = RoleAssignment.Role
N = PatientNotification.Kind
Status = PatientNotification.Status
NOW = datetime(2026, 12, 14, 10, tzinfo=IST)


def setup_clinic():
    org = Organization.objects.create(name="Synthetic automation hospital")
    facility = Facility.objects.create(organization=org, name="Synthetic main")
    department = Department.objects.create(facility=facility, name="General")
    users = {}
    for role in (R.RECEPTION, R.DOCTOR, R.REVIEWER):
        user = get_user_model().objects.create_user(username=f"automation-{role}", first_name="Synthetic staff")
        assignment = RoleAssignment.objects.create(facility=facility, user=user, role=role)
        users[role] = user
        if role == R.DOCTOR:
            ClinicHours.objects.create(assignment=assignment, department=department, minutes=15,
                                       weekly=["09:00-17:00"] * 7, location="OPD 1")
    return facility, department, users


def patient_account(facility, suffix):
    user = get_user_model().objects.create_user(username="automation-patient-" + suffix)
    patient = Patient.objects.create(facility=facility, name="Synthetic patient", birth_date="1991-03-01",
                                     phone="9000000001")
    account = PatientPortalAccount.objects.create(patient=patient, user=user)
    PortalAccess.objects.create(account=account, whatsapp_phone="+919000000001")
    PatientConsent.objects.create(patient=patient, channel="whatsapp", purpose="care", allowed=True)
    return user, patient


def client_for(user):
    client = APIClient()
    client.force_login(user)
    return client


def path(facility):
    return f"/api/v1/organizations/{facility.organization_id}/facilities/{facility.pk}/"


@override_settings(CAREOS_WHATSAPP_PROVIDER="mock", CAREOS_FOLLOWUP_DAYS=7)
class SmartAutomationTests(TestCase):
    def setUp(self):
        self.facility, self.department, self.users = setup_clinic()
        self.user, self.patient = patient_account(self.facility, "one")
        self.other_user, self.other = patient_account(self.facility, "two")
        self.portal = client_for(self.user)
        self.reception = client_for(self.users[R.RECEPTION])
        self.base = path(self.facility)
        self.enterContext(patch("django.utils.timezone.now", return_value=NOW))

    def book(self, minute, patient=None, enquiry=None):
        payload = {
            "patient": (patient or self.patient).pk, "doctor": self.users[R.DOCTOR].pk,
            "department": self.department.pk, "scheduled_at": (NOW + timedelta(minutes=minute)).isoformat(),
        }
        if enquiry:
            payload["enquiry"] = enquiry
        response = self.reception.post(self.base + "appointments/", payload, format="json")
        self.assertIn(response.status_code, {200, 201}, response.content)
        return Visit.objects.get(pk=response.json()["id"])

    def test_request_confirmation_retry_and_private_queue(self):
        payload = {"key": str(uuid4()), "doctor": self.users[R.DOCTOR].pk,
                   "scheduled_at": (NOW + timedelta(minutes=15)).isoformat()}
        url = "/api/v1/chart/appointment-requests/"
        first = self.portal.post(url, payload, format="json")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(self.portal.post(url, payload, format="json").json(), {"id": first.json()["id"], "appointment": None})
        self.assertEqual(Visit.objects.count(), 0)
        self.assertEqual(OPDToken.objects.count(), 0)
        visit = self.book(15, enquiry=first.json()["id"])
        self.assertEqual(self.book(15, enquiry=first.json()["id"]).pk, visit.pk)
        second = self.book(30, patient=self.other)
        self.assertNotEqual(second.opd_token.number, visit.opd_token.number)
        for row in (visit, second):
            self.assertEqual(self.reception.post(self.base + f"appointments/{row.pk}/change/",
                                                {"action": "check-in"}, format="json").status_code, 200)
        queue = self.base + "opd/automation/"
        group = visit.opd_token.session_id
        self.assertEqual(self.reception.post(queue, {"action": "next", "session": group}, format="json").status_code, 200)
        self.assertEqual(self.reception.post(queue, {"action": "next", "session": group}, format="json").status_code, 409)
        mine = client_for(self.other_user).get("/api/v1/chart/live-opd/").json()
        self.assertEqual([item["visit"] for item in mine], [second.pk])
        self.assertEqual(mine[0]["ahead"], 1)
        self.assertEqual(mine[0]["serving"], "AM-001")
        self.assertNotIn("patient", mine[0])
        for action in ("skip", "recall", "start"):
            response = self.reception.post(queue, {"action": action, "session": group, "visit": visit.pk}, format="json")
            self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(client_for(self.other_user).post(queue, {"action": "next", "session": group}, format="json").status_code, 403)
        satellite = Facility.objects.create(organization=self.facility.organization, name="Other facility")
        self.assertEqual(self.reception.get(path(satellite) + "opd/automation/").status_code, 403)

    def test_mock_retries_and_delay_and_status_tracking(self):
        first = self.book(15)
        self.assertEqual(self.book(30, patient=self.other).opd_token.number, 2)
        with patch("clinic.smart_notifications.send", side_effect=ProviderRejected(retry=True)):
            run_due()
        booking = PatientNotification.objects.get(visit=first, kind=N.BOOKING)
        self.assertEqual(booking.attempts, 1)
        self.assertEqual(booking.status, Status.PENDING)
        soon = PatientNotification.objects.get(visit=first, kind=N.QUEUE_SOON)
        self.assertEqual(soon.due_at, NOW + timedelta(minutes=2))
        with patch("django.utils.timezone.now", return_value=NOW + timedelta(minutes=3)):
            run_due()
            run_due()
        booking.refresh_from_db()
        self.assertEqual(booking.attempts, 2)
        self.assertEqual(booking.status, Status.SIMULATED)
        self.assertEqual(PatientNotification.objects.filter(visit=first, kind=N.QUEUE_SOON).count(), 1)
        with patch("django.utils.timezone.now", return_value=NOW + timedelta(minutes=35)):
            self.reception.post(self.base + f"appointments/{first.pk}/change/", {"action": "check-in"}, format="json")
            # The first patient is already past the slot; the following booked token waits behind them.
            run_due()
        delayed = PatientNotification.objects.get(kind=N.QUEUE_DELAY)
        self.assertEqual(delayed.status, Status.SIMULATED)
        booking.status, booking.provider_id = Status.ACCEPTED, "provider-test-1"
        booking.save()
        update_delivery({"id": booking.provider_id, "status": "delivered"})
        update_delivery({"id": booking.provider_id, "status": "sent"})
        booking.refresh_from_db()
        self.assertEqual(booking.status, Status.DELIVERED)

    def test_prescription_release_and_followup_lifecycle(self):
        visit = self.book(15)
        suffix = f"appointments/{visit.pk}/"
        doctor = client_for(self.users[R.DOCTOR])
        reviewer = client_for(self.users[R.REVIEWER])
        self.reception.post(self.base + suffix + "change/", {"action": "check-in"}, format="json")
        doctor.post(self.base + suffix + "change/", {"action": "start"}, format="json")
        medicine = Medicine.objects.create(facility=self.facility, name="Synthetic example")
        draft = doctor.post(self.base + "pharmacy/prescriptions/", {
            "visit": visit.pk, "medicine": medicine.pk, "quantity": 1, "instructions": "Synthetic training only.",
        }, format="json")
        self.assertEqual(draft.status_code, 200)
        item = draft.json()[0]
        edit = self.base + suffix + f"prescriptions/{item['id']}/draft/"
        note = doctor.post(self.base + suffix + "note/", {
            "text": "Synthetic encounter", "version": 0, "follow_up_requested": True,
        }, format="json").json()
        pdf = f"/api/v1/chart/prescriptions/{visit.pk}/pdf/"
        self.assertEqual(self.portal.get(pdf).status_code, 404)
        self.assertEqual(reviewer.post(self.base + suffix + "sign/", {"version": note["version"]}, format="json").status_code, 409)
        self.assertEqual(doctor.post(edit, {"action": "update", "quantity": 2,
                                          "instructions": "Updated synthetic dosage."}, format="json").status_code, 200)
        stale = reviewer.post(self.base + suffix + "sign/", {
            "version": note["version"], "prescription_review": note["prescription_review"],
        }, format="json")
        self.assertEqual(stale.status_code, 409)
        note = reviewer.get(self.base + suffix + "note/").json()
        response = reviewer.post(self.base + suffix + "sign/", {
            "version": note["version"], "prescription_review": note["prescription_review"],
        }, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(doctor.post(edit, {"action": "remove"}, format="json").status_code, 409)
        download = self.portal.get(pdf)
        self.assertTrue(download.content.startswith(b"%PDF-"))
        self.assertIn("attachment", download.headers["Content-Disposition"])
        self.assertEqual(client_for(self.other_user).get(pdf).status_code, 404)
        follow = FollowUp.objects.get(visit=visit)
        self.assertEqual(follow.due_date, (NOW + timedelta(days=7)).date())
        reminder = self.base + f"follow-ups/{follow.pk}/reminder/"
        date = (NOW + timedelta(days=9)).date().isoformat()
        self.assertEqual(doctor.post(reminder, {"due_date": date}, format="json").status_code, 200)
        with patch("django.utils.timezone.now", return_value=NOW + timedelta(days=7)):
            run_due()
            self.assertFalse(PatientNotification.objects.filter(kind=N.FOLLOW_UP).exists())
        with patch("django.utils.timezone.now", return_value=NOW + timedelta(days=9)):
            run_due()
            self.assertEqual(PatientNotification.objects.get(kind=N.FOLLOW_UP).status, Status.SIMULATED)
        self.assertEqual(self.reception.post(reminder, {}, format="json").status_code, 200)
        follow.refresh_from_db()
        self.assertIsNotNone(follow.completed_at)

    def test_opt_out_and_cancelled_appointment_suppress_notifications(self):
        visit = self.book(15)
        self.assertEqual(self.portal.post("/api/v1/chart/", {
            "field": "whatsapp", "value": False,
        }, format="json").status_code, 200)
        run_due()
        self.assertEqual(PatientNotification.objects.get(visit=visit, kind=N.BOOKING).status, Status.SUPPRESSED)
        other = self.book(30, patient=self.other)
        self.assertEqual(self.reception.post(self.base + f"appointments/{other.pk}/change/", {
            "action": "cancel",
        }, format="json").status_code, 200)
        run_due()
        self.assertEqual(PatientNotification.objects.get(visit=other, kind=N.BOOKING).status, Status.SUPPRESSED)

    @override_settings(CAREOS_WHATSAPP_PROVIDER="meta", CAREOS_WHATSAPP_PHONE_ID="12345",
                       CAREOS_WHATSAPP_APP_SECRET="test-webhook-secret", CAREOS_WHATSAPP_VERIFY_TOKEN="test-verifier")
    def test_webhook_requires_signature_and_tracks_delivery(self):
        visit = self.book(15)
        row = PatientNotification.objects.get(visit=visit, kind=N.BOOKING)
        row.status = Status.ACCEPTED
        row.provider_id = "synthetic-provider-message"
        row.save()
        body = json.dumps({"entry": [{"changes": [{"value": {
            "metadata": {"phone_number_id": "12345"},
            "statuses": [{"id": row.provider_id, "status": "delivered"}],
        }}]}]}).encode()
        url = "/api/v1/whatsapp/webhook/"
        client = APIClient(enforce_csrf_checks=True)
        self.assertEqual(client.post(url, body, content_type="application/json").status_code, 403)
        digest = "sha256=" + hmac.digest(b"test-webhook-secret", body, "sha256").hex()
        self.assertEqual(client.post(url, body, content_type="application/json",
                                     HTTP_X_HUB_SIGNATURE_256=digest).status_code, 204)
        row.refresh_from_db()
        self.assertEqual(row.status, Status.DELIVERED)


class ConcurrentOPDTests(TransactionTestCase):
    def confirm_concurrently(self, slots):
        facility, department, users = setup_clinic()
        patients = [patient_account(facility, str(i))[1] for i in range(2)]
        barrier = Barrier(2)

        def confirm(i):
            close_old_connections()
            try:
                client = client_for(users[R.RECEPTION])
                barrier.wait(timeout=10)
                return client.post(path(facility) + "appointments/", {
                    "patient": patients[i].pk, "doctor": users[R.DOCTOR].pk, "department": department.pk,
                    "scheduled_at": (NOW + timedelta(minutes=slots[i])).isoformat(),
                }, format="json").status_code
            finally:
                close_old_connections()

        with patch("django.utils.timezone.now", return_value=NOW), ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(confirm, range(2)))

    def test_simultaneous_confirmations_allocate_distinct_tokens(self):
        self.assertEqual(self.confirm_concurrently([15, 30]), [201, 201])
        self.assertEqual(list(OPDToken.objects.order_by("number").values_list("number", flat=True)), [1, 2])

    def test_simultaneous_confirmations_for_one_slot(self):
        self.assertEqual(sorted(self.confirm_concurrently([15, 15])), [201, 409])
        self.assertEqual(OPDToken.objects.count(), 1)
