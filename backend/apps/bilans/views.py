"""
API des bilans (administrateur ; le gérant voit son seul point de vente).

    GET /api/bilans/?periode=mois[&point_de_vente=][&du=AAAA-MM-JJ&au=AAAA-MM-JJ]
    GET /api/bilans/export/?fichier=pdf|xlsx&periode=...

(Le paramètre s'appelle « fichier » et non « format », car Django REST
Framework réserve déjà « format » pour choisir le type de réponse.)
"""

from datetime import date

from django.http import HttpResponse
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import journaliser
from apps.comptes.permissions import EstAdminOuGerant
from apps.referentiel.models import PointDeVente

from . import calculs, exports, tableau_de_bord
from .periodes import PeriodeInvalide, periode


def lire_demande(request):
    """Lit et vérifie la période et le point de vente demandés."""
    p = request.query_params

    def lire_date(nom):
        if not p.get(nom):
            return None
        try:
            return date.fromisoformat(p[nom])
        except ValueError as e:
            raise ValidationError({nom: "Date attendue au format AAAA-MM-JJ."}) from e

    try:
        per = periode(p.get("periode", "aujourdhui"), timezone.localdate(), lire_date("du"), lire_date("au"))
    except PeriodeInvalide as e:
        raise ValidationError({"periode": str(e)}) from e

    return per, lire_point_de_vente(request)


def lire_point_de_vente(request):
    """Point de vente demandé ; le gérant est toujours ramené au sien."""
    p = request.query_params
    u = request.user
    pdv = None
    if p.get("point_de_vente"):
        pdv = PointDeVente.objects.filter(pk=p["point_de_vente"]).first() if p["point_de_vente"].isdigit() else None
        if pdv is None:
            raise ValidationError({"point_de_vente": "Point de vente inconnu."})
    if not u.est_admin:
        # Le gérant ne voit que son point de vente, quoi qu'il demande.
        if pdv is not None and pdv.pk != u.point_de_vente_id:
            raise PermissionDenied("Vous ne pouvez consulter que votre point de vente.")
        pdv = u.point_de_vente
    return pdv


class BilanView(APIView):
    permission_classes = [EstAdminOuGerant]

    def get(self, request):
        per, pdv = lire_demande(request)
        return Response(calculs.bilan(per, pdv))


class ExportBilanView(APIView):
    permission_classes = [EstAdminOuGerant]

    def get(self, request):
        per, pdv = lire_demande(request)
        type_fichier = request.query_params.get("fichier", "pdf")
        b = calculs.bilan(per, pdv)
        if type_fichier == "pdf":
            contenu, mime = exports.bilan_pdf(b), "application/pdf"
        elif type_fichier == "xlsx":
            operations = calculs.operations_de(per, pdv).select_related("service", "employe").order_by("date_operation")
            contenu = exports.bilan_excel(b, operations)
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        else:
            raise ValidationError({"fichier": "Choisissez pdf ou xlsx."})
        journaliser(request, "EXPORT_BILAN", "bilans", "", nouvelle={"fichier": type_fichier, "periode": per.libelle})
        reponse = HttpResponse(contenu, content_type=mime)
        reponse["Content-Disposition"] = f'attachment; filename="{exports.nom_fichier(b, type_fichier)}"'
        return reponse


class TableauDeBordView(APIView):
    """GET /api/tableau-de-bord/[?point_de_vente=] : la situation en direct (rafraîchie par React)."""

    permission_classes = [EstAdminOuGerant]

    def get(self, request):
        return Response(tableau_de_bord.situation(lire_point_de_vente(request)))
