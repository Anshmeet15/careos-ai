import time

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from clinic.smart_notifications import run_due


class Command(BaseCommand):
    help = "Recalculate OPD alerts and process due patient notifications."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true")
        parser.add_argument("--interval", type=int, default=30)

    def handle(self, *args, **options):
        if options["interval"] < 5:
            raise CommandError("Use an interval of at least five seconds.")
        while True:
            close_old_connections()
            count = run_due()
            if count or not options["watch"]:
                self.stdout.write(f"Processed {count} notification attempts.")
            if not options["watch"]:
                break
            time.sleep(options["interval"])
