"""Routes principales : toute l'API est sous /api/."""

from django.conf import settings
from django.contrib import admin
from django.db import connection
from django.http import JsonResponse
from django.urls import include, path


def sante(request):
    """Vérifie que l'API répond et que la base est joignable (utilisé par Render)."""
    with connection.cursor() as curseur:
        curseur.execute("SELECT 1")
    return JsonResponse({"statut": "ok", "base_de_donnees": "ok"})


urlpatterns = [
    path("api/sante/", sante, name="sante"),
    path("api/", include("apps.comptes.urls")),
    path("api/", include("apps.referentiel.urls")),
    path("api/", include("apps.caisse.urls")),
    path("api/", include("apps.credits.urls")),
    path("api/", include("apps.controle.urls")),
    path("api/", include("apps.bilans.urls")),
    path("api/", include("apps.audit.urls")),
]

# Interface d'administration Django de secours : sans double authentification,
# donc active seulement si DJANGO_ADMIN_ACTIF=true (par défaut : en local uniquement).
if settings.DJANGO_ADMIN_ACTIF:
    admin.site.site_header = "Multiservice — administration de secours"
    urlpatterns.append(path("django-admin/", admin.site.urls))
