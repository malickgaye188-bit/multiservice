"""
Calculs des crédits clients, toujours faits à partir du registre :

    Reste dû d'un prêt   = montant prêté − remboursements reçus (non annulés)
    Reste dû d'un client = somme des restes dus de ses prêts
    Prêt annulé          -> reste dû = 0

Statut d'un prêt (jamais stocké) :
    SOLDE      reste dû = 0
    EN_RETARD  reste dû > 0 et date d'échéance dépassée
    EN_COURS   sinon
    ANNULE     l'opération du prêt a été annulée
"""

from django.db.models import BigIntegerField, Case, ExpressionWrapper, F, Q, Sum, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.caisse.models import StatutOperation

from .models import Client, Pret

PRET_VALIDE = Q(operation__statut=StatutOperation.VALIDEE)


def prets_avec_soldes(qs=None):
    """
    Ajoute à chaque prêt : montant, rembourse, reste (calculés par PostgreSQL).
    La sous-somme ne compte que les remboursements NON annulés.
    """
    qs = Pret.objects.all() if qs is None else qs
    return qs.annotate(
        montant_prete=F("operation__montant"),
        rembourse=Coalesce(
            Sum(
                "remboursements__operation__montant",
                filter=Q(remboursements__operation__statut=StatutOperation.VALIDEE),
            ),
            Value(0),
            output_field=BigIntegerField(),
        ),
    ).annotate(
        reste=Case(
            When(
                PRET_VALIDE, then=ExpressionWrapper(F("montant_prete") - F("rembourse"), output_field=BigIntegerField())
            ),
            default=Value(0),
            output_field=BigIntegerField(),
        )
    )


def statut_pret(pret) -> str:
    """À appeler sur un prêt annoté par prets_avec_soldes()."""
    if pret.operation.statut == StatutOperation.ANNULEE:
        return "ANNULE"
    if pret.reste <= 0:
        return "SOLDE"
    if pret.date_echeance and pret.date_echeance < timezone.localdate():
        return "EN_RETARD"
    return "EN_COURS"


def reste_du_pret(pret) -> int:
    return prets_avec_soldes(Pret.objects.filter(pk=pret.pk)).get().reste


def reste_du_client(client: Client) -> int:
    return sum(p.reste for p in prets_avec_soldes(client.prets.all()))


def total_du(point_de_vente=None) -> int:
    """Total dû par tous les clients (d'un point de vente, ou partout)."""
    qs = Pret.objects.all()
    if point_de_vente is not None:
        qs = qs.filter(client__point_de_vente=point_de_vente)
    return sum(p.reste for p in prets_avec_soldes(qs))
