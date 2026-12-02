"""
Étape 3 — Services paramétrables, saisie des opérations, historique, annulation motivée.
"""

import uuid
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import JournalAudit
from apps.caisse import calculs
from apps.caisse.models import Operation, StatutOperation
from apps.comptes import totp
from apps.comptes.models import Role, Utilisateur
from apps.controle.models import Cloture
from apps.referentiel.models import BaremeCommission, Service, SoldeDepart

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


# ---------- Jeu de test de la section 11 (partie dépôts / retraits) -----------------


def test_jeu_de_test_depot_et_retrait(caissier, pdv, wave):
    assert saisir(caissier, wave, "DEPOT", 50_000, 500).status_code == 201
    assert saisir(caissier, wave, "RETRAIT", 20_000, 300).status_code == 201

    assert calculs.solde_service(pdv, wave) == 170_000  # attendu : 170 000 F
    recap = caissier.get("/api/caisse/").data
    # 100 000 + 50 000 − 20 000 + 800 (les prêts arrivent à l'étape 4 -> 124 800 F)
    assert recap["caisse_theorique"] == 130_800
    assert recap["commissions"] == 800  # bénéfice : 800 F
    ligne = recap["par_service"][0]
    assert (ligne["depots"], ligne["retraits"], ligne["nombre"]) == (50_000, 20_000, 2)
    assert calculs.caisse_point_de_vente(pdv) == 130_800


# ---------- Contrôles de saisie ----------------------------------------------------


@pytest.mark.parametrize("montant", [0, -5_000, "12.5", "abc"])
def test_montant_invalide_refuse(caissier, wave, montant):
    r = saisir(caissier, wave, montant=montant)
    assert r.status_code == 400 and "montant" in r.data
    assert Operation.objects.count() == 0


def test_commission_superieure_au_montant_refusee(caissier, wave):
    assert saisir(caissier, wave, montant=1_000, commission=2_000).status_code == 400


def test_service_inactif_refuse(caissier, wave):
    wave.actif = False
    wave.save()
    r = saisir(caissier, wave)
    assert r.status_code == 400 and "désactivé" in r.data["detail"]


def test_saisie_sans_caisse_ouverte_refusee(employe, depart, wave):
    r = saisir(client_de(employe), wave)
    assert r.status_code == 400 and "Ouvrez" in r.data["detail"]


def test_confirmation_au_dessus_du_seuil(caissier, wave):
    wave.seuil_confirmation = 100_000
    wave.save()
    r = saisir(caissier, wave, "RETRAIT", 150_000, 0)
    assert r.status_code == 409 and r.data["confirmation_requise"]
    assert any("Montant élevé" in a for a in r.data["avertissements"])
    assert Operation.objects.count() == 0
    r2 = saisir(caissier, wave, "RETRAIT", 150_000, 0, confirme=True)
    assert r2.status_code == 201


def test_avertissement_solde_service_negatif(caissier, wave):
    r = saisir(caissier, wave, "DEPOT", 250_000, 0)  # Wave n'a que 200 000 F
    assert r.status_code == 409
    assert any("Wave deviendrait négatif" in a for a in r.data["avertissements"])


def test_avertissement_caisse_negative(caissier, wave):
    r = saisir(caissier, wave, "RETRAIT", 150_000, 0)  # la caisse n'a que 100 000 F
    assert r.status_code == 409
    assert any("caisse deviendrait négative" in a for a in r.data["avertissements"])


def test_telephone_client_normalise(caissier, wave):
    r = saisir(caissier, wave, telephone_client="77 000 00 01")
    assert r.data["telephone_client"] == "+221770000001"


# ---------- Double envoi -----------------------------------------------------------


