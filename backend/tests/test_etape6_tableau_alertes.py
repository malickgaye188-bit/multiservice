"""
Étape 6 — Tableau de bord en direct, alertes automatiques, journal d'audit.
"""

import uuid
from datetime import timedelta

from django.core.management import call_command
from django.utils import timezone

from apps.audit.models import JournalAudit
from apps.comptes.models import Role, Utilisateur
from apps.controle.models import Alerte, TypeAlerte
from apps.credits.models import Client, Pret
from apps.referentiel.models import PointDeVente
from tests.conftest import MDP, client_de, saisir


def alertes(type_):
    return Alerte.objects.filter(type=type_)


# ---------- Alertes automatiques ---------------------------------------------------


def test_montant_inhabituel(caissier, wave):
    wave.seuil_confirmation = 100_000
    wave.save()
    assert saisir(caissier, wave, "DEPOT", 90_000, 0).status_code == 201
    assert not alertes(TypeAlerte.MONTANT_INHABITUEL).exists()
    # Au-dessus du seuil : confirmation demandée, puis alerte une fois confirmée
    assert saisir(caissier, wave, "DEPOT", 150_000, 0).status_code == 409
    assert not alertes(TypeAlerte.MONTANT_INHABITUEL).exists()
    assert saisir(caissier, wave, "DEPOT", 150_000, 0, confirme=True).status_code == 201
    a = alertes(TypeAlerte.MONTANT_INHABITUEL).get()
    assert "150 000 F CFA" in a.message and a.operation.montant == 150_000


def test_solde_bas_une_seule_alerte_tant_que_non_traitee(caissier, client_admin, wave):
    wave.seuil_alerte_solde = 100_000
    wave.save()
    saisir(caissier, wave, "DEPOT", 50_000, 0)  # Wave : 200 000 -> 150 000, rien
    assert not alertes(TypeAlerte.SOLDE_BAS).exists()
    saisir(caissier, wave, "DEPOT", 60_000, 0)  # 90 000 < 100 000
    saisir(caissier, wave, "DEPOT", 10_000, 0)  # 80 000 : pas de doublon
    a = alertes(TypeAlerte.SOLDE_BAS).get()
    assert "90 000 F CFA" in a.message
    # Une fois traitée, une nouvelle baisse peut créer une nouvelle alerte
    assert client_admin.post(f"/api/alertes/{a.id}/traiter/").status_code == 200
    saisir(caissier, wave, "DEPOT", 10_000, 0)
    assert alertes(TypeAlerte.SOLDE_BAS).count() == 2


def test_seuil_zero_pas_d_alerte_de_solde(caissier, wave):
    saisir(caissier, wave, "DEPOT", 199_000, 0)
    assert not alertes(TypeAlerte.SOLDE_BAS).exists()


def test_annulations_repetees(caissier, client_admin, wave, settings):
    settings.ALERTE_ANNULATIONS_MAX = 3
    ids = [saisir(caissier, wave, "DEPOT", 1_000, 0).data["id"] for _ in range(4)]
    for i in ids[:2]:
        client_admin.post(f"/api/operations/{i}/annuler/", {"motif": "Erreur de saisie"}, format="json")
    assert not alertes(TypeAlerte.ANNULATIONS_REPETEES).exists()
    for i in ids[2:]:
        client_admin.post(f"/api/operations/{i}/annuler/", {"motif": "Erreur de saisie"}, format="json")
    a = alertes(TypeAlerte.ANNULATIONS_REPETEES).get()  # une seule, pas une par annulation
    assert a.message.startswith("3 opérations")


def test_pret_en_retard_une_seule_alerte(caissier, client_admin, pdv):
    client = Client.objects.create(point_de_vente=pdv, nom="Client A", telephone="+221770000001")
    hier = timezone.localdate() - timedelta(days=1)
    corps = {"cle_idempotence": str(uuid.uuid4()), "montant": 10_000, "client": client.id}
    r = caissier.post("/api/prets/", {**corps, "date_echeance": str(timezone.localdate())}, format="json")
    assert r.status_code == 201
    Pret.objects.filter(pk=r.data["id"]).update(date_echeance=hier)  # le temps a passé
    client_admin.get("/api/alertes/")
    client_admin.get("/api/tableau-de-bord/")
    call_command("verifier_alertes")
    a = alertes(TypeAlerte.PRET_EN_RETARD).get()
    assert "Client A" in a.message and "10 000 F CFA" in a.message


def test_traiter_une_alerte(client_admin, admin, pdv):
    a = Alerte.objects.create(point_de_vente=pdv, type=TypeAlerte.ECART_CAISSE, message="Écart test")
    assert client_admin.get("/api/alertes/compteur/").data == {"a_traiter": 1, "critiques": 0}
    r = client_admin.post(f"/api/alertes/{a.id}/traiter/", {"commentaire": "Vu avec Moussa"}, format="json")
    assert r.status_code == 200 and r.data["traitee"] and r.data["traitee_par_nom"]
    assert client_admin.post(f"/api/alertes/{a.id}/traiter/").status_code == 400
    assert client_admin.get("/api/alertes/").data["count"] == 0
    assert client_admin.get("/api/alertes/?statut=traitees").data["count"] == 1
    ligne = JournalAudit.objects.get(action="TRAITEMENT_ALERTE")
    assert ligne.utilisateur == admin and ligne.nouvelle_valeur["commentaire"] == "Vu avec Moussa"


