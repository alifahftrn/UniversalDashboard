import json
import uuid
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.connections.models import Connection, ConnectionLog
from apps.connections.services import decrypt_password
from apps.connections.services.adapters.base import ColumnInfo, TestConnectionResult
from apps.connections.services.adapters.exceptions import ConnectionTestError, SchemaFetchError

User = get_user_model()


class ConnectionCrudApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="leni", password="secret")
        self.other_user = User.objects.create_user(username="other", password="secret")
        self.list_url = reverse("connections:list-create")

    def test_unauthenticated_returns_401_json(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 401)
        body = response.json()
        self.assertEqual(body["error"]["code"], "UNAUTHORIZED")
        self.assertIn("request_id", body["error"])

    def test_create_list_get_patch_delete_connection(self):
        self.client.force_login(self.user)

        payload = {
            "name": "Local PG",
            "engine": "postgresql",
            "host": "localhost",
            "port": 5432,
            "database": "source_db",
            "username": "readonly_user",
            "password": "my_pg_password",
        }
        create_res = self.client.post(
            self.list_url,
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(create_res.status_code, 201)
        data = create_res.json()["data"]
        self.assertEqual(data["name"], "Local PG")
        self.assertNotIn("password", data)
        self.assertNotIn("password_encrypted", data)

        conn_id = data["id"]
        conn = Connection.objects.get(id=conn_id)
        self.assertEqual(decrypt_password(conn.password_encrypted), "my_pg_password")

        # List
        list_res = self.client.get(self.list_url)
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(len(list_res.json()["data"]), 1)

        # Detail
        detail_url = reverse("connections:detail", args=[uuid.UUID(conn_id)])
        get_res = self.client.get(detail_url)
        self.assertEqual(get_res.status_code, 200)

        # Patch
        patch_res = self.client.patch(
            detail_url,
            data=json.dumps({"name": "Renamed PG", "port": 5433}),
            content_type="application/json",
        )
        self.assertEqual(patch_res.status_code, 200)
        self.assertEqual(patch_res.json()["data"]["name"], "Renamed PG")
        self.assertEqual(patch_res.json()["data"]["port"], 5433)

        # Delete (soft-delete)
        del_res = self.client.delete(detail_url)
        self.assertEqual(del_res.status_code, 200)
        self.assertTrue(del_res.json()["data"]["deleted"])
        conn.refresh_from_db()
        self.assertFalse(conn.is_active)

    def test_ownership_isolation(self):
        self.client.force_login(self.user)
        create_res = self.client.post(
            self.list_url,
            data=json.dumps({
                "name": "Private DB",
                "engine": "postgresql",
                "host": "localhost",
                "port": 5432,
                "database": "db1",
                "username": "u1",
                "password": "p1",
            }),
            content_type="application/json",
        )
        conn_id = create_res.json()["data"]["id"]
        detail_url = reverse("connections:detail", args=[uuid.UUID(conn_id)])

        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(detail_url).status_code, 404)
        self.assertEqual(self.client.delete(detail_url).status_code, 404)

    def test_connection_test_success_and_failure_logs(self):
        self.client.force_login(self.user)
        create_res = self.client.post(
            self.list_url,
            data=json.dumps({
                "name": "Test PG",
                "engine": "postgresql",
                "host": "localhost",
                "port": 5432,
                "database": "db1",
                "username": "u1",
                "password": "p1",
            }),
            content_type="application/json",
        )
        conn_id = create_res.json()["data"]["id"]
        test_url = reverse("connections:test", args=[uuid.UUID(conn_id)])

        # 1. Simulasi sukses
        mock_adapter = MagicMock()
        mock_adapter.test_connection.return_value = TestConnectionResult(
            success=True,
            latency_ms=15,
            message="Koneksi berhasil (15 ms).",
        )
        with patch(
            "apps.connections.services.connection_service.get_connection_adapter",
            return_value=mock_adapter,
        ):
            res_ok = self.client.post(test_url)

        self.assertEqual(res_ok.status_code, 200)
        body_ok = res_ok.json()["data"]
        self.assertTrue(body_ok["success"])
        self.assertEqual(body_ok["status"], "success")
        self.assertEqual(body_ok["latency_ms"], 15)

        # 2. Simulasi gagal
        mock_adapter.test_connection.side_effect = ConnectionTestError("Timeout")
        with patch(
            "apps.connections.services.connection_service.get_connection_adapter",
            return_value=mock_adapter,
        ):
            res_fail = self.client.post(test_url)

        self.assertEqual(res_fail.status_code, 200)
        body_fail = res_fail.json()["data"]
        self.assertFalse(body_fail["success"])
        self.assertEqual(body_fail["status"], "failed")
        self.assertIsNone(body_fail["latency_ms"])
        self.assertEqual(body_fail["message"], "Timeout")

        logs = ConnectionLog.objects.filter(connection_id=conn_id)
        self.assertEqual(logs.count(), 2)

        # 3. Ownership check
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.post(test_url).status_code, 404)


class ConnectionUiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="leni_ui", password="secret")

    def test_connections_page_requires_login(self):
        res = self.client.get("/connections/")
        self.assertEqual(res.status_code, 302)
        self.assertIn("/admin/login/", res["Location"])

    def test_connections_page_renders_when_authenticated(self):
        self.client.force_login(self.user)
        res = self.client.get("/connections/")
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Database Connections")
        self.assertContains(res, "+ Add Connection")

    def test_explorer_page_requires_login(self):
        res = self.client.get("/explorer/")
        self.assertEqual(res.status_code, 302)
        self.assertIn("/admin/login/", res["Location"])

    def test_explorer_page_renders_when_authenticated(self):
        self.client.force_login(self.user)
        res = self.client.get("/explorer/")
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Database Explorer")
        self.assertContains(res, "Select Connection")


class ExplorerApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="leni_exp", password="secret")
        self.other_user = User.objects.create_user(username="other_exp", password="secret")
        self.client.force_login(self.user)
        res = self.client.post(
            reverse("connections:list-create"),
            data=json.dumps({
                "name": "Explorer PG",
                "engine": "postgresql",
                "host": "localhost",
                "port": 5432,
                "database": "db_exp",
                "username": "u1",
                "password": "p1",
            }),
            content_type="application/json",
        )
        self.conn_id = uuid.UUID(res.json()["data"]["id"])

    def test_schemas_tables_columns_api(self):
        mock_adapter = MagicMock()
        mock_adapter.get_schemas.return_value = ["public", "sales"]
        mock_adapter.get_tables.return_value = ["orders", "customers"]
        mock_adapter.get_columns.return_value = [
            ColumnInfo("id", "integer", False),
            ColumnInfo("total", "numeric", True),
        ]

        with patch("apps.connections.views.get_connection_adapter", return_value=mock_adapter):
            s_res = self.client.get(reverse("connections:schemas", args=[self.conn_id]))
            self.assertEqual(s_res.status_code, 200)
            self.assertEqual(s_res.json()["data"]["schemas"], ["public", "sales"])

            t_res = self.client.get(reverse("connections:tables", args=[self.conn_id, "sales"]))
            self.assertEqual(t_res.status_code, 200)
            self.assertEqual(t_res.json()["data"]["tables"], ["orders", "customers"])

            c_res = self.client.get(
                reverse("connections:columns", args=[self.conn_id, "sales", "orders"])
            )
            self.assertEqual(c_res.status_code, 200)
            self.assertEqual(
                c_res.json()["data"]["columns"],
                [
                    {"name": "id", "data_type": "integer", "nullable": False},
                    {"name": "total", "data_type": "numeric", "nullable": True},
                ],
            )

    def test_schema_fetch_error_returns_502(self):
        mock_adapter = MagicMock()
        mock_adapter.get_schemas.side_effect = SchemaFetchError("Connection refused")
        with patch("apps.connections.views.get_connection_adapter", return_value=mock_adapter):
            res = self.client.get(reverse("connections:schemas", args=[self.conn_id]))
        self.assertEqual(res.status_code, 502)
        self.assertEqual(res.json()["error"]["code"], "SCHEMA_FETCH_ERROR")

    def test_explorer_ownership_isolation(self):
        self.client.force_login(self.other_user)
        res = self.client.get(reverse("connections:schemas", args=[self.conn_id]))
        self.assertEqual(res.status_code, 404)
