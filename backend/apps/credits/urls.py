from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

routeur = DefaultRouter()
routeur.register("clients", views.ClientViewSet, basename="client")
routeur.register("prets", views.PretViewSet, basename="pret")

urlpatterns = [
    path("remboursements/<int:pk>/annuler/", views.AnnulationRemboursementView.as_view(), name="remboursement-annuler"),
    path("credits/total-du/", views.TotalDuView.as_view(), name="total-du"),
    *routeur.urls,
]
