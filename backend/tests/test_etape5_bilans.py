"""
Étape 5 — Bilans automatiques, clôture de caisse et contrôle d'écart,
clôtures de période, exports PDF et Excel.
Contient le DEUXIÈME SCÉNARIO de la section 11.
"""

import io
import uuid
from datetime import date, datetime, timedelta

import pytest
from django.utils import timezone
from openpyxl import load_workbook

from apps.bilans.periodes import PeriodeInvalide, periode, periode_precedente
from apps.caisse.models import Operation, SessionCaisse
from apps.comptes.models import Role, Utilisateur
from apps.controle.models import Alerte, Cloture
from apps.credits.models import Client
from apps.referentiel.models import PointDeVente
from tests.conftest import MDP, client_de, saisir

# ---------- Périodes ---------------------------------------------------------------
MERCREDI = date(2026, 12, 2)  # mercredi 2 décembre 2026


@pytest.mark.parametrize(
    ("code", "du", "au"),
    [
        ("aujourdhui", date(2026, 12, 2), date(2026, 12, 2)),
        ("depuis_lundi", date(2026, 11, 30), date(2026, 12, 2)),
        ("depuis_jeudi", date(2026, 11, 26), date(2026, 12, 2)),  # le jeudi précédent
        ("semaine", date(2026, 11, 26), date(2026, 12, 2)),
        ("mois", date(2026, 12, 1), date(2026, 12, 2)),
        ("annee", date(2026, 1, 1), date(2026, 12, 2)),
    ],
)
def test_periodes(code, du, au):
    p = periode(code, MERCREDI)
    assert (p.du, p.au) == (du, au)


def test_depuis_lundi_un_lundi_et_depuis_jeudi_un_jeudi():
    assert periode("depuis_lundi", date(2026, 11, 30)).du == date(2026, 11, 30)
    assert periode("depuis_jeudi", date(2026, 12, 3)).du == date(2026, 12, 3)


def test_periodes_precedentes():
    assert periode_precedente(periode("aujourdhui", MERCREDI)).du == date(2026, 12, 1)
    p = periode_precedente(periode("depuis_jeudi", MERCREDI))
    assert (p.du, p.au) == (date(2026, 11, 19), date(2026, 11, 25))
    # 31 mars -> comparé au 1er–28 février (pas de 31 février)
    p = periode_precedente(periode("mois", date(2026, 3, 31)))
    assert (p.du, p.au) == (date(2026, 2, 1), date(2026, 2, 28))
    # changement d'année : janvier 2027 comparé à décembre 2026
    p = periode_precedente(periode("mois", date(2027, 1, 15)))
    assert (p.du, p.au) == (date(2026, 12, 1), date(2026, 12, 15))
    # 29 février 2028 -> 28 février 2027
    p = periode_precedente(periode("annee", date(2028, 2, 29)))
    assert (p.du, p.au) == (date(2027, 1, 1), date(2027, 2, 28))


def test_periode_libre_invalide():
    with pytest.raises(PeriodeInvalide):
        periode("libre", MERCREDI, date(2026, 12, 5), date(2026, 12, 1))
    with pytest.raises(PeriodeInvalide):
        periode("libre", MERCREDI)


# ---------- Préparation ------------------------------------------------------------


@pytest.fixture
def moussa(pdv):
    return Utilisateur.objects.create_user(
        "moussa_t", password=MDP, role=Role.EMPLOYE, point_de_vente=pdv, first_name="Moussa", last_name="Diop"
    )


@pytest.fixture
def caissier_moussa(moussa, depart):
    c = client_de(moussa)
    assert c.post("/api/caisse/ouvrir/", {"caisse_ouverture": 50_000}, format="json").status_code == 201
    return c


def bilan(client_api, **params):
    r = client_api.get("/api/bilans/", {"periode": "aujourdhui", **params})
    assert r.status_code == 200, r.data
    return r.data


# ---------- Jeu de test section 11, scénario 1, dans le bilan -----------------------


