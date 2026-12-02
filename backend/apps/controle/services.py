"""Règles liées aux clôtures de période."""

import calendar
from datetime import date

from django.db import transaction
from django.utils import timezone

from apps.audit.services import journaliser
from apps.caisse.erreurs import ErreurMetier
from apps.caisse.models import SessionCaisse, StatutSession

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


# ---------------------------------------------------------------------------
# Clôtures de période (jour, mois, année)
# ---------------------------------------------------------------------------
def bornes(type_cloture: str, jour: date) -> tuple[date, date]:
    """Premier et dernier jour de la période (jour, mois ou année) qui contient `jour`."""
    if type_cloture == "JOUR":
        return jour, jour
    if type_cloture == "MOIS":
        return jour.replace(day=1), jour.replace(day=calendar.monthrange(jour.year, jour.month)[1])
    if type_cloture == "ANNEE":
        return date(jour.year, 1, 1), date(jour.year, 12, 31)
    raise ErreurMetier("Type de clôture inconnu.")


def cloturer_periode(utilisateur, point_de_vente, type_cloture: str, jour: date, request=None) -> Cloture:
    """
    Verrouille une période. On ne stocke AUCUN chiffre : la clôture interdit
    simplement toute nouvelle opération ou annulation dans la période, ce qui
    rend ses bilans définitifs (ils restent recalculés, mais ne peuvent plus changer).
    """
    du, au = bornes(type_cloture, jour)
    aujourd_hui = timezone.localdate()
    if du > aujourd_hui:
        raise ErreurMetier("On ne peut pas clôturer une période qui n'a pas commencé.")
    if type_cloture != "JOUR" and au > aujourd_hui:
        raise ErreurMetier("Ce mois ou cette année n'est pas terminé : clôturez-le après son dernier jour.")
    if Cloture.objects.filter(
        point_de_vente=point_de_vente, type=type_cloture, date_debut=du, statut=StatutCloture.CLOTUREE
    ).exists():
        raise ErreurMetier("Cette période est déjà clôturée.")
    ouvertes = SessionCaisse.objects.filter(point_de_vente=point_de_vente, statut=StatutSession.OUVERTE)
    if ouvertes.exists():
        noms = ", ".join(sorted({s.employe.get_full_name() or s.employe.username for s in ouvertes}))
        raise ErreurMetier(f"Des caisses sont encore ouvertes ({noms}) : elles doivent être clôturées d'abord.")

    with transaction.atomic():
        cloture = Cloture.objects.create(
            point_de_vente=point_de_vente, type=type_cloture, date_debut=du, date_fin=au, cloturee_par=utilisateur
        )
        journaliser(
            request,
            "CLOTURE_PERIODE",
            "clotures",
            cloture.pk,
            nouvelle={"type": type_cloture, "du": str(du), "au": str(au), "point_de_vente": point_de_vente.pk},
        )
    return cloture


def rouvrir_periode(cloture: Cloture, utilisateur, motif: str, request=None) -> Cloture:
    """Réouverture exceptionnelle, toujours motivée et tracée."""
    motif = (motif or "").strip()
    if len(motif) < 5:
        raise ErreurMetier("Indiquez le motif de la réouverture (5 caractères minimum).")
    if cloture.statut != StatutCloture.CLOTUREE:
        raise ErreurMetier("Cette clôture est déjà rouverte.")
    with transaction.atomic():
        cloture.statut = StatutCloture.ROUVERTE
        cloture.rouverte_par = utilisateur
        cloture.rouverte_le = timezone.now()
        cloture.motif_reouverture = motif
        cloture.save()
        journaliser(
            request,
            "REOUVERTURE_PERIODE",
            "clotures",
            cloture.pk,
            ancienne={"statut": "CLOTUREE"},
            nouvelle={"statut": "ROUVERTE", "motif": motif},
        )
    return cloture
