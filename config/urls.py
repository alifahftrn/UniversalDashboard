from django.contrib import admin
from django.urls import include, path

from apps.connections.views import connections_page, explorer_page
from apps.extraction.views import data_sources_page, job_status


admin.site.site_header = "Universal Dashboard Studio"
admin.site.site_title = "UDS Administration"
admin.site.index_title = "Administration Workspace"


urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path("connections/", connections_page, name="database-connections-ui"),
    path("explorer/", explorer_page, name="database-explorer-ui"),
    path("data-sources/", data_sources_page, name="data-sources-ui"),
    path("api/v1/connections/", include("apps.connections.urls")),
    path("api/v1/extractions/", include("apps.extraction.urls")),
    path("api/v1/jobs/<uuid:run_id>/", job_status, name="api-job-status"),
    path("", include("apps.core.urls")),
]

handler403 = "apps.core.views.permission_denied_view"
