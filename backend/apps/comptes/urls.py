from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

routeur = DefaultRouter(trailing_slash=True)
routeur.register("utilisateurs", views.UtilisateurViewSet, basename="utilisateur")

urlpatterns = [
    path("auth/csrf/", views.CsrfView.as_view(), name="auth-csrf"),
    path("auth/moi/", views.MoiView.as_view(), name="auth-moi"),
    path("auth/connexion/", views.ConnexionView.as_view(), name="auth-connexion"),
    path("auth/verifier-code/", views.VerificationCodeView.as_view(), name="auth-verifier-code"),
    path("auth/deconnexion/", views.DeconnexionView.as_view(), name="auth-deconnexion"),
    path("auth/mot-de-passe/", views.MotDePasseView.as_view(), name="auth-mot-de-passe"),
    path("points-de-vente/", views.PointDeVenteListeView.as_view(), name="points-de-vente"),
    *routeur.urls,
]
