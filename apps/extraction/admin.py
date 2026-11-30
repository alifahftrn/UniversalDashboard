from django.contrib import admin

from .models import ExtractionJob, ExtractionRun, FileUploadSource


class ExtractionRunInline(admin.TabularInline):
    model = ExtractionRun
    extra = 0
    readonly_fields = (
        "id",
        "status",
        "rows_extracted",
        "error_message",
        "started_at",
        "finished_at",
        "triggered_by",
    )
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(FileUploadSource)
class FileUploadSourceAdmin(admin.ModelAdmin):
    list_display = ("name", "file_type", "original_filename", "file_size_bytes", "owner", "created_at")
    list_filter = ("file_type",)
    search_fields = ("name", "original_filename", "owner__username")
    readonly_fields = ("id", "created_at")


@admin.register(ExtractionJob)
class ExtractionJobAdmin(admin.ModelAdmin):
    list_display = ("name", "source_type", "mode", "target_table", "owner", "is_active", "created_at")
    list_filter = ("source_type", "mode", "is_active")
    search_fields = ("name", "target_table", "source_table", "owner__username")
    readonly_fields = ("id", "created_at", "updated_at")
    inlines = [ExtractionRunInline]


@admin.register(ExtractionRun)
class ExtractionRunAdmin(admin.ModelAdmin):
    list_display = ("job", "status", "rows_extracted", "started_at", "finished_at", "triggered_by")
    list_filter = ("status",)
    search_fields = ("job__name",)
    readonly_fields = (
        "id",
        "job",
        "status",
        "triggered_by",
        "rows_extracted",
        "error_message",
        "started_at",
        "finished_at",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