def test_droits_sur_les_alertes(pdv, caissier):
    autre = PointDeVente.objects.create(nom="Autre boutique")
    Alerte.objects.create(point_de_vente=pdv, type=TypeAlerte.ECART_CAISSE, message="Chez moi")
    a2 = Alerte.objects.create(point_de_vente=autre, type=TypeAlerte.ECART_CAISSE, message="Ailleurs")
    assert caissier.get("/api/alertes/").status_code == 403
    gerant = Utilisateur.objects.create_user("g", password=MDP, role=Role.GERANT, point_de_vente=pdv)
    c = client_de(gerant)
    assert [x["message"] for x in c.get("/api/alertes/").data["results"]] == ["Chez moi"]
    assert c.post(f"/api/alertes/{a2.id}/traiter/").status_code == 404


# ---------- Tableau de bord --------------------------------------------------------


def test_tableau_de_bord_en_direct(caissier, client_admin, pdv, wave, employe):
    saisir(caissier, wave, "DEPOT", 50_000, 500)
    saisir(caissier, wave, "RETRAIT", 20_000, 300)
    t = client_admin.get("/api/tableau-de-bord/").data
    assert t["aujourdhui"]["benefice"] == 800 and t["aujourdhui"]["nombre"] == 2
    assert t["caisse"] == 130_800
    assert next(s for s in t["soldes"] if s["nom"] == "Wave")["solde"] == 170_000
    [ouverte] = t["caisses_ouvertes"]
    assert ouverte["employe"] == employe.id and ouverte["caisse_theorique"] == 130_800 and ouverte["nombre"] == 2
    assert ouverte["commissions"] == 800
    assert len(t["dernieres_operations"]) == 2 and t["dernieres_operations"][0]["type"] == "RETRAIT"
    assert t["rafraichissement_secondes"] > 0
    # Une annulation se voit tout de suite
    op = t["dernieres_operations"][0]["id"]
    client_admin.post(f"/api/operations/{op}/annuler/", {"motif": "Erreur de saisie"}, format="json")
    t = client_admin.get("/api/tableau-de-bord/").data
    assert t["aujourdhui"]["benefice"] == 500 and t["caisse"] == 150_500


def test_etat_des_soldes(client_admin, depart, wave):
    wave.seuil_alerte_solde = 250_000
    wave.save()
    s = next(s for s in client_admin.get("/api/tableau-de-bord/").data["soldes"] if s["nom"] == "Wave")
    assert s["etat"] == "BAS" and s["seuil_alerte"] == 250_000


def test_tableau_de_bord_interdit_a_l_employe(caissier):
    assert caissier.get("/api/tableau-de-bord/").status_code == 403


def test_gerant_voit_son_point_de_vente(pdv, depart):
    autre = PointDeVente.objects.create(nom="Autre boutique")
    gerant = Utilisateur.objects.create_user("g", password=MDP, role=Role.GERANT, point_de_vente=pdv)
    c = client_de(gerant)
    t = c.get("/api/tableau-de-bord/").data
    assert t["point_de_vente"]["id"] == pdv.id and t["caisse"] == 100_000
    assert c.get(f"/api/tableau-de-bord/?point_de_vente={autre.id}").status_code == 403


# ---------- Journal d'audit --------------------------------------------------------


def test_journal_reserve_a_l_admin(caissier, pdv):
    assert caissier.get("/api/journal/").status_code == 403
    gerant = Utilisateur.objects.create_user("g", password=MDP, role=Role.GERANT, point_de_vente=pdv)
    assert client_de(gerant).get("/api/journal/").status_code == 403


def test_journal_filtres(caissier, client_admin, wave, employe):
    op = saisir(caissier, wave).data
    r = client_admin.get(f"/api/journal/?action=CREATION&objet_type=operations&objet_id={op['id']}").data
    assert r["count"] == 1
    ligne = r["results"][0]
    assert ligne["utilisateur"] == employe.id and ligne["action_libelle"] == "Création"
    assert ligne["nouvelle_valeur"]["montant"] == 50_000
    assert (
        client_admin.get(f"/api/journal/?utilisateur={employe.id}").data["count"] >= 3
    )  # connexion, ouverture, création
    f = client_admin.get("/api/journal/filtres/").data
    assert {"code": "CREATION", "libelle": "Création"} in f["actions"] and "operations" in f["objets"]
    demain = timezone.localdate() + timedelta(days=1)
    assert client_admin.get(f"/api/journal/?du={demain}").data["count"] == 0


def test_journal_en_lecture_seule_par_l_api(client_admin):
    assert client_admin.post("/api/journal/", {}, format="json").status_code == 405
    ligne = JournalAudit.objects.first()
    assert client_admin.delete(f"/api/journal/{ligne.id}/").status_code in (404, 405)
