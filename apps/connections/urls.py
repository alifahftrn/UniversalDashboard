from django.urls import path

from . import views

app_name = "connections"

urlpatterns = [
    path("", views.connection_list_create, name="list-create"),
    path("<uuid:connection_id>/", views.connection_detail, name="detail"),
    path("<uuid:connection_id>/test/", views.connection_test, name="test"),
    path("<uuid:connection_id>/schemas/", views.connection_schemas, name="schemas"),
    path(
        "<uuid:connection_id>/schemas/<str:schema_name>/tables/",
        views.connection_tables,
        name="tables",
    ),
    path(
        "<uuid:connection_id>/schemas/<str:schema_name>/tables/<str:table_name>/columns/",
        views.connection_columns,
        name="columns",
    ),
]
