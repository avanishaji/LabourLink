from django.urls import path

from . import views

app_name = "verification"

urlpatterns = [
    path("documents/", views.my_documents, name="mine"),
    path("documents/<int:pk>/file/", views.document_file, name="file"),
    path("manage/verification/", views.queue, name="queue"),
    path("manage/verification/<int:pk>/", views.review, name="review"),
]