def test_bilan_du_jeu_de_test(caissier, client_admin, pdv, wave):
    saisir(caissier, wave, "DEPOT", 50_000, 500)
    saisir(caissier, wave, "RETRAIT", 20_000, 300)
    client_a = Client.objects.create(point_de_vente=pdv, nom="Client A")
    pret = caissier.post(
        "/api/prets/", {"cle_idempotence": str(uuid.uuid4()), "montant": 10_000, "client": client_a.id}, format="json"
    ).data
    caissier.post(
        f"/api/prets/{pret['id']}/rembourser/", {"cle_idempotence": str(uuid.uuid4()), "montant": 4_000}, format="json"
    )
    b = bilan(client_admin)
    t = b["totaux"]
    assert (t["benefice"], t["depots"], t["retraits"], t["prets"], t["remboursements"]) == (
        800,
        50_000,
        20_000,
        10_000,
        4_000,
    )
    assert t["volume"] == 70_000 and t["nombre"] == 4
    assert b["par_service"][0]["nom"] == "Wave" and b["par_service"][0]["part_benefice"] == 100.0
    assert b["situation_fin"]["caisse"] == 124_800
    assert next(s for s in b["situation_fin"]["soldes"] if s["nom"] == "Wave")["solde"] == 170_000


# ---------- Section 11, scénario 2 : deux employés, écart de − 1 000 F --------------


def test_deux_employes_et_ecart_de_caisse(caissier, caissier_moussa, client_admin, employe, moussa, wave):
    saisir(caissier, wave, "DEPOT", 50_000, 500)  # Awa (employe_t)
    saisir(caissier_moussa, wave, "DEPOT", 30_000, 300)  # Moussa
    saisir(caissier_moussa, wave, "RETRAIT", 10_000, 200)

    # L'administrateur voit TOUTES les opérations des deux employés…
    assert client_admin.get("/api/operations/").data["count"] == 3
    # … et le bénéfice de chacun.
    b = bilan(client_admin)
    par_nom = {e["employe"]: e for e in b["par_employe"]}
    assert par_nom[employe.id]["commissions"] == 500
    assert par_nom[moussa.id]["commissions"] == 500
    assert b["totaux"]["benefice"] == 1_000

    # Caisse théorique de Moussa : 50 000 + 30 000 + 300 − 10 000 + 200 = 70 500. Il compte 1 000 F de moins.
    assert caissier_moussa.get("/api/caisse/").data["caisse_theorique"] == 70_500
    r = caissier_moussa.post("/api/caisse/cloturer/", {"cash_compte": 69_500}, format="json")
    assert r.status_code == 200
    assert r.data["ecarts"][0]["ecart"] == -1_000

    # Alerte rouge (critique) pour l'administrateur
    alerte = Alerte.objects.get(type="ECART_CAISSE")
    assert alerte.niveau == "CRITIQUE" and "− 1 000 F CFA" in alerte.message and alerte.employe == moussa

    # Écart visible dans le contrôle d'écart et dans le bilan par employé
    controles = client_admin.get("/api/controles/", {"ecart": "1"}).data
    assert len(controles) == 1 and controles[0]["employe"] == moussa.id and controles[0]["ecart_total"] == -1_000
    par_nom = {e["employe"]: e for e in bilan(client_admin)["par_employe"]}
    assert par_nom[moussa.id]["ecart_cash"] == -1_000 and par_nom[employe.id]["clotures"] == 0


# ---------- Clôture de caisse ------------------------------------------------------


def test_cloture_sans_ecart_ne_cree_pas_d_alerte(caissier, wave):
    saisir(caissier, wave, "DEPOT", 50_000, 500)
    r = caissier.post(
        "/api/caisse/cloturer/",
        {"cash_compte": 150_500, "soldes": [{"service": wave.id, "montant": 150_000}]},
        format="json",
    )
    assert [ligne["ecart"] for ligne in r.data["ecarts"]] == [0, 0]
    assert not Alerte.objects.exists()
    assert caissier.get("/api/caisse/").data["session"] is None  # la caisse est fermée


def test_ecart_sur_un_service(caissier, wave):
    r = caissier.post(
        "/api/caisse/cloturer/",
        {"cash_compte": 100_000, "soldes": [{"service": wave.id, "montant": 199_000}]},
        format="json",
    )
    ligne_wave = next(ligne for ligne in r.data["ecarts"] if ligne["cible"] == "Wave")
    assert (ligne_wave["theorique"], ligne_wave["reel"], ligne_wave["ecart"]) == (200_000, 199_000, -1_000)


def test_cloture_ecart_positif_alerte_attention(caissier):
    caissier.post("/api/caisse/cloturer/", {"cash_compte": 100_500}, format="json")
    assert Alerte.objects.get().niveau == "ATTENTION"


