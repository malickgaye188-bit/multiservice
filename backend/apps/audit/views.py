"""
Consultation du journal d'audit (administrateur uniquement, lecture seule).

    GET /api/journal/?utilisateur=&action=&objet_type=&objet_id=&du=&au=&page=
    GET /api/journal/filtres/     listes pour les menus déroulants
"""

from datetime import date, timedelta

from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from apps.caisse.calculs import debut_du_jour
from apps.comptes.permissions import EstAdmin

from .models import JournalAudit

LIBELLES_ACTIONS = {
    "CONNEXION": "Connexion",
    "ECHEC_CONNEXION": "Échec de connexion",
    "DECONNEXION": "Déconnexion",
    "CHANGEMENT_MOT_DE_PASSE": "Changement de mot de passe",
    "CREATION": "Création",
    "MODIFICATION": "Modification",
    "SUPPRESSION": "Suppression",
    "ANNULATION": "Annulation",
    "OUVERTURE_CAISSE": "Ouverture de caisse",
    "CLOTURE_CAISSE": "Clôture de caisse",
    "CLOTURE_PERIODE": "Clôture de période",
    "REOUVERTURE_PERIODE": "Réouverture de période",
    "EXPORT_BILAN": "Export de bilan",
    "TRAITEMENT_ALERTE": "Traitement d'alerte",
    "ACTIVATION_2FA": "Activation de la double authentification",
    "ECHEC_2FA": "Code de double authentification erroné",
    "REINITIALISATION_2FA": "Réinitialisation de la double authentification",
}


class JournalSerializer(serializers.ModelSerializer):
    utilisateur_nom = serializers.SerializerMethodField()
    action_libelle = serializers.SerializerMethodField()

    class Meta:
        model = JournalAudit
        fields = [
            "id",
            "cree_le",
            "utilisateur",
            "utilisateur_nom",
            "action",
            "action_libelle",
            "objet_type",
            "objet_id",
            "ancienne_valeur",
            "nouvelle_valeur",
            "adresse_ip",
        ]
        read_only_fields = fields

    def get_utilisateur_nom(self, obj):
        if obj.utilisateur_id is None:
            return "Système"
        return obj.utilisateur.get_full_name() or obj.utilisateur.username

    def get_action_libelle(self, obj):
        return LIBELLES_ACTIONS.get(obj.action, obj.action)


class PaginationJournal(PageNumberPagination):
    page_size = 50
    page_size_query_param = "taille"
    max_page_size = 200


def _date(valeur, nom):
    try:
        return date.fromisoformat(valeur)
    except ValueError as e:
        raise ValidationError({nom: "Date attendue au format AAAA-MM-JJ."}) from e


class JournalViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Lecture seule : ni création, ni modification, ni suppression par l'API (et la base le refuse aussi)."""

    serializer_class = JournalSerializer
    permission_classes = [EstAdmin]
    pagination_class = PaginationJournal

    def get_queryset(self):
        qs = JournalAudit.objects.select_related("utilisateur")
        p = self.request.query_params
        if p.get("utilisateur", "").isdigit():
            qs = qs.filter(utilisateur_id=int(p["utilisateur"]))
        if p.get("action"):
            qs = qs.filter(action=p["action"])
        if p.get("objet_type"):
            qs = qs.filter(objet_type=p["objet_type"])
        if p.get("objet_id"):
            qs = qs.filter(objet_id=p["objet_id"])
        if p.get("du"):
            qs = qs.filter(cree_le__gte=debut_du_jour(_date(p["du"], "du")))
        if p.get("au"):
            qs = qs.filter(cree_le__lt=debut_du_jour(_date(p["au"], "au") + timedelta(days=1)))
        return qs.order_by("-cree_le", "-id")

    @action(detail=False)
    def filtres(self, request):
        return Response(
            {
                "actions": [
                    {"code": a, "libelle": LIBELLES_ACTIONS.get(a, a)}
                    for a in JournalAudit.objects.values_list("action", flat=True).distinct().order_by("action")
                ],
                "objets": sorted(set(JournalAudit.objects.values_list("objet_type", flat=True))),
            }
        )
