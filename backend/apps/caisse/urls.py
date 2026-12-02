from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

routeur = DefaultRouter()
routeur.register("operations", views.OperationViewSet, basename="operation")

urlpatterns = [
    path("caisse/", views.CaisseView.as_view(), name="caisse"),
    path("caisse/ouvrir/", views.OuvrirCaisseView.as_view(), name="caisse-ouvrir"),
    path("caisse/cloturer/", views.CloturerCaisseView.as_view(), name="caisse-cloturer"),
    *routeur.urls,
]