def test_cloture_sans_caisse_ouverte(employe, depart):
    r = client_de(employe).post("/api/caisse/cloturer/", {"cash_compte": 0}, format="json")
    assert r.status_code == 400


def test_cloture_service_en_double_refusee(caissier, wave):
    corps = {"cash_compte": 100_000, "soldes": [{"service": wave.id, "montant": 1}, {"service": wave.id, "montant": 2}]}
    assert caissier.post("/api/caisse/cloturer/", corps, format="json").status_code == 400
    assert caissier.get("/api/caisse/").data["session"] is not None  # rien n'a été enregistré


def test_cash_compte_negatif_refuse(caissier):
    assert caissier.post("/api/caisse/cloturer/", {"cash_compte": -1}, format="json").status_code == 400


def test_ecart_recalcule_si_operation_annulee_apres_cloture(caissier, client_admin, wave):
    """L'écart n'est pas figé : il suit le registre (règle d'or)."""
    op = saisir(caissier, wave, "DEPOT", 50_000, 500).data
    caissier.post("/api/caisse/cloturer/", {"cash_compte": 150_500}, format="json")
    assert client_admin.get("/api/controles/").data[0]["ecart_total"] == 0
    client_admin.post(f"/api/operations/{op['id']}/annuler/", {"motif": "Dépôt jamais reçu"}, format="json")
    assert client_admin.get("/api/controles/").data[0]["ecart_total"] == 50_500


# ---------- Bilans : annulations, changement de mois et d'année ---------------------


def test_operation_annulee_hors_bilan(caissier, client_admin, wave):
    op = saisir(caissier, wave, "DEPOT", 50_000, 500).data
    client_admin.post(f"/api/operations/{op['id']}/annuler/", {"motif": "Erreur de saisie"}, format="json")
    t = bilan(client_admin)["totaux"]
    assert (t["benefice"], t["nombre"], t["annulees"]) == (0, 0, 1)


def operation_le(session, service, quand, commission):
    return Operation.objects.create(
        point_de_vente=session.point_de_vente,
        session_caisse=session,
        employe=session.employe,
        service=service,
        type="DEPOT",
        montant=1_000,
        commission=commission,
        date_operation=timezone.make_aware(quand),
    )


def test_changement_de_mois_et_d_annee(caissier, client_admin, employe, wave):
    session = SessionCaisse.objects.get(employe=employe)
    operation_le(session, wave, datetime(2026, 12, 31, 23, 59), 100)  # dernière minute de 2026
    operation_le(session, wave, datetime(2027, 1, 1, 0, 1), 200)  # première minute de 2027

    def benefice(du, au):
        return bilan(client_admin, periode="libre", du=du, au=au)["totaux"]["benefice"]

    assert benefice("2026-12-01", "2026-12-31") == 100  # décembre
    assert benefice("2027-01-01", "2027-01-31") == 200  # janvier
    assert benefice("2026-01-01", "2026-12-31") == 100  # année 2026
    assert benefice("2026-12-31", "2027-01-01") == 300  # à cheval


def test_comparaison_avec_hier(caissier, client_admin, employe, wave):
    session = SessionCaisse.objects.get(employe=employe)
    hier = timezone.localtime() - timedelta(days=1)
    operation_le(session, wave, hier.replace(tzinfo=None), 400)
    saisir(caissier, wave, "DEPOT", 50_000, 500)
    comp = bilan(client_admin)["comparaison"]
    assert comp["totaux"]["benefice"] == 400 and comp["ecart_benefice"] == 100 and comp["variation_benefice"] == 25.0


def test_serie_par_jour_complete(client_admin, depart):
    b = bilan(client_admin, periode="libre", du="2026-11-01", au="2026-11-30")
    assert len(b["par_jour"]) == 30 and all(j["commissions"] == 0 for j in b["par_jour"])


def test_periode_libre_invalide_api(client_admin, depart):
    r = client_admin.get("/api/bilans/", {"periode": "libre", "du": "2026-12-05", "au": "2026-12-01"})
    assert r.status_code == 400


# ---------- Droits ---------------------------------------------------------------


def test_employe_n_a_pas_acces_aux_bilans(caissier):
    assert caissier.get("/api/bilans/").status_code == 403
    assert caissier.get("/api/bilans/export/", {"fichier": "pdf"}).status_code == 403
    assert caissier.get("/api/controles/").status_code == 403


