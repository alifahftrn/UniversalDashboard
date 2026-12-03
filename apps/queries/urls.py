
from django.urls import path
from . import views

app_name = "queries"

urlpatterns = [
    path(
        "preview/",
        views.query_preview,
        name="query-preview"
    ),
]
