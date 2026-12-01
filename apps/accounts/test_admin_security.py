
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.db.models import Q
from django.test import TestCase
from django.urls import reverse

from apps.core.models import AuditLog


User = get_user_model()


class AdminSecurityTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.superuser = User.objects.create_superuser(
            username="security_superuser",
            password="Violet!Cedar92#Orbit",
        )

        cls.staff = User.objects.create_user(
            username="security_staff",
            is_staff=True,
        )

        cls.target = User.objects.create_user(
            username="security_editor",
            password="Quartz!Maple83#River",
        )

        cls.editor_group, _ = Group.objects.get_or_create(
            name="Editor"
        )

        cls.target.groups.add(cls.editor_group)

        permissions = Permission.objects.filter(
            Q(
                content_type__app_label="accounts",
                content_type__model="user",
            )
            | Q(
                content_type__app_label="auth",
                content_type__model="group",
            )
        )

        cls.staff.user_permissions.set(permissions)

    def setUp(self):
        self.client.force_login(self.superuser)

        self.user_list_url = reverse(
            "admin:accounts_user_changelist"
        )

        self.user_add_url = reverse(
            "admin:accounts_user_add"
        )

        self.user_change_url = reverse(
            "admin:accounts_user_change",
            args=[self.target.pk],
        )

        self.user_delete_url = reverse(
            "admin:accounts_user_delete",
            args=[self.target.pk],
        )

        self.group_list_url = reverse(
            "admin:auth_group_changelist"
        )

        self.group_add_url = reverse(
            "admin:auth_group_add"
        )

        self.group_change_url = reverse(
            "admin:auth_group_change",
            args=[self.editor_group.pk],
        )

        self.group_delete_url = reverse(
            "admin:auth_group_delete",
            args=[self.editor_group.pk],
        )

    def test_superuser_can_view_users_and_groups(self):
        for url in (
            self.user_list_url,
            self.user_change_url,
            self.group_list_url,
            self.group_change_url,
        ):
            with self.subTest(url=url):
                response = self.client.get(url)

                self.assertEqual(
                    response.status_code,
                    200,
                )

    def test_password_hash_not_displayed(self):
        response = self.client.get(
            self.user_change_url
        )

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertNotContains(
            response,
            self.target.password,
        )

    def test_user_creation_and_deletion_denied(self):
        for url in (
            self.user_add_url,
            self.user_delete_url,
        ):
            with self.subTest(url=url):
                self.assertEqual(
                    self.client.get(url).status_code,
                    403,
                )

                self.assertEqual(
                    self.client.post(
                        url,
                        {"post": "yes"},
                    ).status_code,
                    403,
                )

        self.assertTrue(
            User.objects.filter(
                pk=self.target.pk
            ).exists()
        )

    def test_user_modification_denied(self):
        original_hash = self.target.password
        original_version = self.target.session_version

        response = self.client.post(
            self.user_change_url,
            {
                "username": "modified_user",
                "is_staff": "on",
                "is_superuser": "on",
                "is_active": "",
            },
        )

        self.assertEqual(
            response.status_code,
            403,
        )

        self.target.refresh_from_db()

        self.assertEqual(
            self.target.username,
            "security_editor",
        )

        self.assertTrue(self.target.is_active)
        self.assertFalse(self.target.is_staff)
        self.assertFalse(self.target.is_superuser)

        self.assertEqual(
            self.target.password,
            original_hash,
        )

        self.assertEqual(
            self.target.session_version,
            original_version,
        )

        self.assertFalse(
            AuditLog.objects.exists()
        )

    def test_direct_password_reset_unavailable(self):
        original_hash = self.target.password

        password_url = (
            self.user_change_url.removesuffix("change/")
            + "password/"
        )

        response = self.client.get(password_url)

        self.assertEqual(
            response.status_code,
            403,
        )

        response = self.client.post(
            password_url,
            {
                "password1": "Changed!Password92",
                "password2": "Changed!Password92",
            },
        )

        self.assertEqual(
            response.status_code,
            403,
        )

        self.target.refresh_from_db()

        self.assertEqual(
            self.target.password,
            original_hash,
        )

        self.assertFalse(
            AuditLog.objects.exists()
        )

    def test_group_modification_denied(self):
        response = self.client.post(
            self.group_change_url,
            {"name": "ModifiedRole"},
        )

        self.assertEqual(
            response.status_code,
            403,
        )

        for url in (
            self.group_add_url,
            self.group_delete_url,
        ):
            with self.subTest(url=url):
                self.assertEqual(
                    self.client.get(url).status_code,
                    403,
                )

                self.assertEqual(
                    self.client.post(
                        url,
                        {"post": "yes"},
                    ).status_code,
                    403,
                )

        self.editor_group.refresh_from_db()

        self.assertEqual(
            self.editor_group.name,
            "Editor",
        )

    def test_non_superuser_staff_access_denied(self):
        self.client.force_login(self.staff)

        for url in (
            self.user_list_url,
            self.user_change_url,
            self.user_add_url,
            self.user_delete_url,
            self.group_list_url,
            self.group_change_url,
            self.group_add_url,
            self.group_delete_url,
        ):
            with self.subTest(url=url):
                self.assertEqual(
                    self.client.get(url).status_code,
                    403,
                )

                self.assertEqual(
                    self.client.post(url).status_code,
                    403,
                )
