"""
Bilans automatiques.

RÈGLE D'OR : un bilan n'est JAMAIS saisi ni stocké. Il est recalculé à chaque
demande à partir du registre des opérations (opérations annulées exclues).

    Bénéfice d'une période = somme des commissions de la période
    (les dépenses de la boutique ne sont pas encore gérées)

Un bilan contient :
  - les totaux de la période (nombre, dépôts, retraits, commissions, prêts…) ;
  - le détail par service (volume, commissions, part du bénéfice) ;
  - le détail par employé (opérations, commissions, écarts de caisse) ;
  - la série jour par jour (pour les graphiques) ;
  - la situation en fin de période (caisse et soldes théoriques) ;
  - la comparaison avec la période précédente.
"""

from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from apps.caisse import calculs as calculs_caisse
from apps.caisse.models import Operation, SessionCaisse, StatutOperation, StatutSession, TypeOperation
from apps.controle.calculs import lignes_ecart
from apps.referentiel.models import PointDeVente, Service

from .periodes import Periode, periode_precedente

V = Q(statut=StatutOperation.VALIDEE)


def _somme(type_op):
    return Coalesce(Sum("montant", filter=V & Q(type=type_op)), 0)


AGREGATS = {
    "nombre": Count("id", filter=V),
    "annulees": Count("id", filter=Q(statut=StatutOperation.ANNULEE)),
    "depots": _somme(TypeOperation.DEPOT),
    "retraits": _somme(TypeOperation.RETRAIT),
    "commissions": Coalesce(Sum("commission", filter=V), 0),
    "prets": _somme(TypeOperation.PRET),
    "remboursements": _somme(TypeOperation.REMBOURSEMENT),
    "approvisionnements": _somme(TypeOperation.APPROVISIONNEMENT),
    "rapatriements": _somme(TypeOperation.RAPATRIEMENT),
}


def operations_de(periode: Periode, point_de_vente=None):
    """Opérations dont la date tombe dans la période (bornes à minuit, heure de Dakar)."""
    qs = Operation.objects.filter(
        date_operation__gte=calculs_caisse.debut_du_jour(periode.du),
        date_operation__lt=calculs_caisse.debut_du_jour(periode.au + timedelta(days=1)),
    )
    return qs.filter(point_de_vente=point_de_vente) if point_de_vente else qs


def totaux(operations) -> dict:
    t = operations.aggregate(**AGREGATS)
    t["volume"] = t["depots"] + t["retraits"]
    t["benefice"] = t["commissions"]
    return t


def pourcentage(partie: int, total: int) -> float:
    return round(100 * partie / total, 1) if total else 0.0


def variation(actuel: int, precedent: int) -> float | None:
    """Évolution en % ; None si la période précédente est à 0 (pas de base de comparaison)."""
    return round(100 * (actuel - precedent) / precedent, 1) if precedent else None


def par_service(operations, benefice_total: int) -> list[dict]:
    lignes = (
        operations.filter(service__isnull=False)
        .values("service", "service__nom", "service__couleur", "service__ordre")
        .annotate(**{k: AGREGATS[k] for k in ("nombre", "annulees", "depots", "retraits", "commissions")})
        .order_by("service__ordre", "service__nom")
    )
    resultat = []
    for ligne in lignes:
        resultat.append(
            {
                "service": ligne["service"],
                "nom": ligne["service__nom"],
                "couleur": ligne["service__couleur"],
                "nombre": ligne["nombre"],
                "annulees": ligne["annulees"],
                "depots": ligne["depots"],
                "retraits": ligne["retraits"],
                "volume": ligne["depots"] + ligne["retraits"],
                "commissions": ligne["commissions"],
                "part_benefice": pourcentage(ligne["commissions"], benefice_total),
            }
        )
    # Classement : le service qui rapporte le plus en premier.
    return sorted(resultat, key=lambda x: -x["commissions"])


def ecarts_par_employe(periode: Periode, point_de_vente=None) -> dict[int, dict]:
    """Somme des écarts des caisses clôturées pendant la période, par employé."""
    sessions = SessionCaisse.objects.filter(
        statut=StatutSession.CLOTUREE,
        fermee_le__gte=calculs_caisse.debut_du_jour(periode.du),
        fermee_le__lt=calculs_caisse.debut_du_jour(periode.au + timedelta(days=1)),
    )
    if point_de_vente:
        sessions = sessions.filter(point_de_vente=point_de_vente)
    resultat: dict[int, dict] = {}
    for s in sessions.select_related("point_de_vente"):
        lignes = lignes_ecart(s)
        r = resultat.setdefault(s.employe_id, {"ecart_cash": 0, "nb_ecarts": 0, "clotures": 0})
        r["clotures"] += 1
        r["ecart_cash"] += sum(ligne["ecart"] for ligne in lignes if ligne["service"] is None)
        r["nb_ecarts"] += sum(1 for ligne in lignes if ligne["ecart"] != 0)
    return resultat


