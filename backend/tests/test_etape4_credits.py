"""
Étape 4 — Clients, prêts et remboursements.
Contient le JEU DE TEST COMPLET de la section 11 du cahier des charges.
"""

import uuid
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.audit.models import JournalAudit
from apps.caisse import calculs as calculs_caisse
from apps.caisse.models import Operation
from apps.comptes.models import Role, Utilisateur
from apps.credits import calculs
from apps.credits.models import Client, Pret
from apps.referentiel.models import PointDeVente
from tests.conftest import MDP, client_de, saisir


def preter(client_api, montant, client=None, nouveau=None, **extra):
    corps = {"cle_idempotence": str(uuid.uuid4()), "montant": montant, **extra}
    if client is not None:
        corps["client"] = client.id if hasattr(client, "id") else client
    if nouveau is not None:
        corps["nouveau_client"] = nouveau
    return client_api.post("/api/prets/", corps, format="json")


def rembourser(client_api, pret_id, montant, cle=None):
    corps = {"cle_idempotence": cle or str(uuid.uuid4()), "montant": montant}
    return client_api.post(f"/api/prets/{pret_id}/rembourser/", corps, format="json")


@pytest.fixture
def client_a(pdv):
    return Client.objects.create(point_de_vente=pdv, nom="Client A", telephone="+221770000001")


# ---------- JEU DE TEST OBLIGATOIRE (section 11) -------------------------------------


def test_jeu_de_test_complet_section_11(caissier, client_admin, pdv, wave, client_a):
    """
    Départ : caisse 100 000 F, Wave 200 000 F.
    Dépôt Wave 50 000 (comm. 500) ; retrait Wave 20 000 (comm. 300) ;
    prêt au client A 10 000 ; remboursement du client A 4 000.
    Attendu : caisse 124 800 F ; Wave 170 000 F ; bénéfice 800 F ; reste dû A 6 000 F.
    """
    assert saisir(caissier, wave, "DEPOT", 50_000, 500).status_code == 201
    assert saisir(caissier, wave, "RETRAIT", 20_000, 300).status_code == 201
    pret = preter(caissier, 10_000, client=client_a)
    assert pret.status_code == 201, pret.data
    assert rembourser(caissier, pret.data["id"], 4_000).status_code == 201

    recap = caissier.get("/api/caisse/").data
    assert recap["caisse_theorique"] == 124_800
    assert calculs_caisse.caisse_point_de_vente(pdv) == 124_800
    assert calculs_caisse.solde_service(pdv, wave) == 170_000
    assert recap["commissions"] == 800
    assert (recap["prets"], recap["remboursements"]) == (10_000, 4_000)
    assert calculs.reste_du_client(client_a) == 6_000
    assert client_admin.get(f"/api/clients/{client_a.id}/").data["reste_du"] == 6_000
    assert client_admin.get("/api/credits/total-du/").data["total_du"] == 6_000


# ---------- Prêts ------------------------------------------------------------------


def test_pret_a_un_nouveau_client(caissier, pdv):
    r = preter(caissier, 5_000, nouveau={"nom": "Moussa Fall", "telephone": "76 111 22 33"})
    assert r.status_code == 201
    client = Client.objects.get(nom="Moussa Fall")
    assert client.point_de_vente == pdv and client.telephone == "+221761112233"
    assert r.data["statut"] == "EN_COURS" and r.data["reste"] == 5_000


def test_pret_sans_client_refuse(caissier):
    r = preter(caissier, 5_000)
    assert r.status_code == 400 and "client" in r.data


@pytest.mark.parametrize("montant", [0, -1_000])
def test_pret_montant_invalide(caissier, client_a, montant):
    assert preter(caissier, montant, client=client_a).status_code == 400
    assert not Pret.objects.exists()


def test_pret_sans_caisse_ouverte(employe, depart, client_a):
    r = preter(client_de(employe), 5_000, client=client_a)
    assert r.status_code == 400 and "Ouvrez" in r.data["detail"]