def test_double_envoi_une_seule_operation(caissier, wave):
    corps = {
        "cle_idempotence": str(uuid.uuid4()),
        "service": wave.id,
        "type": "DEPOT",
        "montant": 50_000,
        "commission": 500,
    }
    r1 = caissier.post("/api/operations/", corps, format="json")
    r2 = caissier.post("/api/operations/", corps, format="json")
    assert (r1.status_code, r2.status_code) == (201, 200)
    assert r2.data["doublon"] is True and r2.data["id"] == r1.data["id"]
    assert Operation.objects.count() == 1


# ---------- Historique et droits de lecture ----------------------------------------


def test_employe_voit_uniquement_ses_operations_du_jour(caissier, employe, pdv, wave):
    saisir(caissier, wave)
    collegue = Utilisateur.objects.create_user("collegue", password=MDP, role=Role.EMPLOYE, point_de_vente=pdv)
    c2 = client_de(collegue)
    c2.post("/api/caisse/ouvrir/", {"caisse_ouverture": 0}, format="json")
    saisir(c2, wave, "RETRAIT", 1_000, 0, confirme=True)
    # Une opération d'hier, créée directement en base
    hier = Operation.objects.create(
        point_de_vente=pdv,
        employe=employe,
        service=wave,
        type="DEPOT",
        montant=10,
        session_caisse=employe.sessions_caisse.first(),
        date_operation=timezone.now() - timedelta(days=1),
    )
    ids = {o["id"] for o in caissier.get("/api/operations/").data["results"]}
    assert len(ids) == 1 and hier.id not in ids
    assert all(o["employe"] == employe.id for o in caissier.get("/api/operations/").data["results"])


def test_admin_filtre_les_operations(caissier, client_admin, wave):
    saisir(caissier, wave, "DEPOT", 50_000, 500, reference="TX-ABC-1")
    saisir(caissier, wave, "RETRAIT", 20_000, 300)
    r = client_admin.get("/api/operations/", {"type": "RETRAIT"})
    assert r.data["count"] == 1 and r.data["results"][0]["montant"] == 20_000
    assert client_admin.get("/api/operations/", {"recherche": "abc"}).data["count"] == 1
    assert client_admin.get("/api/operations/", {"min": 30_000}).data["count"] == 1
    assert client_admin.get("/api/operations/", {"du": "pas-une-date"}).status_code == 400


# ---------- Annulation motivée ------------------------------------------------------


def test_annulation_sort_l_operation_des_calculs(caissier, client_admin, pdv, wave):
    op = saisir(caissier, wave, "DEPOT", 50_000, 500).data
    r = client_admin.post(f"/api/operations/{op['id']}/annuler/", {"motif": "Erreur de service"}, format="json")
    assert r.status_code == 200 and r.data["statut"] == "ANNULEE"
    assert calculs.solde_service(pdv, wave) == 200_000
    assert caissier.get("/api/caisse/").data["caisse_theorique"] == 100_000
    # Toujours visible dans l'historique, avec son motif
    assert client_admin.get(f"/api/operations/{op['id']}/").data["motif_annulation"] == "Erreur de service"
    ligne = JournalAudit.objects.get(action="ANNULATION", objet_id=str(op["id"]))
    assert ligne.ancienne_valeur["statut"] == "VALIDEE" and ligne.nouvelle_valeur["statut"] == "ANNULEE"


def test_annulation_sans_motif_refusee(caissier, client_admin, wave):
    op = saisir(caissier, wave).data
    assert client_admin.post(f"/api/operations/{op['id']}/annuler/", {"motif": ""}, format="json").status_code == 400


def test_double_annulation_refusee(caissier, client_admin, wave):
    op = saisir(caissier, wave).data
    client_admin.post(f"/api/operations/{op['id']}/annuler/", {"motif": "Erreur de saisie"}, format="json")
    r = client_admin.post(f"/api/operations/{op['id']}/annuler/", {"motif": "Encore une fois"}, format="json")
    assert r.status_code == 400 and "déjà annulée" in r.data["detail"]


