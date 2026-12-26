from django.urls import path

from . import manage_views, views

app_name = "dashboard"

urlpatterns = [
    path("", views.home, name="home"),
    path("migrant/", views.migrant, name="migrant"),
    path("contractor/", views.contractor, name="contractor"),
    path("owner/", views.owner, name="owner"),
    path("admin/", views.admin_home, name="admin"),
    path("users/", manage_views.users, name="users"),
    path("users/<int:pk>/", manage_views.user_detail, name="user"),
    path("activity/", manage_views.activity, name="activity"),
]
