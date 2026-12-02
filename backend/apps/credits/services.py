"""
Règles métier des crédits clients.

Un prêt fait SORTIR du cash de la caisse (ce n'est pas une dépense : l'argent
doit revenir). Un remboursement le fait RENTRER. Les deux sont enregistrés
dans le registre des opérations (types PRET et REMBOURSEMENT), rattachés à la
session de caisse de l'employé, puis complétés par les tables prets et
remboursements (quel client, quelle échéance, quel prêt).
"""

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit.services import journaliser
from apps.caisse import calculs as calculs_caisse
from apps.caisse.erreurs import ConfirmationRequise, ErreurMetier
from apps.caisse.models import Operation, SessionCaisse, StatutOperation, TypeOperation
from apps.caisse.services import annuler_operation, session_ouverte
from apps.controle.services import verifier_periode_ouverte

from . import calculs
from .models import Client, Pret, Remboursement


def _operation_existante(cle, utilisateur, type_op):
    """Double envoi : renvoie l'opération déjà enregistrée avec cette clé, sinon None."""
    deja = Operation.objects.filter(cle_idempotence=cle).first()
    if deja is None:
        return None
    if deja.employe_id != utilisateur.pk or deja.type != type_op:
        raise ErreurMetier("Clé d'opération déjà utilisée.")
    return deja


def _session_verrouillee(utilisateur) -> SessionCaisse:
    session = session_ouverte(utilisateur)
    if session is None:
        raise ErreurMetier("Ouvrez d'abord votre caisse.")
    session = SessionCaisse.objects.select_for_update().get(pk=session.pk)
    verifier_periode_ouverte(session.point_de_vente, timezone.localdate())
    return session


def _creer_operation(cle, session, utilisateur, type_op, montant, reference=""):
    with transaction.atomic():  # point de sauvegarde (envois simultanés)
        return Operation.objects.create(
            cle_idempotence=cle,
            point_de_vente=session.point_de_vente,
            session_caisse=session,
            employe=utilisateur,
            type=type_op,
            montant=montant,
            reference=reference,
        )


@transaction.atomic
def accorder_pret(utilisateur, donnees: dict, request=None) -> tuple[Pret, bool]:
    """Renvoie (prêt, créé ?) ; créé = False en cas de double envoi."""
    cle = donnees["cle_idempotence"]
    if deja := _operation_existante(cle, utilisateur, TypeOperation.PRET):
        return deja.pret, False

    session = _session_verrouillee(utilisateur)
    pdv = session.point_de_vente
    montant = donnees["montant"]

    # Client existant (de CE point de vente) ou nouveau client.
    if donnees.get("client"):
        client = donnees["client"]
        if client.point_de_vente_id != pdv.id:
            raise ErreurMetier("Ce client n'appartient pas à votre point de vente.")
    else:
        nouveau = donnees["nouveau_client"]
        if (
            nouveau.get("telephone")
            and Client.objects.filter(point_de_vente=pdv, telephone=nouveau["telephone"]).exists()
        ):
            raise ErreurMetier("Un client avec ce numéro existe déjà : choisissez-le dans la liste.")
        client = Client.objects.create(point_de_vente=pdv, nom=nouveau["nom"], telephone=nouveau.get("telephone", ""))
        journaliser(request, "CREATION", "clients", client.pk, nouvelle={"nom": client.nom})

    if not donnees.get("confirme"):
        avertissements = []
        caisse_apres = calculs_caisse.caisse_session(session) - montant
        if caisse_apres < 0:
            avertissements.append(f"Votre caisse deviendrait négative ({caisse_apres:,} F CFA).".replace(",", " "))
        deja_du = calculs.reste_du_client(client)
        if deja_du > 0:
            avertissements.append(f"{client.nom} doit déjà {deja_du:,} F CFA.".replace(",", " "))
        if avertissements:
            raise ConfirmationRequise(avertissements)

    try:
        operation = _creer_operation(cle, session, utilisateur, TypeOperation.PRET, montant)
    except IntegrityError:
        if deja := _operation_existante(cle, utilisateur, TypeOperation.PRET):
            return deja.pret, False
        raise
    pret = Pret.objects.create(
        client=client, operation=operation, date_echeance=donnees.get("date_echeance"), note=donnees.get("note", "")
    )
    journaliser(
        request,
        "CREATION",
        "prets",
        pret.pk,
        nouvelle={"client": client.pk, "montant": montant, "echeance": str(pret.date_echeance or "")},
    )
    return pret, True


@transaction.atomic
def rembourser(utilisateur, pret: Pret, donnees: dict, request=None) -> tuple[Remboursement, bool]:
    cle = donnees["cle_idempotence"]
    if deja := _operation_existante(cle, utilisateur, TypeOperation.REMBOURSEMENT):
        return deja.remboursement, False

    session = _session_verrouillee(utilisateur)
    # Verrou sur le prêt : deux remboursements simultanés ne peuvent pas
    # dépasser ensemble le reste dû.
    pret = Pret.objects.select_for_update().select_related("client", "operation").get(pk=pret.pk)
    if pret.client.point_de_vente_id != session.point_de_vente_id:
        raise ErreurMetier("Ce prêt n'appartient pas à votre point de vente.")
    if pret.operation.statut == StatutOperation.ANNULEE:
        raise ErreurMetier("Ce prêt a été annulé.")

    reste = calculs.reste_du_pret(pret)
    montant = donnees["montant"]
    if reste == 0:
        raise ErreurMetier("Ce prêt est déjà entièrement remboursé.")
    if montant > reste:
        raise ErreurMetier(f"Le remboursement ({montant:,} F) dépasse le reste dû ({reste:,} F CFA).".replace(",", " "))

    try:
        operation = _creer_operation(cle, session, utilisateur, TypeOperation.REMBOURSEMENT, montant)
    except IntegrityError:
        if deja := _operation_existante(cle, utilisateur, TypeOperation.REMBOURSEMENT):
            return deja.remboursement, False
        raise
    remboursement = Remboursement.objects.create(pret=pret, operation=operation)
    journaliser(
        request,
        "CREATION",
        "remboursements",
        remboursement.pk,
        nouvelle={"pret": pret.pk, "montant": montant, "reste_avant": reste, "reste_apres": reste - montant},
    )
    return remboursement, True


@transaction.atomic
def annuler_pret(pret: Pret, utilisateur, motif: str, request=None) -> Pret:
    """Un prêt qui a déjà reçu des remboursements ne s'annule pas : annulez-les d'abord."""
    pret = Pret.objects.select_for_update().get(pk=pret.pk)
    if pret.remboursements.filter(operation__statut=StatutOperation.VALIDEE).exists():
        raise ErreurMetier("Ce prêt a des remboursements : annulez-les d'abord.")
    annuler_operation(pret.operation, utilisateur, motif, request, depuis_fiche_credit=True)
    return pret


@transaction.atomic
def annuler_remboursement(remboursement: Remboursement, utilisateur, motif: str, request=None) -> Remboursement:
    """Le montant redevient dû par le client."""
    annuler_operation(remboursement.operation, utilisateur, motif, request, depuis_fiche_credit=True)
    return remboursement