def test_gerant_limite_a_son_point_de_vente(pdv, depart):
    gerant = Utilisateur.objects.create_user("g", password=MDP, role=Role.GERANT, point_de_vente=pdv)
    autre = PointDeVente.objects.create(nom="Autre")
    c = client_de(gerant)
    assert c.get("/api/bilans/").data["point_de_vente"]["id"] == pdv.id
    assert c.get("/api/bilans/", {"point_de_vente": autre.id}).status_code == 403


# ---------- Clôtures de période ----------------------------------------------------


def cloturer(client_api, pdv, type_="JOUR", jour=None):
    return client_api.post(
        "/api/clotures/",
        {"type": type_, "jour": str(jour or timezone.localdate()), "point_de_vente": pdv.id},
        format="json",
    )


def test_cloture_du_jour_refusee_si_caisses_ouvertes(caissier, client_admin, pdv):
    r = cloturer(client_admin, pdv)
    assert r.status_code == 400 and "encore ouvertes" in r.data["detail"]


def test_cloture_du_jour_puis_reouverture(caissier, client_admin, employe, pdv, wave):
    saisir(caissier, wave, "DEPOT", 50_000, 500)
    caissier.post("/api/caisse/cloturer/", {"cash_compte": 150_500}, format="json")
    r = cloturer(client_admin, pdv)
    assert r.status_code == 201
    # Période verrouillée : impossible de rouvrir une caisse et de saisir.
    r2 = caissier.post("/api/caisse/ouvrir/", {"caisse_ouverture": 0}, format="json")
    assert r2.status_code == 400 and "clôturée" in r2.data["detail"]
    # Le bilan reste consultable (et identique)
    assert bilan(client_admin)["totaux"]["benefice"] == 500
    # Réouverture : motif obligatoire, puis tracée
    rid = r.data["id"]
    assert client_admin.post(f"/api/clotures/{rid}/rouvrir/", {"motif": ""}, format="json").status_code == 400
    r3 = client_admin.post(f"/api/clotures/{rid}/rouvrir/", {"motif": "Oubli d'un retrait"}, format="json")
    assert r3.status_code == 200 and r3.data["statut"] == "ROUVERTE"
    assert caissier.post("/api/caisse/ouvrir/", {"caisse_ouverture": 0}, format="json").status_code == 201


def test_cloture_mois_non_termine_refusee(client_admin, pdv, depart):
    r = cloturer(client_admin, pdv, "MOIS")
    assert r.status_code == 400 and "pas terminé" in r.data["detail"]


def test_cloture_mois_passe(client_admin, pdv, depart):
    debut_mois = timezone.localdate().replace(day=1)
    r = cloturer(client_admin, pdv, "MOIS", debut_mois - timedelta(days=1))
    assert r.status_code == 201
    c = Cloture.objects.get()
    assert c.date_debut.day == 1 and c.date_fin == debut_mois - timedelta(days=1)
    assert cloturer(client_admin, pdv, "MOIS", c.date_debut).status_code == 400  # déjà clôturée


def test_seul_l_admin_cloture(caissier, pdv):
    gerant = Utilisateur.objects.create_user("g2", password=MDP, role=Role.GERANT, point_de_vente=pdv)
    assert cloturer(client_de(gerant), pdv).status_code == 403
    assert cloturer(caissier, pdv).status_code == 403


# ---------- Exports ----------------------------------------------------------------


def test_export_pdf(caissier, client_admin, wave):
    saisir(caissier, wave, "DEPOT", 50_000, 500)
    r = client_admin.get("/api/bilans/export/", {"fichier": "pdf", "periode": "mois"})
    assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    assert r.content.startswith(b"%PDF") and "bilan_mois_" in r["Content-Disposition"]


def test_export_excel(caissier, client_admin, wave):
    saisir(caissier, wave, "DEPOT", 50_000, 500)
    r = client_admin.get("/api/bilans/export/", {"fichier": "xlsx"})
    assert r.status_code == 200
    classeur = load_workbook(io.BytesIO(r.content))
    assert classeur.sheetnames == ["Synthèse", "Par service", "Par employé", "Par jour", "Opérations"]
    assert classeur["Synthèse"]["B2"].value == 500  # bénéfice
    assert classeur["Opérations"].max_row == 2  # en-tête + 1 opération


def test_export_format_inconnu(client_admin, depart):
    assert client_admin.get("/api/bilans/export/", {"fichier": "doc"}).status_code == 400