def test_pret_superieur_a_la_caisse_demande_confirmation(caissier, client_a):
    r = preter(caissier, 150_000, client=client_a)
    assert r.status_code == 409 and any("négative" in a for a in r.data["avertissements"])
    assert preter(caissier, 150_000, client=client_a, confirme=True).status_code == 201


def test_client_deja_debiteur_demande_confirmation(caissier, client_a):
    preter(caissier, 5_000, client=client_a)
    r = preter(caissier, 3_000, client=client_a)
    assert r.status_code == 409 and any("doit déjà 5 000" in a for a in r.data["avertissements"])


def test_pret_double_envoi(caissier, client_a):
    corps = {"cle_idempotence": str(uuid.uuid4()), "montant": 10_000, "client": client_a.id}
    r1 = caissier.post("/api/prets/", corps, format="json")
    r2 = caissier.post("/api/prets/", corps, format="json")
    assert (r1.status_code, r2.status_code) == (201, 200) and r2.data["doublon"]
    assert Pret.objects.count() == 1


def test_client_d_un_autre_point_de_vente_refuse(caissier):
    ailleurs = PointDeVente.objects.create(nom="Ailleurs")
    etranger = Client.objects.create(point_de_vente=ailleurs, nom="Étranger")
    assert preter(caissier, 1_000, client=etranger).status_code == 400


# ---------- Remboursements ----------------------------------------------------------


def test_remboursement_superieur_au_reste_du_refuse(caissier, client_a):
    pret = preter(caissier, 10_000, client=client_a).data
    r = rembourser(caissier, pret["id"], 12_000)
    assert r.status_code == 400 and "dépasse le reste dû (10 000" in r.data["detail"]


def test_remboursements_partiels_puis_total(caissier, client_a):
    pret = preter(caissier, 10_000, client=client_a).data
    assert rembourser(caissier, pret["id"], 4_000).data["reste"] == 6_000
    r = rembourser(caissier, pret["id"], 6_000)
    assert r.data["reste"] == 0 and r.data["statut"] == "SOLDE"
    r = rembourser(caissier, pret["id"], 1)
    assert r.status_code == 400 and "entièrement remboursé" in r.data["detail"]


def test_remboursement_double_envoi(caissier, client_a):
    pret = preter(caissier, 10_000, client=client_a).data
    cle = str(uuid.uuid4())
    rembourser(caissier, pret["id"], 4_000, cle)
    r = rembourser(caissier, pret["id"], 4_000, cle)
    assert r.status_code == 200 and r.data["reste"] == 6_000


def test_un_collegue_peut_encaisser_le_remboursement(caissier, pdv, client_a):
    pret = preter(caissier, 10_000, client=client_a).data
    collegue = Utilisateur.objects.create_user("collegue", password=MDP, role=Role.EMPLOYE, point_de_vente=pdv)
    c2 = client_de(collegue)
    c2.post("/api/caisse/ouvrir/", {"caisse_ouverture": 0}, format="json")
    assert rembourser(c2, pret["id"], 10_000).status_code == 201
    assert c2.get("/api/caisse/").data["caisse_theorique"] == 10_000  # le cash entre dans SA caisse


# ---------- Annulations ------------------------------------------------------------


def test_annuler_un_remboursement_remet_la_dette(caissier, client_admin, client_a):
    pret = preter(caissier, 10_000, client=client_a).data
    r = rembourser(caissier, pret["id"], 4_000).data
    remb_id = r["remboursements"][0]["id"]
    r = client_admin.post(f"/api/remboursements/{remb_id}/annuler/", {"motif": "Billet faux"}, format="json")
    assert r.status_code == 200 and r.data["reste"] == 10_000
    assert caissier.get("/api/caisse/").data["caisse_theorique"] == 90_000


def test_pret_avec_remboursements_non_annulable(caissier, client_admin, client_a):
    pret = preter(caissier, 10_000, client=client_a).data
    rembourser(caissier, pret["id"], 4_000)
    r = client_admin.post(f"/api/prets/{pret['id']}/annuler/", {"motif": "Erreur de client"}, format="json")
    assert r.status_code == 400 and "annulez-les d'abord" in r.data["detail"]


