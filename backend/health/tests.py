from unittest.mock import patch

from django.db import OperationalError, connection
from django.test import SimpleTestCase, TestCase
from django.urls import reverse


class HealthTests(SimpleTestCase):
    def test_health_works_without_database_access(self):
        response = self.client.get(reverse("health"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_readiness_reports_database_failure_without_details(self):
        with patch("health.views.connection") as database:
            database.cursor.side_effect = OperationalError("internal detail")
            response = self.client.get(reverse("readiness"))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable", "database": "unavailable"})
        self.assertIn("no-store", response.headers["Cache-Control"])


class DatabaseReadinessTests(TestCase):
    def test_readiness_queries_postgresql(self):
        self.assertEqual(connection.vendor, "postgresql")

        response = self.client.get(reverse("readiness"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ready", "database": "ok"})
        self.assertIn("no-store", response.headers["Cache-Control"])
