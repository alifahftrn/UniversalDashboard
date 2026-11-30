from django.urls import path

from . import views

app_name = "extraction"

urlpatterns = [
    path("", views.extraction_list_create, name="list-create"),
    path("upload/", views.extraction_upload, name="upload"),
]