def test_annuler_un_pret(caissier, client_admin, client_a):
    pret = preter(caissier, 10_000, client=client_a).data
    r = client_admin.post(f"/api/prets/{pret['id']}/annuler/", {"motif": "Mauvais client"}, format="json")
    assert r.status_code == 200 and r.data["statut"] == "ANNULE" and r.data["reste"] == 0
    assert caissier.get("/api/caisse/").data["caisse_theorique"] == 100_000
    assert JournalAudit.objects.filter(action="ANNULATION", objet_id=str(pret["operation"])).exists()


def test_employe_ne_peut_pas_annuler_un_pret(caissier, client_a):
    pret = preter(caissier, 10_000, client=client_a).data
    r = caissier.post(f"/api/prets/{pret['id']}/annuler/", {"motif": "Je me suis trompé"}, format="json")
    assert r.status_code == 403


def test_pret_ne_s_annule_pas_depuis_la_liste_des_operations(caissier, client_admin, client_a):
    pret = preter(caissier, 10_000, client=client_a).data
    r = client_admin.post(f"/api/operations/{pret['operation']}/annuler/", {"motif": "Test erreur"}, format="json")
    assert r.status_code == 400 and "fiche du client" in r.data["detail"]


# ---------- Statuts et retards ------------------------------------------------------


def test_pret_en_retard(caissier, client_admin, client_a):
    hier = timezone.localdate() - timedelta(days=1)
    pret = preter(caissier, 10_000, client=client_a, date_echeance=str(hier)).data
    assert pret["statut"] == "EN_RETARD"
    retards = client_admin.get("/api/prets/", {"statut": "EN_RETARD"}).data
    assert [p["id"] for p in retards] == [pret["id"]]
    total = client_admin.get("/api/credits/total-du/").data
    assert total["prets_en_retard"] == 1 and total["montant_en_retard"] == 10_000


def test_filtre_prets_ouverts_et_soldes(caissier, client_admin, client_a):
    p1 = preter(caissier, 1_000, client=client_a).data
    p2 = preter(caissier, 2_000, client=client_a, confirme=True).data
    rembourser(caissier, p1["id"], 1_000)
    assert [p["id"] for p in client_admin.get("/api/prets/", {"statut": "OUVERT"}).data] == [p2["id"]]
    assert [p["id"] for p in client_admin.get("/api/prets/", {"statut": "SOLDE"}).data] == [p1["id"]]


# ---------- Clients ----------------------------------------------------------------


def test_client_telephone_unique_par_point_de_vente(caissier, client_a):
    r = caissier.post("/api/clients/", {"nom": "Doublon", "telephone": "77 000 00 01"}, format="json")
    assert r.status_code == 400 and "telephone" in r.data


def test_employe_voit_seulement_les_clients_de_son_point_de_vente(caissier, client_a):
    ailleurs = PointDeVente.objects.create(nom="Ailleurs")
    Client.objects.create(point_de_vente=ailleurs, nom="Étranger")
    noms = [c["nom"] for c in caissier.get("/api/clients/").data]
    assert noms == ["Client A"]


def test_employe_ne_modifie_pas_un_client(caissier, client_a):
    assert caissier.patch(f"/api/clients/{client_a.id}/", {"nom": "Autre"}, format="json").status_code == 403


def test_liste_des_debiteurs(caissier, client_admin, pdv, client_a):
    Client.objects.create(point_de_vente=pdv, nom="Client B")
    preter(caissier, 3_000, client=client_a)
    debiteurs = client_admin.get("/api/clients/", {"debiteurs": "1"}).data
    assert [(c["nom"], c["reste_du"]) for c in debiteurs] == [("Client A", 3_000)]


def test_le_registre_porte_les_prets(caissier, client_a):
    preter(caissier, 10_000, client=client_a)
    op = Operation.objects.get(type="PRET")
    assert op.service is None and op.commission == 0 and op.effet_caisse == -10_000
