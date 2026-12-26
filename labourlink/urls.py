from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("dashboard/", include("dashboard.urls")),
    path("notifications/", include("notifications.urls")),
    path("", include("verification.urls")),
    path("", include("projects.urls")),
    path("", include("jobs.urls")),
    path("", include("core.urls")),
]
