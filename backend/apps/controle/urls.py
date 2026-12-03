from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

routeur = DefaultRouter()
routeur.register("clotures", views.ClotureViewSet, basename="cloture")
routeur.register("alertes", views.AlerteViewSet, basename="alerte")

urlpatterns = [
    path("controles/", views.ControleListeView.as_view(), name="controles"),
    *routeur.urls,
]
