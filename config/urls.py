from django.contrib import admin
from django.urls import include, path

from apps.connections.views import connections_page, explorer_page


admin.site.site_header = "Universal Dashboard Studio"
admin.site.site_title = "UDS Administration"
admin.site.index_title = "Administration Workspace"


urlpatterns = [
    path("admin/", admin.site.urls),
    path("connections/", connections_page, name="database-connections-ui"),
    path("explorer/", explorer_page, name="database-explorer-ui"),
    path("api/v1/connections/", include("apps.connections.urls")),
    path("", include("apps.core.urls")),
]