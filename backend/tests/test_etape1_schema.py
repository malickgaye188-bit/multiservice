"""
Étape 1 — Le schéma de base de données protège les règles essentielles,
indépendamment du code de l'application.
"""

import uuid

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from apps.audit.models import JournalAudit
from apps.caisse.models import EFFETS, Operation, SessionCaisse, StatutOperation, TypeOperation
from apps.comptes.models import Role, Utilisateur
from apps.referentiel.models import BaremeCommission, Service


def nouvelle_operation(pdv, employe, session, service, **kwargs):
    valeurs = dict(
        point_de_vente=pdv,
        employe=employe,
        session_caisse=session,
        service=service,
        type=TypeOperation.DEPOT,
        montant=50_000,
        commission=500,
    )
    valeurs.update(kwargs)
    return Operation.objects.create(**valeurs)


# ---------- Comptes ---------------------------------------------------------------


def test_superutilisateur_est_administrateur(db):
    u = Utilisateur.objects.create_superuser("chef", password="x-Motdepasse-1")
    assert u.role == Role.ADMIN and u.est_admin


def test_employe_sans_point_de_vente_refuse(db):
    with pytest.raises(IntegrityError):
        Utilisateur.objects.create_user("perdu", password="x-Motdepasse-1", role=Role.EMPLOYE)


def test_mot_de_passe_hache(pdv, settings):
    # Réglage de production (le conftest accélère le hachage pour les autres tests).
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
    u = Utilisateur.objects.create_user("hache", password="x-Motdepasse-1", role=Role.EMPLOYE, point_de_vente=pdv)
    assert u.password.startswith("pbkdf2_sha256$")
    assert "x-Motdepasse-1" not in u.password
    assert u.check_password("x-Motdepasse-1")


# ---------- Montants -------------------------------------------------------------


@pytest.mark.parametrize("montant", [0])
def test_montant_nul_refuse(pdv, employe, session, wave, montant):
    with pytest.raises(IntegrityError):
        nouvelle_operation(pdv, employe, session, wave, montant=montant)


def test_montant_negatif_refuse(pdv, employe, session, wave):
    with pytest.raises(IntegrityError):
        nouvelle_operation(pdv, employe, session, wave, montant=-5_000)


def test_commission_interdite_sur_un_pret(pdv, employe, session):
    with pytest.raises(IntegrityError):
        nouvelle_operation(pdv, employe, session, None, type=TypeOperation.PRET, commission=100)


def test_depot_sans_service_refuse(pdv, employe, session):
    with pytest.raises(IntegrityError):
        nouvelle_operation(pdv, employe, session, None)


def test_depot_sans_session_refuse(pdv, employe, wave):
    with pytest.raises(IntegrityError):
        nouvelle_operation(pdv, employe, None, wave)


# ---------- Double envoi -----------------------------------------------------------


def test_meme_cle_idempotence_refusee(pdv, employe, session, wave):
    cle = uuid.uuid4()
    nouvelle_operation(pdv, employe, session, wave, cle_idempotence=cle)
    with pytest.raises(IntegrityError):
        nouvelle_operation(pdv, employe, session, wave, cle_idempotence=cle)


# ---------- Registre en ajout seul -------------------------------------------------


def test_suppression_refusee_par_python(pdv, employe, session, wave):
    op = nouvelle_operation(pdv, employe, session, wave)
    with pytest.raises(ValidationError):
        op.delete()


def test_suppression_refusee_par_la_base(pdv, employe, session, wave):
    op = nouvelle_operation(pdv, employe, session, wave)
    with pytest.raises(IntegrityError, match="ajout seul"), transaction.atomic(), connection.cursor() as c:
        c.execute("DELETE FROM operations WHERE id = %s", [op.id])


def test_modification_du_montant_refusee_par_la_base(pdv, employe, session, wave):
    op = nouvelle_operation(pdv, employe, session, wave)
    with pytest.raises(IntegrityError, match="annulation"), transaction.atomic(), connection.cursor() as c:
        c.execute("UPDATE operations SET montant = 1 WHERE id = %s", [op.id])


def test_modification_refusee_par_python(pdv, employe, session, wave):
    op = nouvelle_operation(pdv, employe, session, wave)
    op.montant = 1
    with pytest.raises(ValidationError):
        op.save()


def test_annulation_motivee_autorisee_puis_figee(pdv, admin, employe, session, wave):
    op = nouvelle_operation(pdv, employe, session, wave)
    op.statut, op.annulee_par, op.annulee_le, op.motif_annulation = (
        StatutOperation.ANNULEE,
        admin,
        timezone.now(),
        "Erreur de montant",
    )
    op.save()
    op.refresh_from_db()
    assert op.statut == StatutOperation.ANNULEE
    assert op.effet_caisse == 0 and op.effet_service == 0  # sort des calculs
    with pytest.raises(IntegrityError, match="déjà annulée"), transaction.atomic(), connection.cursor() as c:
        c.execute("UPDATE operations SET motif_annulation = 'autre' WHERE id = %s", [op.id])


def test_annulation_sans_motif_refusee(pdv, admin, employe, session, wave):
    op = nouvelle_operation(pdv, employe, session, wave)
    op.statut, op.annulee_par, op.annulee_le = StatutOperation.ANNULEE, admin, timezone.now()
    with pytest.raises(IntegrityError):
        op.save()


# ---------- Effets (règles de calcul du cahier des charges) -------------------------


def test_effets_des_operations(pdv, employe, session, wave):
    depot = nouvelle_operation(pdv, employe, session, wave, montant=50_000, commission=500)
    retrait = nouvelle_operation(
        pdv, employe, session, wave, type=TypeOperation.RETRAIT, montant=20_000, commission=300
    )
    assert (depot.effet_caisse, depot.effet_service) == (50_500, -50_000)
    assert (retrait.effet_caisse, retrait.effet_service) == (-19_700, 20_000)
    assert set(EFFETS) == set(TypeOperation)  # chaque type a un effet défini


# ---------- Sessions -------------------------------------------------------------


def test_une_seule_session_ouverte_par_employe(pdv, employe, session):
    with pytest.raises(IntegrityError):
        SessionCaisse.objects.create(point_de_vente=pdv, employe=employe, caisse_ouverture=0)


# ---------- Barème ---------------------------------------------------------------


def test_bareme_calcul_entier(wave):
    b = BaremeCommission(service=wave, type_operation="DEPOT", montant_min=1, commission_fixe=50, taux_pour_10000=100)
    assert b.calculer(50_000) == 550
    assert b.calculer(333) == 53  # 50 + 3,33 arrondi à l'entier inférieur
    assert isinstance(b.calculer(333), int)


# ---------- Journal d'audit ------------------------------------------------------


def test_journal_audit_non_modifiable(admin):
    ligne = JournalAudit.objects.create(utilisateur=admin, action="TEST", objet_type="essai", objet_id="1")
    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as c:
        c.execute("UPDATE journal_audit SET action = 'X' WHERE id = %s", [ligne.id])
    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as c:
        c.execute("DELETE FROM journal_audit WHERE id = %s", [ligne.id])


# ---------- Données d'exemple ----------------------------------------------------


def test_donnees_exemple_idempotentes(db, settings):
    settings.DEBUG = True
    call_command("donnees_exemple")
    call_command("donnees_exemple")
    assert Service.objects.count() == 10
    assert Utilisateur.objects.filter(role=Role.EMPLOYE).count() == 2
    assert Utilisateur.objects.get(username="admin").est_admin
