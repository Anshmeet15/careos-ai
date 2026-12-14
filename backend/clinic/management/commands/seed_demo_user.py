from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from clinic.demo_otp import SAMPLE_EMAIL, SAMPLE_PHONE, create_demo, demo_facility, lookup
from clinic.models import Facility, Patient, PatientPortalAccount


class Command(BaseCommand):
    help = "Create an isolated synthetic OTP patient for the local demonstration."

    @transaction.atomic
    def handle(self, *args, **options):
        facility = demo_facility()
        if not facility:
            raise CommandError("Enable the local demo and configure the synthetic main facility first.")
        Facility.objects.select_for_update().get(pk=facility.pk)
        if lookup(facility, SAMPLE_PHONE):
            return
        if (Patient.objects.filter(facility=facility, phone=SAMPLE_PHONE).exists()
                or PatientPortalAccount.objects.filter(patient__facility=facility, user__email__iexact=SAMPLE_EMAIL).exists()):
            raise CommandError("Sample contact already in use.")
        create_demo(facility, "Synthetic Portal Demo", "1995-01-01", SAMPLE_PHONE, SAMPLE_EMAIL)
        self.stdout.write("Created synthetic portal demo.")
