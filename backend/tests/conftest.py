"""Données communes aux tests : un point de vente, un admin, un employé, Wave, une session."""

import pytest
from django.utils import timezone

from apps.caisse.models import SessionCaisse
from apps.comptes.models import Role, Utilisateur
from apps.referentiel.models import PointDeVente, Service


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
