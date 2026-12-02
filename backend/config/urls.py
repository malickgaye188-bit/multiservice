"""Routes principales. Les routes de l'API métier sont ajoutées à partir de l'étape 2."""

from django.contrib import admin
from django.db import connection
from django.http import JsonResponse
from django.urls import path


def sante(request):
    """Vérifie que l'API répond et que la base est joignable (utilisé par Render)."""
    with connection.cursor() as curseur:
        curseur.execute("SELECT 1")
    return JsonResponse({"statut": "ok", "base_de_donnees": "ok"})


admin.site.site_header = "Multiservice — administration de secours"

urlpatterns = [
    path("api/sante/", sante, name="sante"),
    path("django-admin/", admin.site.urls),
]
