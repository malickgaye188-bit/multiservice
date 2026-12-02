"""Données et outils communs aux tests : point de vente, comptes, Wave, connexion, saisie."""

import uuid

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.caisse.models import SessionCaisse
from apps.comptes import totp
from apps.comptes.models import Role, Utilisateur
from apps.referentiel.models import PointDeVente, Service, SoldeDepart


@pytest.fixture(autouse=True)
def hachage_rapide(settings):
    """
    En production, un mot de passe est haché avec PBKDF2 (1 million d'itérations :
    lent EXPRÈS, pour freiner les attaques). En test, on prend un hachage rapide
    pour que la suite s'exécute vite. Le vrai hachage est vérifié dans
    test_etape1_schema.py::test_mot_de_passe_hache.
    """
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def pdv(db):
    return PointDeVente.objects.create(nom="Boutique test")


@pytest.fixture
def admin(pdv):
    return Utilisateur.objects.create_user("admin_t", password="x-Motdepasse-1", role=Role.ADMIN)


@pytest.fixture
def employe(pdv):
    return Utilisateur.objects.create_user(
        "employe_t", password="x-Motdepasse-1", role=Role.EMPLOYE, point_de_vente=pdv
    )


@pytest.fixture
def wave(db):
    return Service.objects.create(nom="Wave", code="wave", couleur="#0EA5E9")


@pytest.fixture
def session(pdv, employe):
    return SessionCaisse.objects.create(
        point_de_vente=pdv, employe=employe, caisse_ouverture=100_000, ouverte_le=timezone.now()
    )


# ---------- Partagé par les tests des étapes 3 et suivantes ----------

MDP = "x-Motdepasse-1"


# ---------- Préparation ------------------------------------------------------------


@pytest.fixture
def depart(pdv, admin, wave):
    """Situation de départ du jeu de test : caisse 100 000 F, Wave 200 000 F."""
    aujourd_hui = timezone.localdate()
    SoldeDepart.objects.create(
        point_de_vente=pdv, service=None, montant=100_000, date_effet=aujourd_hui, cree_par=admin
    )
    SoldeDepart.objects.create(
        point_de_vente=pdv, service=wave, montant=200_000, date_effet=aujourd_hui, cree_par=admin
    )


def client_de(utilisateur):
    c = APIClient()
    c.post("/api/auth/connexion/", {"identifiant": utilisateur.username, "mot_de_passe": MDP}, format="json")
    if utilisateur.est_admin:
        utilisateur.refresh_from_db()
        code = totp.code_pour_pas(utilisateur.totp_secret, totp.pas_courant())
        c.post("/api/auth/verifier-code/", {"code": code}, format="json")
    return c


@pytest.fixture
def caissier(employe, depart):
    c = client_de(employe)
    assert c.post("/api/caisse/ouvrir/", {"caisse_ouverture": 100_000}, format="json").status_code == 201
    return c


@pytest.fixture
def client_admin(admin):
    return client_de(admin)


def saisir(client, service, type_="DEPOT", montant=50_000, commission=500, **extra):
    corps = {
        "cle_idempotence": str(uuid.uuid4()),
        "service": service.id,
        "type": type_,
        "montant": montant,
        "commission": commission,
        **extra,
    }
    return client.post("/api/operations/", corps, format="json")
