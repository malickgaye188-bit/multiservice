"""Règles liées aux clôtures de période."""

from datetime import date

from apps.caisse.erreurs import ErreurMetier

from .models import Cloture, StatutCloture


def periode_cloturee(point_de_vente, jour: date) -> Cloture | None:
    """Renvoie la clôture active qui couvre ce jour, ou None si la période est ouverte."""
    return Cloture.objects.filter(
        point_de_vente=point_de_vente, statut=StatutCloture.CLOTUREE, date_debut__lte=jour, date_fin__gte=jour
    ).first()


def verifier_periode_ouverte(point_de_vente, jour: date) -> None:
    """Refuse toute écriture (saisie, annulation) dans une période verrouillée."""
    cloture = periode_cloturee(point_de_vente, jour)
    if cloture:
        raise ErreurMetier(
            f"La période du {cloture.date_debut:%d/%m/%Y} au {cloture.date_fin:%d/%m/%Y} est clôturée : "
            "aucune opération ne peut y être ajoutée ou annulée."
        )
