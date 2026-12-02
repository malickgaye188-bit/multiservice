"""
Paramétrage : services, barèmes de commission, soldes de départ.

Tout le monde peut LIRE la liste des services (l'employé en a besoin pour ses
boutons) ; seul l'administrateur peut les modifier. Chaque modification est
inscrite au journal d'audit avec l'ancienne et la nouvelle valeur.
"""

from django.forms.models import model_to_dict
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.audit.services import journaliser
from apps.caisse import calculs
from apps.comptes.permissions import EstAdmin, EstConnecte, filtrer_par_point_de_vente

from .models import BaremeCommission, PointDeVente, Service, SoldeDepart
from .serializers import BaremeSerializer, ServiceSerializer, SoldeDepartSerializer


def _valeurs(objet) -> dict:
    """Copie JSON d'un objet pour le journal d'audit (dates converties en texte)."""
    return {
        k: (str(v) if v is not None and not isinstance(v, (int, bool, str)) else v)
        for k, v in model_to_dict(objet).items()
    }


class AuditMixin:
    """Journalise création, modification et suppression d'un objet de paramétrage."""

    objet_type = ""

    def perform_create(self, serializer):
        objet = serializer.save(**self.champs_creation())
        journaliser(self.request, "CREATION", self.objet_type, objet.pk, nouvelle=_valeurs(objet))

    def champs_creation(self) -> dict:
        return {}

    def perform_update(self, serializer):
        avant = _valeurs(serializer.instance)
        objet = serializer.save()
        journaliser(self.request, "MODIFICATION", self.objet_type, objet.pk, ancienne=avant, nouvelle=_valeurs(objet))

    def perform_destroy(self, instance):
        journaliser(self.request, "SUPPRESSION", self.objet_type, instance.pk, ancienne=_valeurs(instance))
        instance.delete()


class ServiceViewSet(
    AuditMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Pas de suppression : un service ayant des opérations se DÉSACTIVE."""

    serializer_class = ServiceSerializer
    objet_type = "services"

    def get_permissions(self):
        return [EstConnecte()] if self.action in ("list", "retrieve", "commission") else [EstAdmin()]

    def get_queryset(self):
        qs = Service.objects.prefetch_related("baremes")
        if not self.request.user.est_admin:
            qs = qs.filter(actif=True)
        return qs

    @action(detail=True, methods=["get"])
    def commission(self, request, pk=None):
        """Commission PROPOSÉE pour ?type=DEPOT&montant=50000 (l'employé peut la corriger)."""
        service = self.get_object()
        try:
            montant = int(request.query_params.get("montant", ""))
        except ValueError:
            return Response({"detail": "Montant entier attendu."}, status=status.HTTP_400_BAD_REQUEST)
        tranche = (
            service.baremes.filter(
                type_operation=request.query_params.get("type"), actif=True, montant_min__lte=montant
            )
            .exclude(montant_max__lt=montant)
            .order_by("-montant_min")
            .first()
        )
        return Response({"commission": tranche.calculer(montant) if tranche else None})

    @action(detail=False, methods=["get"], permission_classes=[EstAdmin])
    def soldes(self, request):
        """Solde théorique de chaque service dans chaque point de vente (plus la caisse)."""
        resultat = []
        for pdv in PointDeVente.objects.filter(actif=True):
            resultat.append(
                {
                    "point_de_vente": pdv.id,
                    "point_de_vente_nom": pdv.nom,
                    "caisse": calculs.caisse_point_de_vente(pdv),
                    "services": [
                        {
                            "service": s.id,
                            "nom": s.nom,
                            "couleur": s.couleur,
                            "actif": s.actif,
                            "solde": calculs.solde_service(pdv, s),
                            "seuil_alerte": s.seuil_alerte_solde,
                        }
                        for s in Service.objects.all()
                    ],
                }
            )
        return Response(resultat)


class BaremeViewSet(AuditMixin, viewsets.ModelViewSet):
    serializer_class = BaremeSerializer
    permission_classes = [EstAdmin]
    queryset = BaremeCommission.objects.all()
    objet_type = "baremes_commission"


class SoldeDepartViewSet(
    AuditMixin, mixins.ListModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet
):
    serializer_class = SoldeDepartSerializer
    permission_classes = [EstAdmin]
    objet_type = "soldes_depart"

    def get_queryset(self):
        qs = SoldeDepart.objects.select_related("service").order_by("-date_effet", "service__ordre")
        return filtrer_par_point_de_vente(qs, self.request.user)

    def champs_creation(self):
        return {"cree_par": self.request.user}
