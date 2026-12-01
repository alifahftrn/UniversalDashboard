
from unittest import skipUnless

from django.db import connection
from django.test import TestCase


@skipUnless(
    connection.vendor == "postgresql",
    "Analytical schema tests require PostgreSQL.",
)
class AnalyticalSchemaTests(TestCase):

    def test_required_schemas_exist(self):
        expected_schemas = {
            "app",
            "raw",
            "staging",
            "validated",
            "quarantine",
            "mart",
        }

        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT nspname FROM pg_namespace"
            )

            existing_schemas = {
                row[0]
                for row in cursor.fetchall()
            }

        self.assertTrue(
            expected_schemas.issubset(existing_schemas),
            expected_schemas - existing_schemas,
        )

    def test_default_schema_remains_app(self):
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_schema()")
            current_schema = cursor.fetchone()[0]

        self.assertEqual(
            current_schema,
            "app",
        )
