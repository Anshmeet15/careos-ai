from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from clinic.access import grant_role
from clinic.models import ClinicHours, Department, DoctorProfile, Facility, RoleAssignment

PORTRAITS = Path(__file__).resolve().parents[2] / "demo_portraits"
PROFILES = (
    ("Dr. Mira Venkataram", "Cardiology", "Preventive cardiology", "MD", 15),
    ("Dr. Nikhil Varadan", "Cardiology", "Interventional cardiology", "MD, DM", 24),
    ("Dr. Tessa Reedwell", "Critical Care", "Medical intensive care", "MD", 18),
    ("Dr. Ethan Linwood", "Radiology", "Diagnostic imaging", "MD", 12),
    ("Dr. Lila Whitcombe", "Dermatology", "Medical dermatology", "MD", 27),
    ("Dr. Omar Haddarin", "Cardiology", "Heart rhythm care", "MD", 19),
    ("Dr. Kavya Nanduri", "Endocrinology", "Diabetes and metabolism", "MD, DM", 21),
    ("Dr. Marcus Adewell", "Emergency Medicine", "Acute care", "MD", 9),
    ("Dr. Naomi Sunvale", "Pediatrics", "General pediatrics", "MD", 8),
    ("Dr. Julian Riveros", "Cardiology", "Cardiac imaging", "MD", 25),
)


class Command(BaseCommand):
    help = "Add ten fictional doctor profiles and portraits to the synthetic demo facility."

    def add_arguments(self, parser):
        parser.add_argument(
            "--clinic-hours", action="store_true",
            help="Add specialty departments and example OPD schedules where missing.",
        )

    def handle(self, *args, **options):
        facility = Facility.objects.filter(
            organization__name="Synthetic Demo Hospital", name="Demo Main Facility",
        ).first()
        if facility is None:
            raise CommandError("Run seed_demo first to create the synthetic facility.")

        files = [PORTRAITS / f"doctor-{index:02}.jpg" for index in range(1, len(PROFILES) + 1)]
        if any(not file.is_file() for file in files):
            raise CommandError("The bundled demo portrait files are missing.")
        users = get_user_model()
        written = []
        created = 0
        scheduled = 0
        try:
            with transaction.atomic():
                Facility.objects.select_for_update(no_key=True).get(pk=facility.pk)
                for index, ((name, specialty, sub, credentials, years), file) in enumerate(zip(PROFILES, files), 1):
                    username = f"synthetic-directory-doctor-{index:02}"
                    previous = users.objects.filter(username=username).first()
                    if previous:
                        profile = DoctorProfile.objects.filter(
                            assignment__facility=facility, assignment__user=previous, demo=True,
                        ).first()
                        if not profile:
                            raise CommandError(f"Username already in use: {username}")
                    else:
                        user = users.objects.create_user(username=username)
                        assignment = grant_role(user=user, facility=facility, role=RoleAssignment.Role.DOCTOR)
                        path = default_storage.save(f"doctor-portraits/demo/{file.name}", ContentFile(file.read_bytes()))
                        written.append(path)
                        profile = DoctorProfile.objects.create(
                            assignment=assignment, display_name=name, specialty=specialty, subspecialty=sub,
                            credentials=credentials, experience_years=years, photo=path, demo=True,
                            bio=f"Fictional CareOS demo profile for the {specialty.lower()} directory.",
                        )
                        created += 1
                    if options["clinic_hours"] and not ClinicHours.objects.filter(assignment=profile.assignment).exists():
                        department, _ = Department.objects.get_or_create(facility=facility, name=specialty)
                        ClinicHours.objects.create(
                            assignment=profile.assignment, department=department, location="OPD",
                            minutes=20, weekly=["09:00-12:00 14:00-17:00"] * 5 + ["09:00-12:00", ""],
                        )
                        scheduled += 1
        except Exception:
            for path in written:
                default_storage.delete(path)
            raise
        self.stdout.write(self.style.SUCCESS(f"Added {created} fictional doctor profiles."))
        if options["clinic_hours"]:
            self.stdout.write(self.style.SUCCESS(f"Added {scheduled} example OPD schedules."))
