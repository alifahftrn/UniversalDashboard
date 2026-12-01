from apps.core.audit_views import activity_logs
from apps.accounts.reset_password_views import reset_user_password
from apps.accounts.user_status_views import change_user_status
from apps.accounts.edit_user_views import edit_user
from apps.accounts.create_user_views import create_user
from django.urls import path

from apps.accounts.user_views import user_list

from . import views


app_name = "core"


urlpatterns = [
    path("", views.overview, name="overview"),

    path(
        "dashboards/",
        views.placeholder,
        {"page": "my-dashboards"},
        name="my-dashboards",
    ),

    path(
        "data-sources/",
        views.placeholder,
        {"page": "data-sources"},
        name="data-sources",
    ),

    path(
        "connections/",
        views.placeholder,
        {"page": "database-connections"},
        name="database-connections",
    ),

    path(
        "explorer/",
        views.placeholder,
        {"page": "database-explorer"},
        name="database-explorer",
    ),

    path(
        "data-manager/",
        views.placeholder,
        {"page": "data-manager"},
        name="data-manager",
    ),

    path(
        "query/",
        views.placeholder,
        {"page": "query-builder"},
        name="query-builder",
    ),

    path(
        "visualize/",
        views.placeholder,
        {"page": "visualization-builder"},
        name="visualization-builder",
    ),

    path(
        "templates/",
        views.placeholder,
        {"page": "templates"},
        name="templates",
    ),

   path(
        "settings/",
        user_list,
        name="settings",
    ),
    path(
        "settings/users/create/",
        create_user,
        name="user-create",
    ),
    path(
        "settings/users/<int:user_id>/edit/",
        edit_user,
        name="user-edit",
    ),
    path(
    "settings/users/<int:user_id>/status/<str:action>/",
    change_user_status,
    name="user-status",
    ),
    path(
    "settings/users/<int:user_id>/reset-password/",
    reset_user_password,
    name="user-reset-password",
    ),
    path(
    "settings/activity-logs/",
    activity_logs,
    name="activity-logs",
),
]