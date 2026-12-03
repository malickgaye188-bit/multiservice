"""
Règles métier de la caisse : ouvrir une session, enregistrer une opération,
l'annuler. Les vues HTTP ne font qu'appeler ces fonctions.

Toutes les fonctions s'exécutent dans une transaction de base de données :
soit tout est enregistré (opération + journal d'audit), soit rien.
"""

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit.services import journaliser
from apps.controle import alertes
from apps.controle.calculs import lignes_ecart
from apps.controle.models import Alerte, Controle, NiveauAlerte, TypeAlerte
from apps.controle.services import verifier_periode_ouverte

from . import calculs
from .erreurs import ConfirmationRequise, ErreurMetier
from .models import (
    TYPES_AVEC_COMMISSION,
    Operation,
    SessionCaisse,
    StatutOperation,
    StatutSession,
    TypeOperation,
)

# Types saisis à cette étape. Prêts et remboursements passent par leur propre
# parcours (étape 4) pour être rattachés à un client.
TYPES_GUICHET = {TypeOperation.DEPOT, TypeOperation.RETRAIT}
TYPES_ADMIN = {TypeOperation.APPROVISIONNEMENT, TypeOperation.RAPATRIEMENT}


def instantane_operation(op: Operation) -> dict:
    """Valeurs d'une opération conservées dans le journal d'audit."""
    return {
        "type": op.type,
        "service": op.service_id,
        "montant": op.montant,
        "commission": op.commission,
        "reference": op.reference,
        "statut": op.statut,
        "motif_annulation": op.motif_annulation,
    }


def session_ouverte(utilisateur) -> SessionCaisse | None:
    return SessionCaisse.objects.filter(employe=utilisateur, statut=StatutSession.OUVERTE).first()


@transaction.atomic
def ouvrir_session(utilisateur, caisse_ouverture: int, point_de_vente=None, request=None) -> SessionCaisse:
    if session_ouverte(utilisateur):
        raise ErreurMetier("Vous avez déjà une caisse ouverte.")
    pdv = utilisateur.point_de_vente or point_de_vente
    if pdv is None:
        raise ErreurMetier("Choisissez le point de vente de la caisse.")
    verifier_periode_ouverte(pdv, timezone.localdate())
    session = SessionCaisse.objects.create(point_de_vente=pdv, employe=utilisateur, caisse_ouverture=caisse_ouverture)
    journaliser(request, "OUVERTURE_CAISSE", "sessions_caisse", session.pk, nouvelle={"caisse": caisse_ouverture})
    return session


@transaction.atomic
def enregistrer_operation(utilisateur, donnees: dict, request=None) -> tuple[Operation, bool]:
    """
    Enregistre une opération. Renvoie (opération, créée ?).
    créée = False si c'est un DOUBLE ENVOI (même clé d'idempotence) :
    on renvoie alors l'opération déjà enregistrée, sans rien créer.
    """
    cle = donnees["cle_idempotence"]
    deja = Operation.objects.filter(cle_idempotence=cle).first()
    if deja:
        if deja.employe_id != utilisateur.pk:
            raise ErreurMetier("Clé d'opération déjà utilisée.")
        return deja, False

    type_op = donnees["type"]
    service = donnees["service"]
    montant = donnees["montant"]
    commission = donnees.get("commission", 0) if type_op in TYPES_AVEC_COMMISSION else 0

    # --- Qui peut saisir quoi -------------------------------------------------
    if type_op in TYPES_ADMIN:
        if not utilisateur.est_admin:
            raise ErreurMetier("Seul l'administrateur approvisionne ou rapatrie un service.")
        session = None
        pdv = donnees.get("point_de_vente") or utilisateur.point_de_vente
        if pdv is None:
            raise ErreurMetier("Choisissez le point de vente.")
    elif type_op in TYPES_GUICHET:
        session = session_ouverte(utilisateur)
        if session is None:
            raise ErreurMetier("Ouvrez d'abord votre caisse.")
        # Verrou sur la session : deux saisies simultanées du même employé
        # sont traitées l'une après l'autre (calcul de caisse fiable).
        session = SessionCaisse.objects.select_for_update().get(pk=session.pk)
        pdv = session.point_de_vente
    else:
        raise ErreurMetier("Type d'opération non pris en charge ici.")

    # --- Contrôles -------------------------------------------------------------
    if not service.actif:
        raise ErreurMetier(f"Le service {service.nom} est désactivé.")
    maintenant = timezone.now()
    verifier_periode_ouverte(pdv, timezone.localdate(maintenant))

    if not donnees.get("confirme"):
        avertissements = []
        if montant > service.seuil_confirmation:
            avertissements.append(
                f"Montant élevé ({montant:,} F CFA) : vérifiez-le avant de confirmer.".replace(",", " ")
            )
        solde_apres = calculs.solde_service(pdv, service) + {
            TypeOperation.DEPOT: -montant,
            TypeOperation.RAPATRIEMENT: -montant,
        }.get(type_op, montant)
        if solde_apres < 0:
            avertissements.append(
                f"Le solde {service.nom} deviendrait négatif ({solde_apres:,} F CFA).".replace(",", " ")
            )
        if type_op == TypeOperation.APPROVISIONNEMENT:
            caisse_apres = calculs.caisse_point_de_vente(pdv) - montant
            if caisse_apres < 0:
                avertissements.append(
                    f"La caisse du point de vente deviendrait négative ({caisse_apres:,} F CFA).".replace(",", " ")
                )
        if session is not None and type_op == TypeOperation.RETRAIT:
            caisse_apres = calculs.caisse_session(session) - montant + commission
            if caisse_apres < 0:
                avertissements.append(f"Votre caisse deviendrait négative ({caisse_apres:,} F CFA).".replace(",", " "))
        if avertissements:
            raise ConfirmationRequise(avertissements)

    # --- Enregistrement --------------------------------------------------------
    try:
        with transaction.atomic():  # point de sauvegarde, au cas où deux envois arrivent en même temps
            op = Operation.objects.create(
                cle_idempotence=cle,
                point_de_vente=pdv,
                session_caisse=session,
                employe=utilisateur,
                service=service,
                type=type_op,
                montant=montant,
                commission=commission,
                reference=donnees.get("reference", ""),
                telephone_client=donnees.get("telephone_client", ""),
                date_operation=maintenant,
            )
    except IntegrityError:
        deja = Operation.objects.filter(cle_idempotence=cle, employe=utilisateur).first()
        if deja:
            return deja, False
        raise
    journaliser(request, "CREATION", "operations", op.pk, nouvelle=instantane_operation(op))
    alertes.apres_operation(op)
    return op, True


