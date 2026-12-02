"""
Étape 2 — Authentification, rôles et comptes.
Chaque test lit comme un scénario : « quand …, alors … ».
"""

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from apps.audit.models import JournalAudit
from apps.comptes import totp
from apps.comptes.models import Role, Utilisateur
from apps.referentiel.models import PointDeVente

MDP = "x-Motdepasse-1"


@pytest.fixture
def client_api():
    return APIClient()


@pytest.fixture
def autre_pdv(db):
    return PointDeVente.objects.create(nom="Autre boutique")


@pytest.fixture
def gerant(pdv):
    return Utilisateur.objects.create_user("gerant_t", password=MDP, role=Role.GERANT, point_de_vente=pdv)


def connecter(client, identifiant, mdp=MDP):
    return client.post("/api/auth/connexion/", {"identifiant": identifiant, "mot_de_passe": mdp}, format="json")


def connecter_admin(client, admin):
    """Parcours complet administrateur : mot de passe puis code TOTP."""
    r = connecter(client, admin.username)
    admin.refresh_from_db()
    code = totp.code_pour_pas(admin.totp_secret, totp.pas_courant())
    return r, client.post("/api/auth/verifier-code/", {"code": code}, format="json")


# ---------- Algorithme TOTP (vecteurs officiels de la RFC 6238) ----------------------


def test_totp_vecteurs_rfc6238():
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # « 12345678901234567890 » en base32
    assert totp.code_pour_pas(secret, totp.pas_courant(59)) == "287082"
    assert totp.code_pour_pas(secret, totp.pas_courant(1111111109)) == "081804"


def test_totp_refuse_le_rejeu():
    secret = totp.generer_secret()
    pas = totp.pas_courant()
    code = totp.code_pour_pas(secret, pas)
    assert totp.verifier(secret, code, None) == pas
    assert totp.verifier(secret, code, dernier_pas=pas) is None


# ---------- Connexion employé ------------------------------------------------------


def test_employe_se_connecte_et_voit_son_profil(client_api, employe):
    r = connecter(client_api, "employe_t")
    assert r.status_code == 200 and r.data["etape"] == "connecte"
    moi = client_api.get("/api/auth/moi/").data
    assert moi["utilisateur"]["role"] == "EMPLOYE"
    assert "totp_secret" not in moi["utilisateur"]


def test_mauvais_mot_de_passe_message_vague(client_api, employe):
    r = connecter(client_api, "employe_t", "faux")
    assert r.status_code == 400
    assert r.data["detail"] == "Identifiant ou mot de passe incorrect."
    r2 = connecter(client_api, "inconnu", "faux")
    assert r2.data["detail"] == r.data["detail"]  # même message : on ne révèle pas les comptes existants


def test_blocage_apres_trop_d_echecs(client_api, employe):
    for _ in range(settings.CONNEXION_MAX_ECHECS):
        connecter(client_api, "employe_t", "faux")
    r = connecter(client_api, "employe_t")  # même avec le bon mot de passe
    assert r.status_code == 429
    assert "Réessayez" in r.data["detail"]


def test_compte_desactive_ne_peut_pas_se_connecter(client_api, employe):
    employe.is_active = False
    employe.save()
    assert connecter(client_api, "employe_t").status_code == 400


def test_deconnexion(client_api, employe):
    connecter(client_api, "employe_t")
    client_api.post("/api/auth/deconnexion/")
    assert client_api.get("/api/auth/moi/").data["utilisateur"] is None


def test_connexions_tracees_dans_le_journal(client_api, employe):
    connecter(client_api, "employe_t", "faux")
    connecter(client_api, "employe_t")
    actions = list(JournalAudit.objects.values_list("action", flat=True))
    assert "ECHEC_CONNEXION" in actions and "CONNEXION" in actions


def test_session_expire_apres_inactivite():
    assert settings.SESSION_COOKIE_AGE == settings.DUREE_INACTIVITE_MINUTES * 60
    assert settings.SESSION_SAVE_EVERY_REQUEST is True
    assert settings.SESSION_COOKIE_HTTPONLY is True


# ---------- Double authentification administrateur ---------------------------------


def test_admin_premiere_connexion_configure_la_2fa(client_api, admin):
    r, r2 = connecter_admin(client_api, admin)
    assert r.data["etape"] == "configurer_2fa"
    assert r.data["qr_svg"].startswith("<?xml") or "<svg" in r.data["qr_svg"]
    assert r2.status_code == 200 and r2.data["etape"] == "connecte"
    admin.refresh_from_db()
    assert admin.totp_active


def test_admin_sans_code_n_est_pas_connecte(client_api, admin):
    r = connecter(client_api, admin.username)
    assert r.data["etape"] in ("configurer_2fa", "code_2fa")
    assert client_api.get("/api/auth/moi/").data["utilisateur"] is None
    assert client_api.get("/api/utilisateurs/").status_code == 403


def test_admin_mauvais_code_refuse(client_api, admin):
    connecter(client_api, admin.username)
    r = client_api.post("/api/auth/verifier-code/", {"code": "000000"}, format="json")
    # (1 chance sur un million que 000000 soit le bon code)
    assert r.status_code == 400


