"""
Écarts de caisse :   écart = montant réel constaté − montant théorique   (doit être 0)

    écart > 0 : il y a PLUS que prévu (oubli de saisie d'une sortie, erreur de rendu…)
    écart < 0 : il MANQUE de l'argent

Seul le réel est stocké (table controles) ; le théorique est recalculé :
  - cash    : caisse théorique de la session (cash d'ouverture + ses opérations) ;
  - service : solde théorique du service dans le point de vente au moment du contrôle.
"""

from apps.caisse import calculs as calculs_caisse


def lignes_ecart(session) -> list[dict]:
    lignes = []
    for c in session.controles.select_related("service").order_by("service__ordre", "service__nom"):
        if c.service_id is None:
            theorique = calculs_caisse.caisse_session(session)
            cible, couleur = "Caisse (cash)", None
        else:
            theorique = calculs_caisse.solde_service(session.point_de_vente, c.service, jusqu_a=c.saisi_le)
            cible, couleur = c.service.nom, c.service.couleur
        lignes.append(
            {
                "service": c.service_id,
                "cible": cible,
                "couleur": couleur,
                "theorique": theorique,
                "reel": c.montant_reel,
                "ecart": c.montant_reel - theorique,
                "commentaire": c.commentaire,
            }
        )
    return lignes


def ecart_cash(session) -> int | None:
    return next((ligne["ecart"] for ligne in lignes_ecart(session) if ligne["service"] is None), None)