def par_employe(operations, periode: Periode, point_de_vente, benefice_total: int) -> list[dict]:
    lignes = operations.values("employe", "employe__first_name", "employe__last_name", "employe__username").annotate(
        **{k: AGREGATS[k] for k in ("nombre", "annulees", "depots", "retraits", "commissions", "prets")}
    )
    ecarts = ecarts_par_employe(periode, point_de_vente)
    resultat = []
    for ligne in lignes:
        e = ecarts.get(ligne["employe"], {"ecart_cash": 0, "nb_ecarts": 0, "clotures": 0})
        nom = f"{ligne['employe__first_name']} {ligne['employe__last_name']}".strip() or ligne["employe__username"]
        resultat.append(
            {
                "employe": ligne["employe"],
                "nom": nom,
                "nombre": ligne["nombre"],
                "annulees": ligne["annulees"],
                "volume": ligne["depots"] + ligne["retraits"],
                "commissions": ligne["commissions"],
                "prets": ligne["prets"],
                "part_benefice": pourcentage(ligne["commissions"], benefice_total),
                **e,
            }
        )
    return sorted(resultat, key=lambda x: -x["commissions"])


def par_jour(operations, periode: Periode) -> list[dict]:
    """Une ligne par jour de la période, y compris les jours sans opération (à 0)."""
    lignes = {
        ligne["jour"]: ligne
        for ligne in operations.annotate(jour=TruncDate("date_operation", tzinfo=timezone.get_current_timezone()))
        .values("jour")
        .annotate(**{k: AGREGATS[k] for k in ("nombre", "depots", "retraits", "commissions")})
    }
    serie = []
    jour = periode.du
    while jour <= periode.au:
        ligne = lignes.get(jour, {})
        serie.append(
            {
                "jour": jour,
                "nombre": ligne.get("nombre", 0),
                "volume": ligne.get("depots", 0) + ligne.get("retraits", 0),
                "commissions": ligne.get("commissions", 0),
            }
        )
        jour += timedelta(days=1)
    return serie


def situation_fin(periode: Periode, point_de_vente=None) -> dict:
    """Caisse et soldes théoriques à la fin de la période (somme des points de vente si aucun n'est choisi)."""
    fin = calculs_caisse.debut_du_jour(periode.au + timedelta(days=1)) - timedelta(microseconds=1)
    fin = min(fin, timezone.now())
    pdvs = [point_de_vente] if point_de_vente else list(PointDeVente.objects.filter(actif=True))
    services = Service.objects.all()
    return {
        "caisse": sum(calculs_caisse.caisse_point_de_vente(p, jusqu_a=fin) for p in pdvs),
        "soldes": [
            {
                "service": s.id,
                "nom": s.nom,
                "couleur": s.couleur,
                "solde": sum(calculs_caisse.solde_service(p, s, jusqu_a=fin) for p in pdvs),
            }
            for s in services
        ],
    }


def bilan(periode: Periode, point_de_vente=None) -> dict:
    operations = operations_de(periode, point_de_vente)
    t = totaux(operations)
    precedente = periode_precedente(periode)
    t_prec = totaux(operations_de(precedente, point_de_vente))
    return {
        "periode": {"code": periode.code, "du": periode.du, "au": periode.au, "libelle": periode.libelle},
        "point_de_vente": {"id": point_de_vente.id, "nom": point_de_vente.nom} if point_de_vente else None,
        "totaux": t,
        "par_service": par_service(operations, t["benefice"]),
        "par_employe": par_employe(operations, periode, point_de_vente, t["benefice"]),
        "par_jour": par_jour(operations, periode),
        "situation_fin": situation_fin(periode, point_de_vente),
        "comparaison": {
            "periode": {"du": precedente.du, "au": precedente.au},
            "totaux": t_prec,
            "variation_benefice": variation(t["benefice"], t_prec["benefice"]),
            "variation_volume": variation(t["volume"], t_prec["volume"]),
            "ecart_benefice": t["benefice"] - t_prec["benefice"],
        },
        "calcule_le": timezone.now(),
    }
