from django.contrib import admin

from .models import Connection, ConnectionLog


class ConnectionLogInline(admin.TabularInline):
    model = ConnectionLog
    extra = 0
    readonly_fields = ("status", "latency_ms", "message", "tested_at", "tested_by")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Connection)
class ConnectionAdmin(admin.ModelAdmin):
    list_display = ("name", "engine", "host", "port", "database", "owner", "is_active", "created_at")
    list_filter = ("engine", "is_active")
    search_fields = ("name", "host", "database", "owner__username")
    readonly_fields = ("id", "created_at", "updated_at")
    inlines = [ConnectionLogInline]

    fieldsets = (
        (None, {
            "fields": ("id", "owner", "name", "engine", "is_active"),
        }),
        ("Connection Details", {
            "fields": ("host", "port", "database", "username"),
        }),
        ("Advanced", {
            "fields": ("options",),
            "classes": ("collapse",),
        }),
        ("Timestamps", {
            "fields": ("created_at", "updated_at"),
            "classes": ("collapse",),
        }),
    )

    def get_exclude(self, request, obj=None):
        # Sembunyikan password_encrypted dari form admin — jangan pernah tampilkan.
        return ["password_encrypted"]


@admin.register(ConnectionLog)
class ConnectionLogAdmin(admin.ModelAdmin):
    list_display = ("connection", "status", "latency_ms", "tested_at", "tested_by")
    list_filter = ("status",)
    search_fields = ("connection__name",)
    readonly_fields = ("id", "connection", "status", "latency_ms", "message", "tested_at", "tested_by")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
