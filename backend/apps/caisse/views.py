"""
API de la caisse.

    GET  /api/caisse/                 ma session ouverte + récapitulatif du jour
    POST /api/caisse/ouvrir/          ouvrir ma caisse
    GET  /api/operations/             liste filtrable (employé : ses opérations du jour)
    POST /api/operations/             enregistrer une opération
    GET  /api/operations/{id}/        détail
    POST /api/operations/{id}/annuler/  annulation motivée (admin / gérant)
"""

from datetime import date, timedelta

from django.db.models import Q
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.comptes.permissions import EstConnecte, filtrer_par_point_de_vente

from . import calculs, services
from .erreurs import ConfirmationRequise, ErreurMetier
from .models import Operation
from .serializers import (
    AnnulationSerializer,
    ClotureCaisseSerializer,
    OperationSerializer,
    OuvertureSessionSerializer,
    SaisieOperationSerializer,
    SessionSerializer,
)


def reponse_erreur_metier(erreur: ErreurMetier) -> Response:
    return Response({"detail": erreur.message}, status=status.HTTP_400_BAD_REQUEST)


class CaisseView(APIView):
    """Récapitulatif de la caisse de l'utilisateur connecté."""

    permission_classes = [EstConnecte]

    def get(self, request):
        session = services.session_ouverte(request.user)
        if session is None:
            return Response({"session": None})
        operations = session.operations.all()
        return Response(
            {
                "session": SessionSerializer(session).data,
                "caisse_theorique": calculs.caisse_session(session),
                "commissions": sum(t["commissions"] for t in calculs.totaux_par_service(operations)),
                "par_service": calculs.totaux_par_service(operations),
                **calculs.totaux_credits(operations),
            }
        )


class OuvrirCaisseView(APIView):
    permission_classes = [EstConnecte]

    def post(self, request):
        donnees = OuvertureSessionSerializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        try:
            session = services.ouvrir_session(
                request.user,
                donnees.validated_data["caisse_ouverture"],
                donnees.validated_data.get("point_de_vente"),
                request,
            )
        except ErreurMetier as e:
            return reponse_erreur_metier(e)
        return Response(SessionSerializer(session).data, status=status.HTTP_201_CREATED)


class CloturerCaisseView(APIView):
    """L'employé compte sa caisse, relève ses soldes, et ferme sa session."""

    permission_classes = [EstConnecte]

    def post(self, request):
        donnees = ClotureCaisseSerializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        d = donnees.validated_data
        try:
            session, lignes = services.cloturer_session(
                request.user, d["cash_compte"], d["soldes"], d["commentaire"], request
            )
        except ErreurMetier as e:
            return reponse_erreur_metier(e)
        return Response({"session": SessionSerializer(session).data, "ecarts": lignes})


class Pagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "taille"
    max_page_size = 200


def lire_date(valeur: str | None, nom: str) -> date | None:
    if not valeur:
        return None
    try:
        return date.fromisoformat(valeur)
    except ValueError as e:
        raise ValidationError({nom: "Date attendue au format AAAA-MM-JJ."}) from e


def lire_entier(valeur: str | None, nom: str) -> int | None:
    if valeur in (None, ""):
        return None
    if not str(valeur).isdigit():
        raise ValidationError({nom: "Nombre entier attendu."})
    return int(valeur)


class OperationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = OperationSerializer
    permission_classes = [EstConnecte]
    pagination_class = Pagination

    def get_queryset(self):
        u = self.request.user
        qs = Operation.objects.select_related("service", "employe", "annulee_par", "point_de_vente")
        if u.est_employe:
            # Un employé ne voit QUE ses propres opérations, et seulement celles du jour.
            return qs.filter(employe=u, date_operation__gte=calculs.debut_du_jour(timezone.localdate()))
        return filtrer_par_point_de_vente(qs, u)

    def filter_queryset(self, qs):
        """Filtres du suivi : ?du=&au=&employe=&service=&type=&statut=&min=&max=&recherche=&point_de_vente="""
        p = self.request.query_params
        if du := lire_date(p.get("du"), "du"):
            qs = qs.filter(date_operation__gte=calculs.debut_du_jour(du))
        if au := lire_date(p.get("au"), "au"):
            qs = qs.filter(date_operation__lt=calculs.debut_du_jour(au) + timedelta(days=1))
        for champ in ("employe", "service", "point_de_vente"):
            if (valeur := lire_entier(p.get(champ), champ)) is not None:
                qs = qs.filter(**{f"{champ}_id": valeur})
        if p.get("type"):
            qs = qs.filter(type=p["type"])
        if p.get("statut"):
            qs = qs.filter(statut=p["statut"])
        if (mini := lire_entier(p.get("min"), "min")) is not None:
            qs = qs.filter(montant__gte=mini)
        if (maxi := lire_entier(p.get("max"), "max")) is not None:
            qs = qs.filter(montant__lte=maxi)
        if recherche := p.get("recherche", "").strip():
            filtre = Q(reference__icontains=recherche) | Q(telephone_client__icontains=recherche)
            if recherche.isdigit():
                filtre |= Q(pk=int(recherche))
            qs = qs.filter(filtre)
        return qs

    def create(self, request):
        donnees = SaisieOperationSerializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        try:
            op, cree = services.enregistrer_operation(request.user, donnees.validated_data, request)
        except ConfirmationRequise as e:
            return Response(
                {"confirmation_requise": True, "avertissements": e.avertissements}, status=status.HTTP_409_CONFLICT
            )
        except ErreurMetier as e:
            return reponse_erreur_metier(e)
        corps = OperationSerializer(op).data | {"doublon": not cree}
        return Response(corps, status=status.HTTP_201_CREATED if cree else status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def annuler(self, request, pk=None):
        u = request.user
        if not (u.est_admin or u.est_gerant):
            return Response(
                {"detail": "Seul l'administrateur ou le gérant peut annuler."}, status=status.HTTP_403_FORBIDDEN
            )
        operation = self.get_object()  # le gérant ne trouve que les opérations de son point de vente
        donnees = AnnulationSerializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        try:
            op = services.annuler_operation(operation, u, donnees.validated_data["motif"], request)
        except ErreurMetier as e:
            return reponse_erreur_metier(e)
        return Response(OperationSerializer(op).data)
