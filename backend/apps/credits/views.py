"""
API des crédits clients.

    GET/POST    /api/clients/                   liste (recherche) / création
    GET/PATCH   /api/clients/{id}/              fiche (avec ses prêts) / modification (admin, gérant)
    GET/POST    /api/prets/                     liste (?statut=OUVERT|EN_RETARD|SOLDE|ANNULE&client=) / octroi
    POST        /api/prets/{id}/rembourser/     remboursement partiel ou total
    POST        /api/prets/{id}/annuler/        annulation motivée (admin, gérant)
    POST        /api/remboursements/{id}/annuler/

L'employé voit les clients et les prêts de SON point de vente : il doit pouvoir
encaisser le remboursement d'un prêt accordé par un collègue.
"""

from django.db.models import Prefetch, Q
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.caisse.erreurs import ConfirmationRequise, ErreurMetier
from apps.caisse.models import StatutOperation
from apps.caisse.serializers import AnnulationSerializer
from apps.comptes.permissions import EstAdminOuGerant, EstConnecte, filtrer_par_point_de_vente

from . import calculs, services
from .models import Client, Pret, Remboursement
from .serializers import (
    ClientSerializer,
    OctroiPretSerializer,
    RemboursementSaisieSerializer,
    pret_json,
)


def erreur(e: ErreurMetier) -> Response:
    return Response({"detail": e.message}, status=status.HTTP_400_BAD_REQUEST)


def confirmation(e: ConfirmationRequise) -> Response:
    return Response({"confirmation_requise": True, "avertissements": e.avertissements}, status=status.HTTP_409_CONFLICT)


def prets_visibles(utilisateur):
    qs = Pret.objects.select_related("client", "operation__employe").prefetch_related(
        Prefetch("remboursements", queryset=Remboursement.objects.select_related("operation__employe"))
    )
    qs = filtrer_par_point_de_vente(qs, utilisateur, champ="client__point_de_vente")
    return calculs.prets_avec_soldes(qs).order_by("-operation__date_operation")


def filtrer_statut(qs, statut: str):
    valide = Q(operation__statut=StatutOperation.VALIDEE)
    aujourd_hui = timezone.localdate()
    filtres = {
        "OUVERT": valide & Q(reste__gt=0),
        "EN_RETARD": valide & Q(reste__gt=0, date_echeance__lt=aujourd_hui),
        "EN_COURS": valide & Q(reste__gt=0) & (Q(date_echeance__isnull=True) | Q(date_echeance__gte=aujourd_hui)),
        "SOLDE": valide & Q(reste__lte=0),
        "ANNULE": Q(operation__statut=StatutOperation.ANNULEE),
    }
    return qs.filter(filtres[statut]) if statut in filtres else qs


class ClientViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = ClientSerializer

    def get_permissions(self):
        return [EstAdminOuGerant()] if self.action in ("update", "partial_update") else [EstConnecte()]

    def get_queryset(self):
        qs = filtrer_par_point_de_vente(Client.objects.all(), self.request.user)
        if recherche := self.request.query_params.get("recherche", "").strip():
            qs = qs.filter(Q(nom__icontains=recherche) | Q(telephone__icontains=recherche))
        return qs.order_by("nom")

    def list(self, request):
        # Reste dû de tous les clients calculé en une passe (pas une requête par client).
        clients = list(self.get_queryset()[:500])
        restes = {}
        for p in calculs.prets_avec_soldes(Pret.objects.filter(client__in=clients)):
            restes[p.client_id] = restes.get(p.client_id, 0) + p.reste
        for c in clients:
            c.reste_du_calcule = restes.get(c.id, 0)
        if request.query_params.get("debiteurs") == "1":
            clients = [c for c in clients if c.reste_du_calcule > 0]
        return Response(self.get_serializer(clients, many=True).data)

    def retrieve(self, request, pk=None):
        client = self.get_object()
        donnees = self.get_serializer(client).data
        donnees["prets"] = [pret_json(p) for p in prets_visibles(request.user).filter(client=client)]
        return Response(donnees)

    def perform_create(self, serializer):
        u = self.request.user
        pdv = u.point_de_vente or serializer.validated_data.get("point_de_vente")
        if pdv is None:
            raise ValidationError({"point_de_vente": "Choisissez le point de vente du client."})
        serializer.save(point_de_vente=pdv)


class PretViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [EstConnecte]

    def get_queryset(self):
        qs = prets_visibles(self.request.user)
        p = self.request.query_params
        if p.get("client", "").isdigit():
            qs = qs.filter(client_id=int(p["client"]))
        return filtrer_statut(qs, p.get("statut", ""))

    def list(self, request):
        return Response([pret_json(p) for p in self.get_queryset()[:500]])

    def retrieve(self, request, pk=None):
        return Response(pret_json(self.get_object()))

    def create(self, request):
        donnees = OctroiPretSerializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        try:
            pret, cree = services.accorder_pret(request.user, donnees.validated_data, request)
        except ConfirmationRequise as e:
            return confirmation(e)
        except ErreurMetier as e:
            return erreur(e)
        corps = pret_json(prets_visibles(request.user).get(pk=pret.pk)) | {"doublon": not cree}
        return Response(corps, status=status.HTTP_201_CREATED if cree else status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def rembourser(self, request, pk=None):
        pret = self.get_object()
        donnees = RemboursementSaisieSerializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        try:
            _, cree = services.rembourser(request.user, pret, donnees.validated_data, request)
        except ErreurMetier as e:
            return erreur(e)
        corps = pret_json(prets_visibles(request.user).get(pk=pret.pk)) | {"doublon": not cree}
        return Response(corps, status=status.HTTP_201_CREATED if cree else status.HTTP_200_OK)

    @action(detail=True, methods=["post"], permission_classes=[EstAdminOuGerant])
    def annuler(self, request, pk=None):
        pret = self.get_object()
        donnees = AnnulationSerializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        try:
            services.annuler_pret(pret, request.user, donnees.validated_data["motif"], request)
        except ErreurMetier as e:
            return erreur(e)
        return Response(pret_json(prets_visibles(request.user).get(pk=pret.pk)))


class AnnulationRemboursementView(APIView):
    permission_classes = [EstAdminOuGerant]

    def post(self, request, pk):
        qs = filtrer_par_point_de_vente(Remboursement.objects.all(), request.user, champ="pret__client__point_de_vente")
        remboursement = qs.filter(pk=pk).first()
        if remboursement is None:
            return Response({"detail": "Remboursement introuvable."}, status=status.HTTP_404_NOT_FOUND)
        donnees = AnnulationSerializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        try:
            services.annuler_remboursement(remboursement, request.user, donnees.validated_data["motif"], request)
        except ErreurMetier as e:
            return erreur(e)
        return Response(pret_json(prets_visibles(request.user).get(pk=remboursement.pret_id)))


class TotalDuView(APIView):
    """Total dû par les clients (visible par l'admin et le gérant)."""

    permission_classes = [EstAdminOuGerant]

    def get(self, request):
        pdv = None if request.user.est_admin else request.user.point_de_vente
        en_retard = filtrer_statut(prets_visibles(request.user), "EN_RETARD")
        return Response(
            {
                "total_du": calculs.total_du(pdv),
                "prets_en_retard": en_retard.count(),
                "montant_en_retard": sum(p.reste for p in en_retard),
            }
        )