def test_employe_ne_peut_pas_annuler(caissier, wave):
    op = saisir(caissier, wave).data
    r = caissier.post(f"/api/operations/{op['id']}/annuler/", {"motif": "Je me suis trompé"}, format="json")
    assert r.status_code == 403
    assert Operation.objects.get(pk=op["id"]).statut == StatutOperation.VALIDEE


def test_periode_cloturee_bloque_saisie_et_annulation(caissier, client_admin, admin, pdv, wave):
    op = saisir(caissier, wave).data
    jour = timezone.localdate()
    Cloture.objects.create(point_de_vente=pdv, type="JOUR", date_debut=jour, date_fin=jour, cloturee_par=admin)
    r = saisir(caissier, wave)
    assert r.status_code == 400 and "clôturée" in r.data["detail"]
    r = client_admin.post(f"/api/operations/{op['id']}/annuler/", {"motif": "Erreur de saisie"}, format="json")
    assert r.status_code == 400 and "clôturée" in r.data["detail"]


# ---------- Approvisionnement (admin) -----------------------------------------------


def test_approvisionnement_par_admin(client_admin, depart, pdv, wave):
    r = saisir(client_admin, wave, "APPRO", 30_000, 0, point_de_vente=pdv.id)
    assert r.status_code == 201
    assert calculs.solde_service(pdv, wave) == 230_000
    assert calculs.caisse_point_de_vente(pdv) == 100_000  # la caisse ne bouge pas


def test_employe_ne_peut_pas_approvisionner(caissier, wave):
    r = saisir(caissier, wave, "APPRO", 30_000, 0)
    assert r.status_code == 400 and "administrateur" in r.data["detail"]


# ---------- Paramétrage des services ------------------------------------------------


def test_admin_cree_et_desactive_un_service(client_admin):
    r = client_admin.post("/api/services/", {"nom": "Yup", "code": "yup", "couleur": "#112233"}, format="json")
    assert r.status_code == 201
    r = client_admin.patch(f"/api/services/{r.data['id']}/", {"actif": False}, format="json")
    assert r.status_code == 200 and r.data["actif"] is False
    assert client_admin.delete(f"/api/services/{r.data['id']}/").status_code == 405
    assert JournalAudit.objects.filter(objet_type="services", action="MODIFICATION").exists()


def test_couleur_invalide_refusee(client_admin):
    r = client_admin.post("/api/services/", {"nom": "X", "code": "x", "couleur": "vert"}, format="json")
    assert r.status_code == 400 and "couleur" in r.data


def test_employe_voit_services_actifs_sans_pouvoir_les_modifier(caissier, wave):
    Service.objects.create(nom="Ancien", code="ancien", actif=False)
    noms = [s["nom"] for s in caissier.get("/api/services/").data]
    assert noms == ["Wave"]
    assert caissier.patch(f"/api/services/{wave.id}/", {"nom": "Pirate"}, format="json").status_code == 403


def test_commission_proposee_par_le_bareme(caissier, wave):
    BaremeCommission.objects.create(
        service=wave, type_operation="DEPOT", montant_min=1, montant_max=10_000, commission_fixe=100
    )
    BaremeCommission.objects.create(service=wave, type_operation="DEPOT", montant_min=10_001, taux_pour_10000=100)
    url = f"/api/services/{wave.id}/commission/"
    assert caissier.get(url, {"type": "DEPOT", "montant": 5_000}).data["commission"] == 100
    assert caissier.get(url, {"type": "DEPOT", "montant": 50_000}).data["commission"] == 500
    assert caissier.get(url, {"type": "RETRAIT", "montant": 50_000}).data["commission"] is None


def test_soldes_theoriques_admin(caissier, client_admin, wave):
    saisir(caissier, wave, "DEPOT", 50_000, 500)
    pdv_data = client_admin.get("/api/services/soldes/").data[0]
    assert pdv_data["caisse"] == 150_500
    assert next(s for s in pdv_data["services"] if s["nom"] == "Wave")["solde"] == 150_000
