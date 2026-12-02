
from django.urls import path
from . import views


app_name = "visualizations"

urlpatterns = [
    path("", views.visualization_list, name="list"),
    path("create/", views.visualization_create, name="create"),
    path(
        "<int:visualization_id>/edit/",
        views.visualization_edit,
        name="edit",
    ),
    path(
        "<int:visualization_id>/delete/",
        views.visualization_delete,
        name="delete",
    ),
    path(
        "bulk-delete/",
        views.visualization_bulk_delete,
        name="bulk-delete",
    ),
    path(
        "<int:visualization_id>/",
        views.visualization_detail,
        name="detail",
    ),
]
