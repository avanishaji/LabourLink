from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.home, name="home"),
    path("migrant/", views.migrant, name="migrant"),
    path("contractor/", views.contractor, name="contractor"),
    path("owner/", views.owner, name="owner"),
    path("admin/", views.admin_home, name="admin"),
]
