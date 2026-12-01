
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.urls import path

from .models import User


class ReadOnlyPermissions:

    actions = None

    def has_module_permission(self, request):
        return self.has_view_permission(request)

    def has_view_permission(self, request, obj=None):
        return (
            request.user.is_active
            and request.user.is_staff
            and request.user.is_superuser
        )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(User)
class CustomUserAdmin(
    ReadOnlyPermissions,
    admin.ModelAdmin,
):

    list_display = (
        "username",
        "email",
        "is_active",
        "is_staff",
        "is_superuser",
        "date_joined",
    )

    list_filter = (
        "is_active",
        "is_staff",
        "is_superuser",
    )

    search_fields = (
        "username",
        "email",
        "first_name",
        "last_name",
    )

    ordering = ("username",)

    fields = (
        "username",
        "first_name",
        "last_name",
        "email",
        "is_active",
        "is_staff",
        "is_superuser",
        "groups",
        "last_login",
        "date_joined",
        "session_version",
    )

    readonly_fields = fields

    def get_urls(self):
        custom_urls = [
            path(
                "<path:object_id>/password/",
                self.admin_site.admin_view(
                    self.deny_password_change
                ),
            ),
        ]

        return custom_urls + super().get_urls()

    def deny_password_change(self, request, object_id):
        raise PermissionDenied(
            "Administrative password changes are disabled."
        )


admin.site.unregister(Group)


@admin.register(Group)
class ReadOnlyGroupAdmin(
    ReadOnlyPermissions,
    GroupAdmin,
):

    fields = (
        "name",
        "permissions",
    )

    readonly_fields = fields
