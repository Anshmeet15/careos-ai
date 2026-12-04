from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from clinic.communications import lock, simulate_campaign
from clinic.models import Campaign, RoleAssignment


class Command(BaseCommand):
    help = "Run up to 20 due campaign simulations for a facility without contacting external services."

    def add_arguments(self, parser):
        parser.add_argument("--facility", type=int, required=True)
        parser.add_argument("--actor", required=True, help="Username of an active facility administrator.")

    def handle(self, *args, **options):
        assignment = RoleAssignment.objects.filter(
            facility_id=options["facility"], user__username=options["actor"],
            user__is_active=True, role=RoleAssignment.Role.ADMIN,
        ).select_related("facility", "user").first()
        if not assignment:
            raise CommandError("Choose an active administrator at this facility.")
        facility = assignment.facility
        due = Campaign.objects.filter(facility=facility, scheduled_at__lte=timezone.now(), executed_at__isnull=True)
        keys = list(due.order_by("scheduled_at", "pk").values_list("pk", flat=True)[:20])
        count = 0
        for key in keys:
            with transaction.atomic():
                lock(facility)
                row = due.select_for_update().filter(pk=key).first()
                if row:
                    simulate_campaign(facility, row, assignment.user)
                    count += 1
        self.stdout.write(f"Simulated {count} due campaigns.")
