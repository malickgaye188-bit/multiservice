"""
API de contrôle (administrateur et gérant).

    GET  /api/controles/                     clôtures de caisse et leurs écarts
                                             (?employe=&du=&au=&ecart=1 pour les seuls écarts non nuls)
    GET  /api/clotures/                      clôtures de période
    POST /api/clotures/                      clôturer un jour, un mois ou une année (admin)
    POST /api/clotures/{id}/rouvrir/         réouverture motivée (admin)
"""

from datetime import date, timedelta

from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.caisse import calculs as calculs_caisse
from apps.caisse.erreurs import ErreurMetier
from apps.caisse.models import SessionCaisse, StatutSession
from apps.comptes.permissions import EstAdmin, EstAdminOuGerant, filtrer_par_point_de_vente
from apps.referentiel.models import PointDeVente

from . import services
from .calculs import lignes_ecart
from .models import Cloture, TypeCloture


def lire_date(valeur, nom):
    if not valeur:
        return None
    try:
        return date.fromisoformat(valeur)
    except ValueError as e:
        raise ValidationError({nom: "Date attendue au format AAAA-MM-JJ."}) from e


def session_json(session) -> dict:
    lignes = lignes_ecart(session)
    return {
        "session": session.id,
        "employe": session.employe_id,
        "employe_nom": session.employe.get_full_name() or session.employe.username,
        "point_de_vente_nom": session.point_de_vente.nom,
        "ouverte_le": session.ouverte_le,
        "fermee_le": session.fermee_le,
        "caisse_ouverture": session.caisse_ouverture,
        "caisse_theorique": calculs_caisse.caisse_session(session),
        "lignes": lignes,
        "ecart_total": sum(ligne["ecart"] for ligne in lignes),
        "nb_ecarts": sum(1 for ligne in lignes if ligne["ecart"] != 0),
    }


class ControleListeView(APIView):
    permission_classes = [EstAdminOuGerant]

    def get(self, request):
        p = request.query_params
        qs = SessionCaisse.objects.filter(statut=StatutSession.CLOTUREE).select_related("employe", "point_de_vente")
        qs = filtrer_par_point_de_vente(qs, request.user)
        if p.get("employe", "").isdigit():
            qs = qs.filter(employe_id=int(p["employe"]))
        if du := lire_date(p.get("du"), "du"):
            qs = qs.filter(fermee_le__gte=calculs_caisse.debut_du_jour(du))
        if au := lire_date(p.get("au"), "au"):
            qs = qs.filter(fermee_le__lt=calculs_caisse.debut_du_jour(au + timedelta(days=1)))
        resultats = [session_json(s) for s in qs.order_by("-fermee_le")[:200]]
        if p.get("ecart") == "1":
            resultats = [r for r in resultats if r["nb_ecarts"]]
        return Response(resultats)


class ClotureSerializer(serializers.ModelSerializer):
    type_libelle = serializers.CharField(source="get_type_display", read_only=True)
    point_de_vente_nom = serializers.CharField(source="point_de_vente.nom", read_only=True)
    cloturee_par_nom = serializers.CharField(source="cloturee_par.get_full_name", read_only=True)
    rouverte_par_nom = serializers.CharField(source="rouverte_par.get_full_name", read_only=True, default=None)

    class Meta:
        model = Cloture
        fields = [
            "id",
            "point_de_vente",
            "point_de_vente_nom",
            "type",
            "type_libelle",
            "date_debut",
            "date_fin",
            "statut",
            "cloturee_par_nom",
            "cloturee_le",
            "rouverte_par_nom",
            "rouverte_le",
            "motif_reouverture",
        ]
        read_only_fields = fields


class DemandeClotureSerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=TypeCloture.choices)
    jour = serializers.DateField(help_text="Un jour quelconque de la période à clôturer.")
    point_de_vente = serializers.PrimaryKeyRelatedField(queryset=PointDeVente.objects.filter(actif=True))


class ClotureViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = ClotureSerializer

    def get_permissions(self):
        return [EstAdminOuGerant()] if self.action == "list" else [EstAdmin()]

    def get_queryset(self):
        qs = Cloture.objects.select_related("point_de_vente", "cloturee_par", "rouverte_par")
        return filtrer_par_point_de_vente(qs, self.request.user).order_by("-date_debut", "type")

    def create(self, request):
        donnees = DemandeClotureSerializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        d = donnees.validated_data
        try:
            cloture = services.cloturer_periode(request.user, d["point_de_vente"], d["type"], d["jour"], request)
        except ErreurMetier as e:
            return Response({"detail": e.message}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ClotureSerializer(cloture).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def rouvrir(self, request, pk=None):
        cloture = self.get_object()
        try:
            services.rouvrir_periode(cloture, request.user, request.data.get("motif", ""), request)
        except ErreurMetier as e:
            return Response({"detail": e.message}, status=status.HTTP_400_BAD_REQUEST)
        return Response(ClotureSerializer(cloture).data)
