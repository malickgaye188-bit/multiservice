from rest_framework.routers import DefaultRouter

from . import views

routeur = DefaultRouter()
routeur.register("services", views.ServiceViewSet, basename="service")
routeur.register("baremes", views.BaremeViewSet, basename="bareme")
routeur.register("soldes-depart", views.SoldeDepartViewSet, basename="solde-depart")

urlpatterns = routeur.urls
