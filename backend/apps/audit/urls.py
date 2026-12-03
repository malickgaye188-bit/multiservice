from rest_framework.routers import DefaultRouter

from . import views

routeur = DefaultRouter()
routeur.register("journal", views.JournalViewSet, basename="journal")

urlpatterns = routeur.urls
