
from django.urls import path
from . import views

app_name = "dashboards"

urlpatterns = [
    path("", views.dashboard_list, name="list"),
    path("create/", views.dashboard_create, name="create"),

    path(
        "<int:dashboard_id>/",
        views.dashboard_detail,
        name="detail",
    ),

    path(
        "<int:dashboard_id>/add-widget/",
        views.dashboard_add_widget,
        name="add-widget",
    ),

    path(
        "<int:dashboard_id>/remove-widget/<int:widget_id>/",
        views.dashboard_remove_widget,
        name="remove-widget",
    ),

    path(
        "<int:dashboard_id>/bulk-remove-widgets/",
        views.dashboard_bulk_remove_widgets,
        name="bulk-remove-widgets",
    ),

    path(
        "<int:dashboard_id>/save-layout/",
        views.dashboard_save_layout,
        name="save-layout",
    ),
]
