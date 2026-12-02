"""
Moteur de calcul : soldes et caisse THÉORIQUES, toujours recalculés depuis le registre.

Formules du cahier des charges (section 6) :

    Solde théorique d'un service = solde de départ + retraits − dépôts
                                   + approvisionnements − rapatriements
    Caisse théorique             = caisse de départ + dépôts − retraits + commissions
                                   − prêts + remboursements
                                   − approvisionnements + rapatriements   (*)

(*) Ajout validé avec le propriétaire : la boutique paie l'approvisionnement
    d'un service avec le cash de la caisse (et le rapatriement y revient).

Chaque type d'opération a un signe (+1, −1 ou 0) sur la caisse et sur le service
(voir EFFETS dans models.py). On fait donc faire la somme pondérée à PostgreSQL
en UNE requête :  SUM(CASE type WHEN 'DEPOT' THEN montant ... END).

Les opérations annulées sont exclues de toutes les sommes.
"""

from datetime import date, datetime, time

from django.db.models import BigIntegerField, Case, Count, F, Q, Sum, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.referentiel.models import SoldeDepart

from .models import EFFETS, Operation, StatutOperation, TypeOperation

VALIDEES = Q(statut=StatutOperation.VALIDEE)


def _expression_effet(position: int):
    """
    Construit  CASE WHEN type='DEPOT' THEN montant*signe ... ELSE 0 END
    position 0 = effet sur la caisse, 1 = effet sur le service.
    """
    cas = [When(type=t, then=F("montant") * signes[position]) for t, signes in EFFETS.items() if signes[position]]
    return Case(*cas, default=Value(0), output_field=BigIntegerField())


EFFET_CAISSE = _expression_effet(0) + F("commission")  # la commission entre toujours en caisse
EFFET_SERVICE = _expression_effet(1)


def somme_effet_caisse(operations) -> int:
    return operations.filter(VALIDEES).aggregate(t=Coalesce(Sum(EFFET_CAISSE), 0))["t"]


def somme_effet_service(operations) -> int:
    return operations.filter(VALIDEES).aggregate(t=Coalesce(Sum(EFFET_SERVICE), 0))["t"]


def debut_du_jour(jour: date) -> datetime:
    """Minuit (heure de Dakar) du jour donné."""
    return timezone.make_aware(datetime.combine(jour, time.min))


def solde_de_depart(point_de_vente, service=None, au: date | None = None) -> tuple[int, date | None]:
    """
    Dernier solde de départ connu à la date `au` (aujourd'hui par défaut).
    service=None -> caisse cash. Renvoie (montant, date d'effet) ou (0, None).
    """
    au = au or timezone.localdate()
    depart = (
        SoldeDepart.objects.filter(point_de_vente=point_de_vente, service=service, date_effet__lte=au)
        .order_by("-date_effet")
        .first()
    )
    return (depart.montant, depart.date_effet) if depart else (0, None)


def _operations_depuis(point_de_vente, date_effet, jusqu_a):
    qs = Operation.objects.filter(point_de_vente=point_de_vente)
    if date_effet:
        qs = qs.filter(date_operation__gte=debut_du_jour(date_effet))
    if jusqu_a:
        qs = qs.filter(date_operation__lte=jusqu_a)
    return qs


def solde_service(point_de_vente, service, jusqu_a: datetime | None = None) -> int:
    """Solde électronique théorique d'un service dans un point de vente."""
    jour = timezone.localtime(jusqu_a).date() if jusqu_a else None
    montant, date_effet = solde_de_depart(point_de_vente, service, jour)
    operations = _operations_depuis(point_de_vente, date_effet, jusqu_a).filter(service=service)
    return montant + somme_effet_service(operations)


def caisse_point_de_vente(point_de_vente, jusqu_a: datetime | None = None) -> int:
    """Cash théorique total du point de vente (toutes sessions confondues)."""
    jour = timezone.localtime(jusqu_a).date() if jusqu_a else None
    montant, date_effet = solde_de_depart(point_de_vente, None, jour)
    return montant + somme_effet_caisse(_operations_depuis(point_de_vente, date_effet, jusqu_a))


def caisse_session(session) -> int:
    """Cash théorique dans le tiroir d'un employé = cash déclaré à l'ouverture + ses opérations."""
    return session.caisse_ouverture + somme_effet_caisse(session.operations.all())


def totaux_par_service(operations) -> list[dict]:
    """
    Pour chaque service : nombre d'opérations, total des dépôts, des retraits,
    des commissions. Sert au récapitulatif du jour de l'employé.
    """
    v = VALIDEES
    lignes = (
        operations.filter(service__isnull=False)
        .values("service", "service__nom", "service__couleur")
        .annotate(
            nombre=Count("id", filter=v),
            depots=Coalesce(Sum("montant", filter=v & Q(type=TypeOperation.DEPOT)), 0),
            retraits=Coalesce(Sum("montant", filter=v & Q(type=TypeOperation.RETRAIT)), 0),
            commissions=Coalesce(Sum("commission", filter=v), 0),
            annulees=Count("id", filter=Q(statut=StatutOperation.ANNULEE)),
        )
        .order_by("service__ordre", "service__nom")
    )
    return [
        {
            "service": ligne["service"],
            "nom": ligne["service__nom"],
            "couleur": ligne["service__couleur"],
            "nombre": ligne["nombre"],
            "depots": ligne["depots"],
            "retraits": ligne["retraits"],
            "commissions": ligne["commissions"],
            "annulees": ligne["annulees"],
        }
        for ligne in lignes
    ]


def totaux_credits(operations) -> dict:
    """Prêts accordés et remboursements encaissés (non annulés) sur un ensemble d'opérations."""
    v = VALIDEES
    return operations.aggregate(
        prets=Coalesce(Sum("montant", filter=v & Q(type=TypeOperation.PRET)), 0),
        remboursements=Coalesce(Sum("montant", filter=v & Q(type=TypeOperation.REMBOURSEMENT)), 0),
    )