def test_admin_code_deja_utilise_refuse(client_api, admin):
    connecter_admin(client_api, admin)
    client_api.post("/api/auth/deconnexion/")
    admin.refresh_from_db()
    connecter(client_api, admin.username)
    code = totp.code_pour_pas(admin.totp_secret, admin.totp_dernier_pas)
    assert client_api.post("/api/auth/verifier-code/", {"code": code}, format="json").status_code == 400


def test_verification_code_sans_etape_mot_de_passe(client_api, db):
    assert client_api.post("/api/auth/verifier-code/", {"code": "123456"}, format="json").status_code == 400


# ---------- Droits côté serveur ------------------------------------------------------


def test_employe_ne_peut_pas_ouvrir_les_pages_admin(client_api, employe):
    connecter(client_api, "employe_t")
    assert client_api.get("/api/utilisateurs/").status_code == 403
    r = client_api.post("/api/utilisateurs/", {"username": "pirate", "role": "ADMIN"}, format="json")
    assert r.status_code == 403
    assert not Utilisateur.objects.filter(username="pirate").exists()


def test_anonyme_refuse(client_api, db):
    assert client_api.get("/api/utilisateurs/").status_code == 403


def test_gerant_voit_seulement_son_point_de_vente(client_api, gerant, employe, autre_pdv):
    Utilisateur.objects.create_user("ailleurs", password=MDP, role=Role.EMPLOYE, point_de_vente=autre_pdv)
    connecter(client_api, "gerant_t")
    noms = {u["username"] for u in client_api.get("/api/utilisateurs/").data}
    assert "employe_t" in noms and "ailleurs" not in noms
    assert client_api.post("/api/utilisateurs/", {}, format="json").status_code == 403


def test_csrf_obligatoire_sur_la_connexion(employe):
    client = APIClient(enforce_csrf_checks=True)
    assert connecter(client, "employe_t").status_code == 403
    client.get("/api/auth/csrf/")
    jeton = client.cookies["csrftoken"].value
    r = client.post(
        "/api/auth/connexion/", {"identifiant": "employe_t", "mot_de_passe": MDP}, format="json", HTTP_X_CSRFTOKEN=jeton
    )
    assert r.status_code == 200


# ---------- Gestion des comptes par l'administrateur --------------------------------


@pytest.fixture
def client_admin(client_api, admin):
    connecter_admin(client_api, admin)
    return client_api


def test_admin_cree_un_employe(client_admin, pdv):
    r = client_admin.post(
        "/api/utilisateurs/",
        {
            "username": "binta",
            "first_name": "Binta",
            "last_name": "Fall",
            "role": "EMPLOYE",
            "point_de_vente": pdv.id,
            "telephone": "77 123 45 67",
            "mot_de_passe": "Caisse-Binta-2026",
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert "mot_de_passe" not in r.data
    binta = Utilisateur.objects.get(username="binta")
    assert binta.telephone == "+221771234567"
    assert binta.check_password("Caisse-Binta-2026")
    assert JournalAudit.objects.filter(action="CREATION", objet_id=str(binta.pk)).exists()


def test_creation_refusee_sans_point_de_vente_ou_mot_de_passe_faible(client_admin):
    r = client_admin.post(
        "/api/utilisateurs/",
        {
            "username": "x",
            "first_name": "X",
            "last_name": "Y",
            "role": "EMPLOYE",
            "mot_de_passe": "123",
        },
        format="json",
    )
    assert r.status_code == 400
    assert "point_de_vente" in r.data


def test_telephone_invalide_refuse(client_admin, pdv):
    r = client_admin.post(
        "/api/utilisateurs/",
        {
            "username": "x",
            "first_name": "X",
            "last_name": "Y",
            "role": "EMPLOYE",
            "point_de_vente": pdv.id,
            "telephone": "12345",
            "mot_de_passe": "Caisse-Binta-2026",
        },
        format="json",
    )
    assert r.status_code == 400 and "telephone" in r.data


def test_admin_desactive_un_employe_avec_trace(client_admin, employe):
    r = client_admin.patch(f"/api/utilisateurs/{employe.id}/", {"is_active": False}, format="json")
    assert r.status_code == 200
    ligne = JournalAudit.objects.get(action="MODIFICATION", objet_id=str(employe.id))
    assert ligne.ancienne_valeur["is_active"] is True and ligne.nouvelle_valeur["is_active"] is False


def test_admin_ne_peut_pas_se_desactiver_lui_meme(client_admin, admin):
    r = client_admin.patch(f"/api/utilisateurs/{admin.id}/", {"is_active": False}, format="json")
    assert r.status_code == 400


def test_pas_de_suppression_de_compte(client_admin, employe):
    assert client_admin.delete(f"/api/utilisateurs/{employe.id}/").status_code == 405


def test_reinitialiser_2fa(client_admin, admin):
    r = client_admin.post(f"/api/utilisateurs/{admin.id}/reinitialiser-2fa/")
    assert r.status_code == 200
    admin.refresh_from_db()
    assert not admin.totp_active and admin.totp_secret == ""
