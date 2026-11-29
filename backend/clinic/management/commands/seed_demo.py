import getpass
import sys

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from clinic.access import grant_role
from clinic.models import Department, Facility, Organization, RoleAssignment


class Command(BaseCommand):
    help = "Create a synthetic organization, two facilities and a local demo staff account."

    def add_arguments(self, parser):
        parser.add_argument("--password-stdin", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        users = get_user_model()
        username = "synthetic-demo"
        if users.objects.filter(username=username).exists():
            raise CommandError("The synthetic demo account already exists. Use changepassword to reset it.")
        if options["password_stdin"]:
            password = sys.stdin.readline().rstrip("\r\n")
        else:
            password = getpass.getpass("Choose a password for synthetic-demo: ")
        try:
            validate_password(password, users(username=username))
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from error
        organization, _ = Organization.objects.get_or_create(name="Synthetic Demo Hospital")
        main, _ = Facility.objects.get_or_create(organization=organization, name="Demo Main Facility")
        Facility.objects.get_or_create(organization=organization, name="Demo Satellite Facility")
        Department.objects.get_or_create(facility=main, name="General Medicine")
        user = users.objects.create_user(username=username, password=password)
        for role in (RoleAssignment.Role.ADMIN, RoleAssignment.Role.RECEPTION):
            grant_role(user=user, facility=main, role=role)
        self.stdout.write(self.style.SUCCESS("Created synthetic-demo with access to Demo Main Facility."))
