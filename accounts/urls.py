from django.urls import path

from . import profile_views, views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("password/", views.change_password, name="password"),
    path("profile/", profile_views.profile, name="profile"),
    path("skills/", profile_views.skills, name="skills"),
    path("skills/<int:pk>/remove/", profile_views.skill_remove, name="skill_remove"),
    path("skills/<int:pk>/preferred/", profile_views.skill_preferred, name="skill_preferred"),
    path("experience/", profile_views.experience_list, name="experience"),
    path("experience/add/", profile_views.experience_edit, name="experience_add"),
    path("experience/<int:pk>/", profile_views.experience_edit, name="experience_edit"),
    path("experience/<int:pk>/delete/", profile_views.experience_delete, name="experience_delete"),
]
