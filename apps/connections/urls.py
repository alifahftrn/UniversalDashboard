from django.urls import path

from . import views

app_name = "connections"

urlpatterns = [
    path("", views.connection_list_create, name="list-create"),
    path("<uuid:connection_id>/", views.connection_detail, name="detail"),
    path("<uuid:connection_id>/test/", views.connection_test, name="test"),
]
