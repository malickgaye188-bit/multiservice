"""
Tableau de bord en direct (administrateur, gérant).

Comme les bilans, tout est recalculé à chaque appel : React redemande la
situation toutes les N secondes (réglage TABLEAU_DE_BORD_RAFRAICHISSEMENT_SECONDES).

Comparaison « à la même heure hier » : on compare aujourd'hui de minuit à
maintenant avec hier de minuit à la même heure, pour ne pas comparer une
journée commencée à une journée entière.
"""

from datetime import timedelta

from django.conf import settings
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.caisse import calculs as calculs_caisse
from apps.caisse.models import Operation, SessionCaisse, StatutOperation, StatutSession
from apps.caisse.serializers import OperationSerializer
from apps.controle.alertes import verifier_prets_en_retard
from apps.controle.models import Alerte, NiveauAlerte
from apps.controle.views import AlerteSerializer
from apps.credits.calculs import prets_avec_soldes, statut_pret
from apps.credits.models import Pret
from apps.referentiel.models import PointDeVente, Service

from . import calculs
from .periodes import periode


def _filtre_pdv(qs, pdv, champ="point_de_vente"):
    return qs.filter(**{champ: pdv}) if pdv else qs


def etat_solde(solde: int, seuil: int) -> str:
    if solde < 0:
        return "NEGATIF"
    if seuil and solde < seuil:
        return "BAS"
    return "OK"


def caisses_ouvertes(pdv) -> list[dict]:
    sessions = _filtre_pdv(
        SessionCaisse.objects.filter(statut=StatutSession.OUVERTE).select_related("employe", "point_de_vente"), pdv
    ).annotate(
        nombre=Count("operations", filter=Q(operations__statut=StatutOperation.VALIDEE)),
        commissions=Coalesce(Sum("operations__commission", filter=Q(operations__statut=StatutOperation.VALIDEE)), 0),
    )
    return [
        {
            "session": s.id,
            "employe": s.employe_id,
            "employe_nom": s.employe.get_full_name() or s.employe.username,
            "point_de_vente_nom": s.point_de_vente.nom,
            "ouverte_le": s.ouverte_le,
            "caisse_ouverture": s.caisse_ouverture,
            "caisse_theorique": calculs_caisse.caisse_session(s),
            "nombre": s.nombre,
            "commissions": s.commissions,
        }
        for s in sessions.order_by("ouverte_le")
    ]


def credits(pdv) -> dict:
    prets = prets_avec_soldes(_filtre_pdv(Pret.objects.select_related("operation"), pdv, "client__point_de_vente"))
    total, en_retard, montant_retard = 0, 0, 0
    for p in prets:
        total += p.reste
        if statut_pret(p) == "EN_RETARD":
            en_retard += 1
            montant_retard += p.reste
    return {"total_du": total, "prets_en_retard": en_retard, "montant_en_retard": montant_retard}


def situation(pdv) -> dict:
    maintenant = timezone.now()
    aujourd_hui = timezone.localdate(maintenant)
    verifier_prets_en_retard(pdv)

    jour = periode("aujourdhui", aujourd_hui)
    operations = calculs.operations_de(jour, pdv)
    t = calculs.totaux(operations)
    hier = _filtre_pdv(
        Operation.objects.filter(
            date_operation__gte=calculs_caisse.debut_du_jour(aujourd_hui - timedelta(days=1)),
            date_operation__lt=maintenant - timedelta(days=1),
        ),
        pdv,
    )
    t_hier = calculs.totaux(hier)

    pdvs = [pdv] if pdv else list(PointDeVente.objects.filter(actif=True))
    soldes = []
    for s in Service.objects.filter(actif=True).order_by("ordre", "nom"):
        solde = sum(calculs_caisse.solde_service(p, s) for p in pdvs)
        soldes.append(
            {
                "service": s.id,
                "nom": s.nom,
                "couleur": s.couleur,
                "solde": solde,
                "seuil_alerte": s.seuil_alerte_solde,
                "etat": etat_solde(solde, s.seuil_alerte_solde),
            }
        )

    alertes = _filtre_pdv(Alerte.objects.filter(traitee=False).select_related("point_de_vente", "pret"), pdv)
    dernieres = operations.select_related("service", "employe", "annulee_par", "point_de_vente").order_by(
        "-date_operation"
    )[:10]

    return {
        "point_de_vente": {"id": pdv.id, "nom": pdv.nom} if pdv else None,
        "aujourdhui": t,
        "hier_meme_heure": {
            "benefice": t_hier["benefice"],
            "volume": t_hier["volume"],
            "nombre": t_hier["nombre"],
            "variation_benefice": calculs.variation(t["benefice"], t_hier["benefice"]),
        },
        "caisse": sum(calculs_caisse.caisse_point_de_vente(p) for p in pdvs),
        "soldes": soldes,
        "caisses_ouvertes": caisses_ouvertes(pdv),
        "par_employe": calculs.par_employe(operations, jour, pdv, t["benefice"]),
        "dernieres_operations": OperationSerializer(dernieres, many=True).data,
        "alertes": {
            **_compteurs(pdv),
            "dernieres": AlerteSerializer(alertes.order_by("-cree_le")[:5], many=True).data,
        },
        "credits": credits(pdv),
        "rafraichissement_secondes": settings.TABLEAU_DE_BORD_RAFRAICHISSEMENT_SECONDES,
        "calcule_le": maintenant,
    }


def _compteurs(pdv) -> dict:
    qs = _filtre_pdv(Alerte.objects.filter(traitee=False), pdv)
    return {"a_traiter": qs.count(), "critiques": qs.filter(niveau=NiveauAlerte.CRITIQUE).count()}