@transaction.atomic
def annuler_operation(
    operation: Operation, utilisateur, motif: str, request=None, depuis_fiche_credit: bool = False
) -> Operation:
    """
    Annulation motivée : l'opération reste visible mais sort de tous les calculs.
    Les prêts et remboursements s'annulent depuis leur propre parcours
    (depuis_fiche_credit=True), qui vérifie d'abord leurs règles propres.
    """
    op = Operation.objects.select_for_update().get(pk=operation.pk)
    if op.statut == StatutOperation.ANNULEE:
        raise ErreurMetier("Cette opération est déjà annulée.")
    motif = (motif or "").strip()
    if len(motif) < 5:
        raise ErreurMetier("Indiquez un motif d'annulation (5 caractères minimum).")
    if op.type in (TypeOperation.PRET, TypeOperation.REMBOURSEMENT) and not depuis_fiche_credit:
        raise ErreurMetier("Un prêt ou un remboursement s'annule depuis la fiche du client.")
    verifier_periode_ouverte(op.point_de_vente, timezone.localtime(op.date_operation).date())

    avant = instantane_operation(op)
    op.statut = StatutOperation.ANNULEE
    op.annulee_par = utilisateur
    op.annulee_le = timezone.now()
    op.motif_annulation = motif
    op.save()
    journaliser(request, "ANNULATION", "operations", op.pk, ancienne=avant, nouvelle=instantane_operation(op))
    alertes.apres_annulation(op)
    return op


@transaction.atomic
def cloturer_session(utilisateur, cash_compte: int, soldes: list[dict], commentaire: str = "", request=None):
    """
    Clôture de caisse par l'employé :
      1. il saisit le cash qu'il a COMPTÉ et, s'il les a relevés, les soldes réels des services ;
      2. on enregistre ces constats (table controles) et on ferme la session ;
      3. on calcule les écarts ; tout écart non nul crée une alerte pour l'administrateur.
    Renvoie (session, lignes d'écart).
    """
    session = session_ouverte(utilisateur)
    if session is None:
        raise ErreurMetier("Aucune caisse ouverte à clôturer.")
    session = SessionCaisse.objects.select_for_update().get(pk=session.pk)

    services_vus = set()
    for ligne in soldes:
        service = ligne["service"]
        if service.pk in services_vus:
            raise ErreurMetier(f"Le service {service.nom} est saisi deux fois.")
        services_vus.add(service.pk)

    Controle.objects.create(
        session_caisse=session, service=None, montant_reel=cash_compte, commentaire=commentaire, saisi_par=utilisateur
    )
    for ligne in soldes:
        Controle.objects.create(
            session_caisse=session, service=ligne["service"], montant_reel=ligne["montant"], saisi_par=utilisateur
        )
    session.statut = StatutSession.CLOTUREE
    session.fermee_le = timezone.now()
    session.save(update_fields=["statut", "fermee_le"])

    lignes = lignes_ecart(session)
    nom = utilisateur.get_full_name() or utilisateur.username
    for ligne in lignes:
        if ligne["ecart"] == 0:
            continue
        signe = "+" if ligne["ecart"] > 0 else "−"
        montant = f"{abs(ligne['ecart']):,}".replace(",", " ")
        Alerte.objects.create(
            point_de_vente=session.point_de_vente,
            type=TypeAlerte.ECART_CAISSE,
            niveau=NiveauAlerte.CRITIQUE if ligne["ecart"] < 0 else NiveauAlerte.ATTENTION,
            message=f"Écart de {signe} {montant} F CFA sur {ligne['cible']} à la clôture de {nom}.",
            session_caisse=session,
            employe=utilisateur,
            service_id=ligne["service"],
        )
    journaliser(
        request,
        "CLOTURE_CAISSE",
        "sessions_caisse",
        session.pk,
        nouvelle={"ecarts": {ligne["cible"]: ligne["ecart"] for ligne in lignes}},
    )
    return session, lignes
