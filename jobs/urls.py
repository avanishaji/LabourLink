from django.urls import path

from . import views

app_name = "jobs"

urlpatterns = [
    path("jobs/", views.browse, name="browse"),
    path("jobs/mine/", views.mine, name="mine"),
    path("jobs/new/<int:requirement_id>/", views.new, name="new"),
    path("jobs/<int:pk>/", views.detail, name="detail"),
    path("jobs/<int:pk>/edit/", views.edit, name="edit"),
    path("jobs/<int:pk>/close/", views.close, name="close"),
    path("jobs/<int:pk>/cancel/", views.cancel, name="cancel"),
    path("manage/vacancies/", views.manage_list, name="manage_list"),
]
