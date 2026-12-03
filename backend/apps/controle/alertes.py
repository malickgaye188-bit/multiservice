"""
Alertes automatiques pour l'administrateur et le gérant.

Une alerte est un SIGNAL (« regardez ceci »), pas un chiffre : contrairement aux
bilans, elle est donc enregistrée, avec qui l'a traitée et quand.

    ECART_CAISSE          à la clôture d'une caisse (voir caisse.services.cloturer_session)
    MONTANT_INHABITUEL    opération au-dessus du seuil de confirmation du service
    SOLDE_BAS             solde théorique d'un service passé sous son seuil d'alerte
    ANNULATIONS_REPETEES  trop d'opérations d'un même employé annulées dans la journée
    PRET_EN_RETARD        prêt non soldé dont la date d'échéance est dépassée

Pour éviter d'inonder l'écran, on ne recrée pas une alerte identique tant que
la précédente n'a pas été traitée (solde bas, annulations), ou jamais (prêt en retard).
"""

from django.conf import settings
from django.utils import timezone

from apps.caisse import calculs as calculs_caisse
from apps.caisse.models import Operation, StatutOperation

from .models import Alerte, NiveauAlerte, TypeAlerte


def _f(montant: int) -> str:
    signe = "−" if montant < 0 else ""
    return f"{signe}{abs(montant):,} F CFA".replace(",", " ")


def _nom(utilisateur) -> str:
    return utilisateur.get_full_name() or utilisateur.username


def apres_operation(op: Operation) -> list[Alerte]:
    """À appeler juste après l'enregistrement d'une opération sur un service."""
    creees = []
    service, pdv = op.service, op.point_de_vente
    if service is None:
        return creees

    if op.montant > service.seuil_confirmation:
        creees.append(
            Alerte.objects.create(
                point_de_vente=pdv,
                type=TypeAlerte.MONTANT_INHABITUEL,
                niveau=NiveauAlerte.ATTENTION,
                message=(
                    f"{op.get_type_display()} {service.nom} de {_f(op.montant)} par {_nom(op.employe)} "
                    f"(seuil {_f(service.seuil_confirmation)})."
                ),
                operation=op,
                service=service,
                employe=op.employe,
            )
        )

    if service.seuil_alerte_solde > 0:
        solde = calculs_caisse.solde_service(pdv, service)
        deja = Alerte.objects.filter(
            point_de_vente=pdv, service=service, type=TypeAlerte.SOLDE_BAS, traitee=False
        ).exists()
        if solde < service.seuil_alerte_solde and not deja:
            creees.append(
                Alerte.objects.create(
                    point_de_vente=pdv,
                    type=TypeAlerte.SOLDE_BAS,
                    niveau=NiveauAlerte.CRITIQUE if solde < 0 else NiveauAlerte.ATTENTION,
                    message=(
                        f"Solde {service.nom} bas : {_f(solde)} (seuil {_f(service.seuil_alerte_solde)}). "
                        "Pensez à approvisionner."
                    ),
                    service=service,
                    operation=op,
                )
            )
    return creees


def apres_annulation(op: Operation) -> Alerte | None:
    """Trop d'annulations le même jour pour un même employé -> une alerte (une seule tant qu'elle n'est pas traitée)."""
    maximum = settings.ALERTE_ANNULATIONS_MAX
    debut = calculs_caisse.debut_du_jour(timezone.localdate())
    nombre = Operation.objects.filter(
        employe=op.employe, statut=StatutOperation.ANNULEE, date_operation__gte=debut
    ).count()
    if nombre < maximum:
        return None
    deja = Alerte.objects.filter(
        employe=op.employe, type=TypeAlerte.ANNULATIONS_REPETEES, traitee=False, cree_le__gte=debut
    ).exists()
    if deja:
        return None
    return Alerte.objects.create(
        point_de_vente=op.point_de_vente,
        type=TypeAlerte.ANNULATIONS_REPETEES,
        niveau=NiveauAlerte.ATTENTION,
        message=f"{nombre} opérations de {_nom(op.employe)} annulées aujourd'hui.",
        employe=op.employe,
        operation=op,
    )


def verifier_prets_en_retard(point_de_vente=None) -> int:
    """
    Crée une alerte (une seule fois par prêt) pour chaque prêt en retard.
    Appelée à l'ouverture du tableau de bord et de la liste des alertes, et par la
    commande `verifier_alertes` (à planifier chaque matin en production).
    """
    from apps.credits.calculs import prets_avec_soldes, statut_pret
    from apps.credits.models import Pret

    qs = Pret.objects.filter(date_echeance__lt=timezone.localdate()).exclude(
        pk__in=Alerte.objects.filter(type=TypeAlerte.PRET_EN_RETARD, pret__isnull=False).values("pret_id")
    )
    if point_de_vente is not None:
        qs = qs.filter(client__point_de_vente=point_de_vente)
    creees = 0
    for pret in prets_avec_soldes(qs.select_related("client", "operation")):
        if statut_pret(pret) != "EN_RETARD":
            continue
        Alerte.objects.create(
            point_de_vente=pret.client.point_de_vente,
            type=TypeAlerte.PRET_EN_RETARD,
            niveau=NiveauAlerte.ATTENTION,
            message=(
                f"Prêt de {pret.client.nom} en retard : reste dû {_f(pret.reste)}, "
                f"échéance du {pret.date_echeance:%d/%m/%Y}."
            ),
            pret=pret,
            employe=pret.operation.employe,
        )
        creees += 1
    return creees
