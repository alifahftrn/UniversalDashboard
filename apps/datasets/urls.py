
from django.urls import path
from . import views

app_name = "datasets"

urlpatterns = [
    path("", views.dataset_list, name="dataset-list"),
    path(
        "<uuid:dataset_id>/columns/",
        views.dataset_columns,
        name="dataset-columns"
    ),
]
