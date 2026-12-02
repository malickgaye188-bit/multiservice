from django.urls import path

from . import views

urlpatterns = [
    path("bilans/", views.BilanView.as_view(), name="bilan"),
    path("bilans/export/", views.ExportBilanView.as_view(), name="bilan-export"),
]
