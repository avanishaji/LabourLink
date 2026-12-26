from django.urls import path

from . import views

app_name = "projects"

urlpatterns = [
    path("projects/", views.browse, name="browse"),
    path("projects/mine/", views.my_projects, name="mine"),
    path("projects/new/", views.edit, name="new"),
    path("projects/applications/", views.my_applications, name="applications"),
    path("projects/applications/<int:application_id>/withdraw/", views.withdraw, name="withdraw"),
    path("projects/<int:pk>/", views.detail, name="detail"),
    path("projects/<int:pk>/edit/", views.edit, name="edit"),
    path("projects/<int:pk>/publish/", views.publish, name="publish"),
    path("projects/<int:pk>/cancel/", views.cancel, name="cancel"),
    path("projects/<int:pk>/complete/", views.complete, name="complete"),
    path("projects/<int:pk>/select/<int:application_id>/", views.select, name="select"),
    path("manage/projects/", views.manage_list, name="manage_list"),
    path("manage/projects/<int:pk>/", views.manage_detail, name="manage_detail"),
]
