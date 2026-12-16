from datetime import timedelta
from decimal import Decimal
from io import StringIO
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .access import grant_role
from .front_desk import CLINIC_TIME
from .models import AuditEvent, Department, Facility, LabOrder, Organization, Patient, PatientPortalAccount, RoleAssignment, Visit

Role = RoleAssignment.Role


class EnquiryWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        org = Organization.objects.create(name="Synthetic facility")
        cls.facility = Facility.objects.create(organization=org, name="Main")
        cls.department = Department.objects.create(facility=cls.facility, name="General")
        cls.accounts = {}
        for role in (Role.RECEPTION, Role.DOCTOR, Role.REVIEWER, Role.BILLING, Role.ADMIN, Role.PHARMACY, Role.INVENTORY, Role.INPATIENT, Role.INSURANCE, Role.LAB):
            cls.accounts[role] = get_user_model().objects.create_user(username=f"synthetic-{role}")
            grant_role(user=cls.accounts[role], facility=cls.facility, role=role)
        grant_role(user=cls.accounts[Role.RECEPTION], facility=cls.facility, role=Role.BILLING)
        cls.other = Facility.objects.create(organization=org, name="Other")
        cls.outsider = get_user_model().objects.create_user(username="synthetic-other")
        grant_role(user=cls.outsider, facility=cls.other, role=Role.RECEPTION)

    def call(self, role, path, data=None, status=200, facility=None):
        facility = facility or self.facility
        client = APIClient()
        client.force_login(self.accounts[role])
        url = f"/api/v1/organizations/{facility.organization_id}/facilities/{facility.pk}/{path}"
        response = client.get(url) if data is None else client.post(url, data, format="json")
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def test_portal_account_status_and_provisioning_are_facility_scoped(self):
        patient = self.call(Role.RECEPTION, "patients/", {"name": "Synthetic portal user", "birth_date": "1990-04-19"}, 201)
        other_patient = Patient.objects.create(facility=self.other, name="Synthetic other", birth_date="1990-04-19")
        route = f"patients/{patient['id']}/portal-account/"
        credentials = {"username": "synthetic-new-portal", "password": "Sample-Lantern-6382!"}
        for role in (Role.RECEPTION, Role.ADMIN):
            self.call(role, route, status=403)
            self.call(role, route, credentials, 403)
        grant_role(user=self.accounts[Role.ADMIN], facility=self.facility, role=Role.RECEPTION)
        self.call(Role.ADMIN, route, status=403, facility=self.other)
        self.call(Role.ADMIN, f"patients/{other_patient.pk}/portal-account/", status=404)
        self.assertIsNone(self.call(Role.ADMIN, route)["account"])
        self.call(Role.ADMIN, route, credentials, 201)
        self.assertEqual(self.call(Role.ADMIN, route)["account"], {"username": credentials["username"], "active": True})
        self.call(Role.ADMIN, route, credentials, 409)
        self.assertEqual(AuditEvent.objects.filter(action="portal.account_created").count(), 1)
        portal = APIClient()
        self.assertTrue(portal.login(**credentials))
        self.assertEqual(portal.get("/api/v1/patient-portal/").json()["patient"], patient["name"])

    def test_enquiry_to_receipt_and_follow_up(self):
        r = Role.RECEPTION
        today = timezone.localdate(timezone=CLINIC_TIME)
        enquiry_values = {"name": "Synthetic caller", "phone": "0000000042", "source": "whatsapp",
                          "assignee_id": self.accounts[r].pk, "due_date": str(today), "notes": "Callback requested"}
        self.call(Role.BILLING, "enquiries/", enquiry_values, 403)
        self.call(r, "enquiries/", enquiry_values, 403, self.other)
        self.call(r, "enquiries/", {**enquiry_values, "assignee_id": self.outsider.pk}, 404)
        enquiry = self.call(r, "enquiries/", enquiry_values, 201)
        self.assertEqual(self.call(r, "enquiries/?view=today"), [enquiry])
        patient = self.call(r, "patients/", {"name": enquiry["name"], "birth_date": "1995-06-12",
                                            "phone": enquiry["phone"]}, 201)
        booking = {"patient": patient["id"], "department": self.department.pk, "doctor": self.accounts[Role.DOCTOR].pk,
                   "scheduled_at": (timezone.now() - timedelta(minutes=4)).isoformat(), "enquiry": enquiry["id"]}
        visit = self.call(r, "appointments/", booking, 201)
        self.assertEqual(self.call(r, "appointments/", booking), visit)
        self.call(r, "appointments/", {key: value for key, value in booking.items() if key != "enquiry"}, 409)
        self.assertEqual(self.call(r, "enquiries/?view=completed")[0]["appointment_id"], visit["id"])
        self.assertEqual(Visit.objects.count(), 1)
        path = f"appointments/{visit['id']}/"
        self.call(r, path + "change/", {"action": "check-in"})
        self.call(Role.DOCTOR, path + "change/", {"action": "start"})
        note = self.call(Role.DOCTOR, path + "note/", {"text": "Synthetic note", "version": 0})
        self.call(Role.REVIEWER, path + "sign/", {"version": note["version"]})
        bill = self.call(r, path + "bill/", {"items": [{"description": "Synthetic visit", "amount": "125.50"}]}, 201)
        self.assertEqual(Decimal(bill["total"]), Decimal("125.50"))
        task = self.call(r, "follow-ups/", {"patient": patient["id"], "assignee": self.accounts[r].pk,
                                            "due_date": str(today)}, 201)
        self.call(r, f"follow-ups/{task['id']}/complete/", {"outcome": "Callback completed"})
        profile = self.call(r, f"patients/{patient['id']}/")
        self.assertTrue({"Enquiry received", "OPD check-in", "Bill and receipt issued", "Follow-up completed"}
                        <= {entry["label"] for entry in profile["timeline"]})
        self.assertEqual(AuditEvent.objects.filter(action="enquiry.converted").count(), 1)

    def test_walk_in_and_no_show_permissions(self):
        r = Role.RECEPTION
        patient = self.call(r, "patients/", {"name": "Synthetic walk-in", "birth_date": "1994-04-12"}, 201)
        values = {"patient": patient["id"], "department": self.department.pk, "doctor": self.accounts[Role.DOCTOR].pk}
        now = timezone.now()
        walk_in = self.call(r, "appointments/", {**values, "scheduled_at": now.isoformat(), "walk_in": True}, 201)
        self.assertTrue(walk_in["walk_in"])
        self.assertEqual(walk_in["status"], "waiting")
        booked = self.call(r, "appointments/", {**values, "scheduled_at": (now - timedelta(minutes=2)).isoformat()}, 201)
        path = f"appointments/{booked['id']}/change/"
        self.call(Role.DOCTOR, path, {"action": "no-show"}, 403)
        self.assertEqual(self.call(r, path, {"action": "no-show"})["status"], "no_show")
        self.call(r, path, {"action": "check-in"}, 409)

    def test_workflow_rules_move_reminders_and_audit_one_outcome(self):
        r = Role.RECEPTION
        self.call(r, "workflow-rules/", status=403)
        for trigger in ("confirmation", "reminder"):
            self.call(Role.ADMIN, "workflow-rules/", {
                "trigger": trigger, "enabled": True, "offset_minutes": 60 if trigger == "reminder" else 0,
            })
        person = self.call(r, "patients/", {"name": "Synthetic callback", "birth_date": "1990-05-20"}, 201)
        start = timezone.now() + timedelta(hours=2)
        visit = self.call(r, "appointments/", {"patient": person["id"], "department": self.department.pk,
                                               "doctor": self.accounts[Role.DOCTOR].pk, "scheduled_at": start.isoformat()}, 201)
        by_trigger = {row["trigger"]: row for row in self.call(r, "workflow-tasks/")}
        reminder = by_trigger["Appointment reminder"]
        self.call(r, f"appointments/{visit['id']}/change/", {
            "action": "reschedule", "scheduled_at": (start + timedelta(hours=1)).isoformat(),
        })
        newer = {row["trigger"]: row for row in self.call(r, "workflow-tasks/")}["Appointment reminder"]
        self.assertEqual(newer["id"], reminder["id"])
        self.assertNotEqual(newer["due_at"], reminder["due_at"])
        confirmation = by_trigger["Booking confirmation"]
        path = f"workflow-tasks/{confirmation['id']}/complete/"
        self.call(r, path, {"outcome": "Synthetic confirmation completed"})
        self.call(r, path, {"outcome": "Synthetic confirmation completed"})
        self.assertEqual(AuditEvent.objects.filter(action="automation.task_completed").count(), 1)
        self.call(r, f"appointments/{visit['id']}/change/", {"action": "cancel"})
        self.assertEqual(len(self.call(r, "workflow-tasks/")), 1)

    def book_and_start(self):
        patient = self.call(Role.RECEPTION, "patients/", {"name": "Synthetic patient", "birth_date": "1991-05-10"}, 201)
        visit = self.call(Role.RECEPTION, "appointments/", {
            "patient": patient["id"], "department": self.department.pk, "doctor": self.accounts[Role.DOCTOR].pk,
            "scheduled_at": timezone.now().isoformat(),
        }, 201)
        prefix = f"appointments/{visit['id']}/"
        self.call(Role.RECEPTION, prefix + "change/", {"action": "check-in"})
        self.call(Role.DOCTOR, prefix + "change/", {"action": "start"})
        return patient, visit

    def test_invoice_and_discharge_with_insurer_settlement(self):
        patient, visit = self.book_and_start()
        desk = Role.INPATIENT
        bed = self.call(desk, "inpatient/beds/", {"ward": "Synthetic", "label": "001"}, 201)
        admission = self.call(desk, "inpatient/admissions/", {"visit": visit["id"], "bed": bed["id"]}, 201)
        insurer = Role.INSURANCE
        coverage = self.call(insurer, "insurance/coverage/", {"patient": patient["id"], "payer": "Synthetic insurer",
                                                              "member_number": "SYN-01"}, 201)
        preauth_path = f"insurance/patients/{patient['id']}/preauthorizations/"
        preauth = self.call(insurer, preauth_path, {"coverage": coverage["id"], "admission": admission["id"],
                                                   "status": "requested", "reference": "SYN-ADVANCE"})
        self.assertEqual(preauth["records"][0]["status"], "Requested")
        self.call(desk, preauth_path, status=403)
        invoice = self.call(Role.BILLING, "finance/invoices/", {"visit": visit["id"], "admission": admission["id"]}, 201)
        path = f"finance/invoices/{invoice['id']}/"
        deposit = {"request_id": str(uuid4()), "kind": "deposit", "amount": "30.00"}
        self.assertEqual(self.call(Role.BILLING, path + "transactions/", deposit, 201)["credit"], "30.00")
        self.assertEqual(len(self.call(Role.BILLING, path + "transactions/", deposit)["transactions"]), 1)
        self.call(Role.BILLING, path, {"items": [{"description": "Synthetic IPD charge", "amount": "150.00"}]})
        payment = {"request_id": str(uuid4()), "kind": "payment", "amount": "50.00"}
        self.assertEqual(self.call(Role.BILLING, path + "transactions/", payment, 201)["balance"], "70.00")
        refund = {"request_id": str(uuid4()), "kind": "refund", "amount": "10.00", "reference": "Synthetic correction"}
        self.call(Role.BILLING, path + "transactions/", refund, 403)
        grant_role(user=self.accounts[Role.BILLING], facility=self.facility, role=Role.ADMIN)
        self.assertEqual(self.call(Role.BILLING, path + "transactions/", refund, 201)["balance"], "80.00")
        claim = self.call(insurer, "insurance/claims/", {"invoice": invoice["id"], "coverage": coverage["id"]}, 201)
        self.assertEqual(claim["admission"], admission["id"])
        claim_path = f"insurance/claims/{claim['id']}/"
        self.call(insurer, claim_path + "tracking/", {"preauthorization": "requested", "preauth_reference": "SYN-PA",
            "missing_documents": "Synthetic attachment", "document_owner": self.accounts[insurer].pk})
        self.call(insurer, claim_path + "status/", {"status": "submitted", "reference": "SYN-CLAIM"})
        self.call(insurer, claim_path + "status/", {"status": "approved"})
        settled = {"settlement_amount": "80.00", "settlement_reference": "SYN-SETTLED"}
        self.assertEqual(self.call(insurer, claim_path + "settlement/", settled)["settlement_amount"], "80.00")
        prefix = f"inpatient/admissions/{admission['id']}/"
        checklist = {"owner": self.accounts[desk].pk, "complete": True}
        self.call(desk, prefix + "checklist/", {**checklist, "task": "billing"})
        self.call(desk, prefix + "change/", {"action": "discharge", "version": admission["version"]}, 409)
        self.call(desk, prefix + "checklist/", {**checklist, "task": "follow_up"}, 409)
        self.call(Role.RECEPTION, "appointments/", {"patient": patient["id"], "department": self.department.pk,
            "doctor": self.accounts[Role.DOCTOR].pk, "scheduled_at": (timezone.now() + timedelta(days=1)).isoformat()}, 201)
        for task in ("summary", "pharmacy", "follow_up"):
            self.call(desk, prefix + "checklist/", {**checklist, "task": task})
        self.call(desk, prefix + "change/", {"action": "discharge", "version": admission["version"]})
        self.assertFalse(self.call(desk, "inpatient/beds/")[0]["occupied"])

    def test_prescription_return_and_portal_report_ownership(self):
        patient, visit = self.book_and_start()
        pharmacy = Role.PHARMACY
        medicine = self.call(pharmacy, "pharmacy/medicines/", {"name": "Synthetic medicine"}, 201)
        url = f"pharmacy/medicines/{medicine['id']}/movements/"
        self.call(pharmacy, url, {"request_id": str(uuid4()), "quantity": 12, "lot": "SYN-1",
                                 "expires_on": (timezone.localdate() + timedelta(days=30)).isoformat()}, 201)
        ordered = self.call(Role.DOCTOR, "pharmacy/prescriptions/", {
            "visit": visit["id"], "medicine": medicine["id"], "quantity": 5, "instructions": "Synthetic only",
        })[0]
        order = self.call(Role.DOCTOR, "laboratory/orders/", {
            "visit": visit["id"], "name": "Synthetic scan", "modality": "radiology", "request_id": str(uuid4()),
        }, 201)
        path = f"laboratory/orders/{order['id']}/"
        self.call(Role.LAB, path + "collect/", {})
        result = self.call(Role.LAB, path + "result/", {"result": "Synthetic result", "version": 0})
        self.call(Role.REVIEWER, path + "review/", {"version": result["version"]})
        portal = APIClient()
        other = APIClient()
        users = get_user_model()
        portal_user = users.objects.create_user(username="synthetic-portal-patient")
        other_user = users.objects.create_user(username="synthetic-other-patient")
        other_patient = Patient.objects.create(facility=self.facility, name="Other synthetic", birth_date="1996-01-01")
        PatientPortalAccount.objects.create(patient_id=patient["id"], user=portal_user)
        PatientPortalAccount.objects.create(patient=other_patient, user=other_user)
        portal.force_login(portal_user)
        other.force_login(other_user)
        self.assertEqual(portal.get("/api/v1/patient-portal/").json()["reports"], [])
        self.call(Role.REVIEWER, path + "release/", {})
        self.assertEqual(portal.get("/api/v1/patient-portal/").json()["reports"], [])
        self.assertEqual(other.get("/api/v1/patient-portal/").json()["reports"], [])
        self.assertEqual(other.get(f"/api/v1/patient-portal/reports/{order['id']}/").status_code, 404)
        summary_url = f"/api/v1/patient-portal/reports/{order['id']}/summary/"
        self.assertEqual(portal.get(summary_url).status_code, 404)
        from unittest.mock import patch
        phone = "9000000013"
        Patient.objects.filter(pk=patient["id"]).update(phone=phone)
        self.enterContext(self.settings(PATIENT_PORTAL_FACILITY_ID=self.facility.pk,
                                        REPORT_SMS_SENDER="tests.send", DEMO_OTP=False))
        guest = APIClient()
        otp_url = "/api/v1/hospital/report-otp/"
        with patch("clinic.report_access.import_string") as provider:
            result = guest.post(otp_url, {"phone": phone}, format="json")
            self.assertNotIn("demo_code", result.json())
            code = provider.return_value.call_args.args[1]
        verified = guest.post(otp_url, {"phone": phone, "code": code}, format="json")
        self.assertEqual(verified.json()["reports"][0]["id"], order["id"])
        self.assertIsNone(guest.get("/api/v1/auth/session/").json()["username"])
        download = guest.get(summary_url)
        guest.post(otp_url, {"close": True}, format="json")
        self.assertEqual(guest.get(summary_url).status_code, 404)
        self.assertEqual(download.status_code, 200)
        self.assertIn("attachment", download["Content-Disposition"])
        self.assertIn("Synthetic result", download.content.decode())
        self.assertEqual(other.get(summary_url).status_code, 404)
        staff = APIClient()
        staff.force_login(self.accounts[Role.RECEPTION])
        base = f"/api/v1/organizations/{self.facility.organization_id}/facilities/{self.facility.pk}/patients/"
        staff_url = f"{base}{patient['id']}/reports/{order['id']}/"
        self.assertEqual(self.call(Role.RECEPTION, f"patients/{patient['id']}/")["reports"][0]["id"], order["id"])
        self.assertIn("Synthetic result", staff.get(staff_url).content.decode())
        self.assertEqual(AuditEvent.objects.filter(action="frontdesk.report_downloaded").count(), 1)
        self.assertEqual(staff.get(staff_url + "scan/").status_code, 404)  # no image uploaded
        self.assertEqual(staff.get(f"{base}{other_patient.pk}/reports/{order['id']}/").status_code, 404)
        for denied in (self.accounts[Role.BILLING], self.outsider, portal_user):
            client = APIClient()
            client.force_login(denied)
            self.assertEqual(client.get(staff_url).status_code, 403)
        LabOrder.objects.filter(pk=order["id"]).update(released_at=None)
        self.assertEqual(staff.get(staff_url).status_code, 404)
        LabOrder.objects.filter(pk=order["id"]).update(released_at=timezone.now())
        home = portal.get("/api/v1/patient-portal/").json()
        self.assertEqual(home["medicines"], [])  # visit note is not signed yet
        self.assertEqual([row["status"] for row in home["queue"]], ["consultation"])
        self.assertEqual(other.get("/api/v1/patient-portal/").json()["queue"], [])
        waiting = Visit.objects.create(patient=other_patient, department=self.department,
                                       doctor=self.accounts[Role.DOCTOR], scheduled_at=timezone.now(),
                                       status=Visit.Status.WAITING, checked_in_at=timezone.now())
        self.assertEqual(other.get("/api/v1/patient-portal/").json()["queue"][0]["ahead"], 1)
        waiting.delete()
        workflow = f"appointments/{visit['id']}/"
        note = self.call(Role.DOCTOR, workflow + "note/", {"text": "Synthetic note", "version": 0})
        self.call(Role.REVIEWER, workflow + "sign/", {
            "version": note["version"], "prescription_review": note["prescription_review"],
        })
        self.assertEqual(portal.get("/api/v1/patient-portal/").json()["medicines"][0]["name"], "Synthetic medicine")
        self.assertEqual(other.get("/api/v1/patient-portal/").json()["medicines"], [])
        batch = self.call(Role.INVENTORY, "pharmacy/stock/")["batches"][0]
        dispatch = {"request_id": str(uuid4()), "prescription": ordered["id"], "batch": batch["id"], "quantity": 5}
        movement = self.call(pharmacy, url, dispatch, 201)
        self.assertEqual(self.call(pharmacy, url, dispatch), movement)
        returned = {"request_id": str(uuid4()), "returned_from": movement["id"], "quantity": 2, "restock": True}
        self.assertEqual(self.call(pharmacy, url, returned, 201), self.call(pharmacy, url, returned))
        stock = self.call(Role.INVENTORY, "pharmacy/stock/")
        self.assertEqual(stock["medicines"][0]["stock"], 9)
        self.assertEqual(stock["batches"][0]["stock"], 9)

    def test_referral_feedback_reports_and_campaign_optouts(self):
        r = Role.RECEPTION
        patient, visit = self.book_and_start()
        contact = self.call(r, "referrals/contacts/", {"facility_name": "Synthetic referring facility"})[0]
        referral = self.call(r, "referrals/", {
            "patient": patient["id"], "contact": contact["id"], "direction": "inbound",
            "owner": self.accounts[r].pk, "next_action": "Book visit",
        }, 201)
        self.call(r, f"referrals/{referral['id']}/", {"owner": self.accounts[r].pk,
                                                        "next_action": "Review outcome", "appointment": visit["id"]})
        prefix = f"appointments/{visit['id']}/"
        note = self.call(Role.DOCTOR, prefix + "note/", {"text": "Synthetic note", "version": 0})
        self.call(Role.REVIEWER, prefix + "sign/", {"version": note["version"]})
        self.assertEqual(self.call(r, "referrals/")[0]["status"], "Completed visit")
        feedback = self.call(r, "feedback/", {"visit": visit["id"], "satisfaction": 5,
                                               "recommendation": 9, "complaint": "Synthetic complaint"}, 201)
        self.call(r, f"feedback/{feedback['id']}/resolve/", {"owner": self.accounts[r].pk,
            "resolution": "Synthetic follow-up completed", "complete": True})
        flagged = self.call(Role.DOCTOR, "care-review/", {"visit": visit["id"], "risk": "routine",
                             "owner": self.accounts[Role.REVIEWER].pk, "reason": "Synthetic clinician reason"})[0]
        self.call(Role.RECEPTION, "care-review/", status=403)
        self.call(Role.REVIEWER, f"care-review/{flagged['id']}/complete/", {})

        excluded = self.call(r, "patients/", {"name": "Synthetic opted out", "birth_date": "1988-06-01"}, 201)
        for patient_id, allowed in ((patient["id"], True), (excluded["id"], False)):
            self.call(r, f"communications/patients/{patient_id}/consent/",
                      {"channel": "sms", "purpose": "campaign", "allowed": allowed})
        template = self.call(Role.ADMIN, "communications/templates/", {
            "title": "Synthetic campaign", "language": "hi", "body": "Synthetic test only",
        })[0]
        self.call(r, f"communications/templates/{template['id']}/approve/", {}, 403)
        self.call(Role.ADMIN, f"communications/templates/{template['id']}/approve/", {})
        schedule = {"title": "Synthetic outreach", "channel": "sms", "patient_ids": [patient["id"], excluded["id"]],
                    "template": template["id"], "scheduled_at": (timezone.now() - timedelta(seconds=1)).isoformat()}
        self.call(Role.ADMIN, "campaigns/", {**schedule, "patient_ids": [992222]}, 400)
        campaign = self.call(Role.ADMIN, "campaigns/", schedule)[0]
        path = f"campaigns/{campaign['id']}/run/"
        self.assertEqual(self.call(Role.ADMIN, path, {"test": True})["status"], "simulated")
        simulated = self.call(Role.ADMIN, path, {})
        self.assertEqual((simulated["simulated"], simulated["suppressed"]), (1, 1))
        self.call(Role.ADMIN, path, {})
        self.assertEqual(len(self.call(r, f"communications/patients/{patient['id']}/messages/")), 1)
        self.assertEqual(self.call(r, f"communications/patients/{excluded['id']}/messages/"), [])
        report = self.call(Role.ADMIN, f"reports/summary/?department={self.department.pk}")["kpis"]
        self.assertEqual(report["referral_conversion"], 100)
        self.assertEqual(report["nps"], 100)
        self.assertEqual(report["simulated_deliveries"], 1)
        self.call(Role.ADMIN, "campaigns/", {**schedule, "title": "Scheduled simulation"})
        output = StringIO()
        for _ in range(2):
            call_command("run_due_campaigns", facility=self.facility.pk,
                         actor=self.accounts[Role.ADMIN].username, stdout=output)
        self.assertIn("Simulated 1 due campaigns.", output.getvalue())
        self.assertIn("Simulated 0 due campaigns.", output.getvalue())

    def test_mock_integration_fail_retry_and_audit(self):
        self.call(Role.RECEPTION, "integrations/", status=403)
        check = self.call(Role.ADMIN, "integrations/", {"adapter": "lab", "simulate_failure": True}, 201)
        self.assertFalse(check["succeeded"])
        retry = self.call(Role.ADMIN, "integrations/", {"adapter": "lab", "retry_of": check["id"]}, 201)
        self.assertTrue(retry["succeeded"])
        self.assertEqual(self.call(Role.ADMIN, "integrations/", {"adapter": "lab", "retry_of": check["id"]}), retry)
        status = self.call(Role.ADMIN, "integrations/")
        self.assertEqual(len(status["history"]), 2)
        self.assertTrue(all(row["status"] == "Awaiting setup" for row in status["adapters"]))
        self.assertEqual(AuditEvent.objects.filter(action="integration.mock_check_recorded").count(), 2)
