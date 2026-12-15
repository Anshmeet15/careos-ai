from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import Sum
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .management.commands.seed_live_demo import SEED_EVENT
from .models import (
    Admission, AuditEvent, Bed, Bill, Campaign, Department, Facility, LabOrder, Medicine,
    Organization, Patient, PatientPortalAccount, PortalAccess, Prescription, RoleAssignment, Visit,
)


@override_settings(DEMO_OTP=True)
class SeedLiveDemoTests(TestCase):
    def setUp(self):
        org = Organization.objects.create(name="Synthetic Demo Hospital")
        self.facility = Facility.objects.create(organization=org, name="Demo Main Facility")
        self.enterContext(self.settings(PATIENT_PORTAL_FACILITY_ID=self.facility.pk))

    def seed(self, **options):
        args = {"facility_id": self.facility.pk, "patients": 7, "doctors": 2, "seed": 7}
        call_command("seed_live_demo", **(args | options), stdout=StringIO())

    def test_import_links_patient_records_and_is_repeatable(self):
        user = get_user_model().objects.create_user(username="synthetic-patient")
        patient = Patient.objects.create(facility=self.facility, name="Synthetic Portal Preview", birth_date="1990-01-01")
        PortalAccess.objects.create(account=PatientPortalAccount.objects.create(user=user, patient=patient))
        staff = get_user_model().objects.create_user(username="synthetic-demo")
        RoleAssignment.objects.create(user=staff, facility=self.facility, role=RoleAssignment.Role.RECEPTION)

        self.seed()
        marker = AuditEvent.objects.get(facility=self.facility, action=SEED_EVENT)
        self.assertEqual(Patient.objects.filter(facility=self.facility).count(), 8)
        self.assertEqual(Visit.objects.filter(patient__facility=self.facility).count(), marker.details["visits"])
        self.assertEqual(Bed.objects.filter(facility=self.facility).count(), 32)
        self.assertEqual(Admission.objects.filter(bed__facility=self.facility, discharged_at__isnull=True).count(), 4)
        self.assertEqual(list(staff.roleassignment_set.values_list("role", flat=True)), [RoleAssignment.Role.RECEPTION])
        self.assertTrue(all(not account.has_usable_password() for account in
                            get_user_model().objects.filter(username__startswith="synthetic-live-")))
        self.assertFalse(Campaign.objects.filter(facility=self.facility, executed_at__isnull=True).exists())
        for medicine in Medicine.objects.filter(facility=self.facility):
            self.assertEqual(medicine.stock, medicine.medicinebatch_set.aggregate(total=Sum("stock"))["total"])

        portal = APIClient()
        portal.force_login(user)
        chart = portal.get("/api/v1/chart/")
        self.assertEqual(chart.status_code, 200)
        self.assertEqual(len(chart.json()["visits"]), 2)
        self.assertEqual(len(chart.json()["reports"]), 1)
        self.assertEqual(len(chart.json()["bills"]), 1)
        self.assertGreater(len(chart.json()["medicines"]), 0)
        self.assertTrue(LabOrder.objects.filter(visit__patient=patient, version=1, released_at__isnull=False).exists())
        self.assertTrue(Prescription.objects.filter(visit__patient=patient, visit__note__signed_at__isnull=False).exists())

        self.seed()
        self.assertEqual(Patient.objects.filter(facility=self.facility).count(), 8)
        self.assertEqual(Bill.objects.filter(visit__patient__facility=self.facility).count(), marker.details["bills"])

    def test_seed_rejects_wrong_facility_and_rolls_back_on_failure(self):
        other = Facility.objects.create(organization=self.facility.organization, name="Demo Satellite Facility")
        with self.assertRaises(CommandError):
            self.seed(facility_id=other.pk)
        with self.settings(DEMO_OTP=False), self.assertRaises(CommandError):
            self.seed()
        with patch("clinic.management.commands.seed_live_demo.Command.seed_engagement", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.seed()
        self.assertFalse(Department.objects.filter(facility=self.facility).exists())
        self.assertFalse(Patient.objects.filter(facility=self.facility).exists())
        self.assertFalse(get_user_model().objects.filter(username__startswith="synthetic-live-").exists())
        self.assertFalse(AuditEvent.objects.filter(facility=self.facility, action=SEED_EVENT).exists())
