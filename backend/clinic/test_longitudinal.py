from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import tempfile
import uuid
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .access import grant_role
from .availability import IST, openings
from .models import (Admission, ClinicHours, PatientPortalAccount, Bed, Department, Facility, Organization, Patient, PortalAccess, Visit, Note,
                     Medicine, Prescription, ChartEntry, PortalBooking)


class ChartTests(TestCase):
    def setUp(self):
        cache.clear()
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(self.settings(MEDIA_ROOT=tmp))
        f = self.f = Facility.objects.create(organization=Organization.objects.create(name="Synthetic"), name="North")
        self.base = f"/api/v1/organizations/{f.organization_id}/facilities/{f.pk}/"
        self.doc, self.admin = [get_user_model().objects.create_user(username="synthetic-"+x)
                                for x in ["doctor", "admin"]]
        grant_role(user=self.doc, facility=f, role="doctor")
        for role in ["reception", "admin", "inpatient"]:
            grant_role(user=self.admin, facility=f, role=role)
        self.client.force_login(self.admin)
        self.unit = Department.objects.create(facility=f, name="General")
        self.a, self.b = [Patient.objects.create(facility=f, birth_date="1990-01-01", name="Synthetic "+x)
                          for x in "AB"]
        self.v = Visit.objects.create(patient=self.a, doctor=self.doc, department=self.unit,
                                      scheduled_at=timezone.now()-timedelta(days=90), status="complete")
        Note.objects.create(visit=self.v, text="INTERNAL", signed_at=timezone.now(), signed_by=self.doc)
        self.patient = self.activate(self.a)
        self.other = self.activate(self.b)
        self.path = f"appointments/{self.v.pk}/publish/"

    def staff(self, path, data, expected=200):
        r = self.client.post(self.base+path, data, content_type="application/json")
        self.assertEqual(r.status_code, expected, r.content)
        return r.json()

    def invite(self, patient, action="invite"):
        return self.staff(f"patients/{patient.pk}/access/", dict(verified=True, action=action))

    def activate(self, patient):
        invite = self.invite(patient)
        portal = APIClient(enforce_csrf_checks=True)
        url = "/api/v1/chart/activate/"
        data = dict(**invite, password="Synthetic-Pond-4792!")
        self.assertEqual(portal.post(url, data, format="json").status_code, 403)
        token = portal.get("/api/v1/auth/session/").json()["csrfToken"]
        portal.credentials(HTTP_X_CSRFTOKEN=token)
        self.assertEqual(portal.post(url, data, format="json").status_code, 200)
        self.assertEqual(portal.post(url, data, format="json").status_code, 409)
        data.pop("code")
        self.assertEqual(portal.post("/api/v1/auth/login/", data, format="json").status_code, 200)
        portal.credentials(HTTP_X_CSRFTOKEN=portal.get("/api/v1/auth/session/").json()["csrfToken"])
        return portal

    def chart(self, client=None):
        r = (client or self.patient).get("/api/v1/chart/?patient="+str(self.b.pk))
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def test_expiry_reissue_revocation(self):
        old = self.invite(self.a)
        self.assertEqual(self.patient.get("/api/v1/chart/").status_code, 403)
        new = self.invite(self.a)
        url = "/api/v1/chart/activate/"
        self.assertEqual(self.client.post(url, old).status_code, 409)
        PortalAccess.objects.update(expires=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.client.post(url, new).status_code, 409)
        self.invite(self.b, "disable")
        self.assertEqual(self.other.get("/api/v1/chart/").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/chart/").status_code, 403)

    def test_stay_transfer_order_release(self):
        beds = [Bed.objects.create(facility=self.f, ward="North", label=x) for x in "AB"]
        path = "inpatient/admissions/"
        stay = self.staff(path, dict(visit=self.v.pk, bed=beds[0].pk), 201)
        self.assertEqual(self.chart()["stays"][0]["bed"], "A")
        path += str(stay["id"])+"/change/"
        self.staff(path, dict(action="transfer", version=1, bed=beds[1].pk))
        self.assertEqual(self.chart()["stays"][0]["bed"], "B")
        self.assertFalse(self.chart(self.other)["stays"])
        data = dict(kind="Inpatient", title="Synthetic medicine", status="Active", instructions="Synthetic",
                    day="2026-01-01", published=True)
        self.staff(self.path, data, 403)
        self.client.force_login(self.doc)
        entry = self.staff(self.path, data)["entries"][0]
        self.assertEqual(self.chart()["entries"][0]["status"], "Active")
        self.staff(self.path, dict(data, id=entry["id"], updated=entry["updated"], status="Discontinued"))
        self.staff(self.path, dict(data, kind="Discharge medicine"))
        Prescription.objects.create(visit=self.v, medicine=Medicine.objects.create(facility=self.f, name="Synthetic"),
                                    author=self.doc, quantity=1, instructions="Synthetic")
        self.client.force_login(self.admin)
        self.staff(path, dict(action="discharge", version=2))
        c = self.chart()
        self.assertTrue(c["stays"][0]["discharged"])
        self.assertEqual(len(c["stays"][0]["history"]), 2)
        self.assertEqual(len(c["medicines"]), 1)
        self.assertEqual({e["status"] for e in c["entries"]}, {"Active", "Discontinued"})
        self.assertFalse(self.chart(self.other)["medicines"])

    def test_private_records_and_download(self):
        self.client.force_login(self.doc)
        data = dict(kind="Follow-up", title="Review", day="2026-04-01", instructions="Synthetic",
                    status="Due", published=False)
        entry = self.staff(self.path, data)["entries"][0]
        self.assertFalse(self.chart()["entries"])
        updated = self.staff(self.path, dict(data, id=entry["id"], updated=entry["updated"], published=True))["entries"][0]
        self.assertEqual(self.chart()["entries"][0]["day"], data["day"])
        self.staff(self.path, dict(data, id=entry["id"], updated=updated["updated"]))
        self.assertFalse(self.chart()["entries"])
        self.staff(self.path, dict(data, kind="Procedure", clinician=self.doc.pk, status="Completed", published=True))
        for status in [200, 409]:
            file = SimpleUploadedFile("example.pdf", b"%PDF-1.4\n%%EOF")
            r = self.client.post(self.base+self.path, dict(data, kind="Archive", published=True, file=file))
            self.assertEqual(r.status_code, status, r.content)
        row = ChartEntry.objects.get(kind="Archive")
        url = f"/api/v1/chart/files/archive/{row.pk}/"
        self.assertEqual(self.patient.get(url).status_code, 200)
        self.assertEqual(self.other.get(url).status_code, 404)
        self.assertFalse(self.chart(self.other)["entries"])
        self.assertNotIn("INTERNAL", str(self.chart()))
        self.staff(self.path, dict(data, kind="Archive", id=row.pk, updated=row.updated.isoformat()))
        self.assertEqual(self.patient.get(url).status_code, 404)

    def test_shared_calendar(self):
        leave = (timezone.now().astimezone(IST).date()+timedelta(days=1)).isoformat()
        self.staff("hours/", dict(doctor=self.doc.pk, department=self.unit.pk, location="East", minutes=30,
                                  weekly=["09:00-10:00"]*7, exceptions={leave:""}))
        slots = self.chart()["doctors"][0]["slots"]
        self.assertFalse(any(t.startswith(leave) for t in slots))
        url = "/api/v1/chart/booking/"
        def send(client, state=200, **kwargs):
            r = client.post(url, dict({"key":str(uuid.uuid4()),"doctor":self.doc.pk}, **kwargs), format="json")
            self.assertEqual(r.status_code, state, r.content)
            return r.json()
        data = dict(key=str(uuid.uuid4()), action="book", scheduled_at=slots[0], origin=self.v.pk)
        first = send(self.patient, **data)
        self.assertEqual(send(self.patient, **data), first)
        self.assertEqual(PortalBooking.objects.get().origin_visit, self.v)
        send(self.other, 409, action="book", scheduled_at=slots[0])
        send(self.other, 404, action="cancel", visit=first["id"])
        send(self.other, action="book", scheduled_at=slots[1])
        send(self.patient, 409, action="reschedule", visit=first["id"], scheduled_at=slots[1])
        self.assertEqual(datetime.fromisoformat(self.chart()["visits"][0]["at"]), datetime.fromisoformat(slots[0]))
        send(self.patient, action="reschedule", visit=first["id"], scheduled_at=slots[2])
        send(self.patient, action="cancel", visit=first["id"])
        self.assertIn(slots[2], self.chart()["doctors"][0]["slots"])

    def test_released_results_owned_and_rechecked(self):
        from .models import LabOrder
        lab = LabOrder.objects.create(visit=self.v, name="Synthetic result", request_id=uuid.uuid4(),
                                      ordered_by=self.doc, result="PRIVATE")
        url = f"/api/v1/chart/files/summary/{lab.pk}/"
        self.assertEqual(self.patient.get(url).status_code, 404)
        self.assertNotIn("PRIVATE", str(self.chart()))
        lab.released_at = timezone.now()
        lab.save()
        self.assertEqual(self.patient.get(url).status_code, 200)
        self.assertEqual(self.other.get(url).status_code, 404)
        self.assertFalse(self.chart(self.other)["reports"])
        self.assertEqual(self.chart()["reports"][0]["result"], lab.result)
        lab.released_at = None
        lab.save()
        self.assertEqual(self.patient.get(url).status_code, 404)

    def test_reception_request_scope_and_retry(self):
        from .models import Enquiry
        url = "/api/v1/chart/callback/"
        data = {"message": "Synthetic callback", "doctor": self.doc.pk, "patient": self.b.pk}
        for _ in range(2):
            self.assertEqual(self.patient.post(url, data, format="json").status_code, 200)
        row = Enquiry.objects.get()
        self.assertEqual(row.patient_id, self.a.pk)
        self.assertFalse(self.chart(self.other)["requests"])
        row.notes = row.outcome = "INTERNAL"
        row.completed_at = timezone.now()
        row.save()
        self.assertTrue(self.chart()["requests"][0]["closed"])
        self.assertNotIn("INTERNAL", str(self.chart()))

    def test_import_reconciliation(self):
        def stage():
            r = self.client.post(self.base+"archive-intake/", dict(source="Synthetic", external_id="A01",
                day="2020-01-01", category="Imaging", file=SimpleUploadedFile("sample.pdf", b"%PDF-1.4\n%%EOF")))
            self.assertEqual(r.status_code, 200)
            return r.json()
        first = stage()
        self.assertEqual(first, stage())
        match = dict(intake=first[0]["id"], visit=self.v.pk, patient=self.b.pk, verified=True)
        self.staff("archive-intake/", match, 404)
        self.assertFalse(ChartEntry.objects.exists())
        self.staff("archive-intake/", dict(match, patient=self.a.pk))
        self.assertFalse(stage())
        self.assertEqual(ChartEntry.objects.get().visit, self.v)
        self.assertFalse(self.chart()["entries"])


class ReservationRaceTests(TransactionTestCase):
    def test_patient_and_staff_share_doctor_lock_and_bed_lock(self):
        org = Organization.objects.create(name="Synthetic Race")
        f = Facility.objects.create(organization=org, name="Branch")
        base = f"/api/v1/organizations/{org.pk}/facilities/{f.pk}/"
        unit = Department.objects.create(facility=f, name="Synthetic")
        users = get_user_model().objects
        doc = users.create_user(username="race-doc")
        desk = users.create_user(username="race-staff")
        assignment = grant_role(user=doc, facility=f, role="doctor")
        grant_role(user=desk, facility=f, role="reception")
        grant_role(user=desk, facility=f, role="inpatient")
        rule = ClinicHours.objects.create(assignment=assignment, department=unit, minutes=20, location="Test",
                                          weekly=["09:00-12:00"]*7)
        patients = [Patient.objects.create(facility=f, name="Synthetic"+i, birth_date="1990-01-01") for i in "AB"]
        user = users.create_user(username="race-patient")
        PortalAccess.objects.create(account=PatientPortalAccount.objects.create(user=user, patient=patients[0]))
        slot = openings(rule)[0].isoformat()

        def race(a, b):
            start = Barrier(2)
            def run(args):
                try:
                    actor, path, data = args
                    client = APIClient()
                    client.force_login(actor)
                    start.wait(timeout=10)
                    return client.post(path, data, format="json").status_code
                finally:
                    connections.close_all()
            with ThreadPoolExecutor(max_workers=2) as pool:
                return sorted(pool.map(run, [a, b]))

        results = race((user, "/api/v1/chart/booking/", dict(action="book", key=str(uuid.uuid4()),
                                                            doctor=doc.pk, scheduled_at=slot)),
                       (desk, base+"appointments/", dict(patient=patients[1].pk, department=unit.pk,
                                                        doctor=doc.pk, scheduled_at=slot)))
        self.assertIn(results, [[200, 409], [201, 409]])
        self.assertEqual(Visit.objects.count(), 1)
        bed = Bed.objects.create(facility=f, ward="Test", label="A")
        visits = [Visit.objects.create(patient=p, doctor=doc, department=unit, status="waiting",
                                       scheduled_at=timezone.now()) for p in patients]
        self.assertEqual(race(*[(desk, base+"inpatient/admissions/", dict(visit=v.pk, bed=bed.pk))
                                for v in visits]), [201, 409])
        self.assertEqual(Admission.objects.count(), 1)
