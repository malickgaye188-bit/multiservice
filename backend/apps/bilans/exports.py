"""
Exports d'un bilan en PDF (reportlab) et en Excel (openpyxl).

Les deux fichiers sont produits à partir du MÊME dictionnaire que celui
affiché à l'écran (calculs.bilan) : les chiffres sont donc forcément identiques.
"""

from io import BytesIO

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

VERT = colors.HexColor("#047857")

LIGNES_SYNTHESE = [
    ("Bénéfice (commissions)", "benefice"),
    ("Volume traité (dépôts + retraits)", "volume"),
    ("Dépôts", "depots"),
    ("Retraits", "retraits"),
    ("Prêts accordés", "prets"),
    ("Remboursements reçus", "remboursements"),
    ("Approvisionnements", "approvisionnements"),
    ("Rapatriements", "rapatriements"),
]


def f(montant: int) -> str:
    """124800 -> '124 800 F CFA' (espace simple : compatible avec toutes les polices PDF)."""
    signe = "-" if montant < 0 else ""
    return f"{signe}{abs(montant):,} F CFA".replace(",", " ")


def date_fr(d) -> str:
    return d.strftime("%d/%m/%Y")


def variation_texte(v) -> str:
    if v is None:
        return "pas de base de comparaison"
    return f"{'+' if v > 0 else ''}{v:.1f} %".replace(".", ",")


def nom_fichier(b: dict, extension: str) -> str:
    p = b["periode"]
    return f"bilan_{p['code']}_{p['du']:%Y-%m-%d}_{p['au']:%Y-%m-%d}.{extension}"


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
def _tableau(donnees, largeurs, aligner_droite_depuis=1):
    t = Table(donnees, colWidths=largeurs, repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), VERT),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("ALIGN", (aligner_droite_depuis, 0), (-1, -1), "RIGHT"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    return t


def bilan_pdf(b: dict) -> bytes:
    tampon = BytesIO()
    doc = SimpleDocTemplate(
        tampon,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title="Bilan multiservice",
        author="Plateforme multiservice",
    )
    styles = getSampleStyleSheet()
    titre, sous_titre, normal = styles["Title"], styles["Heading2"], styles["Normal"]
    t, comp = b["totaux"], b["comparaison"]
    lieu = b["point_de_vente"]["nom"] if b["point_de_vente"] else "Tous les points de vente"
    elements = [
        Paragraph("Bilan multiservice", titre),
        Paragraph(f"{b['periode']['libelle']} — {lieu}", normal),
        Paragraph(
            f"Calculé le {timezone.localtime(b['calcule_le']):%d/%m/%Y à %H:%M} (GMT) "
            "à partir des opérations enregistrées.",
            normal,
        ),
        Spacer(1, 6 * mm),
        Paragraph("Synthèse", sous_titre),
    ]
    synthese = [["Indicateur", "Montant"]] + [[libelle, f(t[cle])] for libelle, cle in LIGNES_SYNTHESE]
    synthese += [["Opérations validées", str(t["nombre"])], ["Opérations annulées", str(t["annulees"])]]
    elements.append(_tableau(synthese, [110 * mm, 60 * mm]))
    elements += [
        Spacer(1, 3 * mm),
        Paragraph(
            f"Comparaison avec la période du {date_fr(comp['periode']['du'])} au {date_fr(comp['periode']['au'])} : "
            f"bénéfice {f(comp['totaux']['benefice'])} ({variation_texte(comp['variation_benefice'])}), "
            f"volume {f(comp['totaux']['volume'])} ({variation_texte(comp['variation_volume'])}).",
            normal,
        ),
        Spacer(1, 5 * mm),
        Paragraph("Par service", sous_titre),
    ]
    lignes = [["Service", "Opér.", "Dépôts", "Retraits", "Commissions", "Part"]]
    lignes += [
        [
            s["nom"],
            str(s["nombre"]),
            f(s["depots"]),
            f(s["retraits"]),
            f(s["commissions"]),
            f"{s['part_benefice']:.1f} %".replace(".", ","),
        ]
        for s in b["par_service"]
    ] or [["Aucune opération", "", "", "", "", ""]]
    elements.append(_tableau(lignes, [38 * mm, 14 * mm, 35 * mm, 35 * mm, 32 * mm, 16 * mm]))

    elements += [Spacer(1, 5 * mm), Paragraph("Par employé", sous_titre)]
    lignes = [["Employé", "Opér.", "Volume", "Commissions", "Annulées", "Écart de caisse"]]
    lignes += [
        [
            e["nom"],
            str(e["nombre"]),
            f(e["volume"]),
            f(e["commissions"]),
            str(e["annulees"]),
            f(e["ecart_cash"]) if e["clotures"] else "pas de clôture",
        ]
        for e in b["par_employe"]
    ] or [["Aucune opération", "", "", "", "", ""]]
    elements.append(_tableau(lignes, [42 * mm, 14 * mm, 35 * mm, 30 * mm, 18 * mm, 31 * mm]))

    fin = b["situation_fin"]
    elements += [Spacer(1, 5 * mm), Paragraph(f"Situation théorique au {date_fr(b['periode']['au'])}", sous_titre)]
    lignes = [["Compte", "Solde théorique"], ["Caisse (cash)", f(fin["caisse"])]]
    lignes += [[s["nom"], f(s["solde"])] for s in fin["soldes"]]
    elements.append(_tableau(lignes, [110 * mm, 60 * mm]))

    doc.build(elements)
    return tampon.getvalue()


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------
FORMAT_FCFA = '#,##0" F CFA";-#,##0" F CFA"'
ENTETE = PatternFill("solid", fgColor="047857")


def _feuille(classeur, titre, entetes, lignes, colonnes_montant=()):
    ws = classeur.create_sheet(titre)
    ws.append(entetes)
    for cellule in ws[1]:
        cellule.font = Font(bold=True, color="FFFFFF")
        cellule.fill = ENTETE
        cellule.alignment = Alignment(horizontal="center")
    for ligne in lignes:
        ws.append(ligne)
    for col in colonnes_montant:
        for cellule in ws.iter_rows(min_row=2, min_col=col, max_col=col):
            cellule[0].number_format = FORMAT_FCFA
    for i, entete in enumerate(entetes, start=1):
        ws.column_dimensions[get_column_letter(i)].width = max(14, len(entete) + 4)
    ws.freeze_panes = "A2"
    return ws


def bilan_excel(b: dict, operations=None) -> bytes:
    """Classeur : synthèse, par service, par employé, par jour, et (optionnel) détail des opérations."""
    classeur = Workbook()
    classeur.remove(classeur.active)
    t, comp = b["totaux"], b["comparaison"]
    lieu = b["point_de_vente"]["nom"] if b["point_de_vente"] else "Tous les points de vente"

    ws = _feuille(
        classeur,
        "Synthèse",
        ["Indicateur", "Période", "Période précédente"],
        [[libelle, t[cle], comp["totaux"][cle]] for libelle, cle in LIGNES_SYNTHESE]
        + [
            ["Opérations validées", t["nombre"], comp["totaux"]["nombre"]],
            ["Opérations annulées", t["annulees"], comp["totaux"]["annulees"]],
        ],
        colonnes_montant=(2, 3),
    )
    for cellule in ws.iter_rows(min_row=len(LIGNES_SYNTHESE) + 2, min_col=2, max_col=3):
        for c in cellule:
            c.number_format = "0"
    ws.column_dimensions["A"].width = 36
    ws.append([])
    ws.append(["Période", b["periode"]["libelle"]])
    ws.append(["Période précédente", f"{date_fr(comp['periode']['du'])} – {date_fr(comp['periode']['au'])}"])
    ws.append(["Point de vente", lieu])
    ws.append(["Calculé le", timezone.localtime(b["calcule_le"]).strftime("%d/%m/%Y %H:%M")])

    _feuille(
        classeur,
        "Par service",
        ["Service", "Opérations", "Annulées", "Dépôts", "Retraits", "Volume", "Commissions", "Part du bénéfice (%)"],
        [
            [
                s["nom"],
                s["nombre"],
                s["annulees"],
                s["depots"],
                s["retraits"],
                s["volume"],
                s["commissions"],
                s["part_benefice"],
            ]
            for s in b["par_service"]
        ],
        colonnes_montant=(4, 5, 6, 7),
    )
    _feuille(
        classeur,
        "Par employé",
        ["Employé", "Opérations", "Annulées", "Volume", "Commissions", "Prêts", "Clôtures", "Écart de caisse"],
        [
            [
                e["nom"],
                e["nombre"],
                e["annulees"],
                e["volume"],
                e["commissions"],
                e["prets"],
                e["clotures"],
                e["ecart_cash"],
            ]
            for e in b["par_employe"]
        ],
        colonnes_montant=(4, 5, 6, 8),
    )
    ws = _feuille(
        classeur,
        "Par jour",
        ["Jour", "Opérations", "Volume", "Commissions"],
        [[j["jour"], j["nombre"], j["volume"], j["commissions"]] for j in b["par_jour"]],
        colonnes_montant=(3, 4),
    )
    for cellule in ws.iter_rows(min_row=2, min_col=1, max_col=1):
        cellule[0].number_format = "DD/MM/YYYY"

    if operations is not None:
        ws = _feuille(
            classeur,
            "Opérations",
            [
                "N°",
                "Date",
                "Type",
                "Service",
                "Montant",
                "Commission",
                "Référence",
                "Saisie par",
                "Statut",
                "Motif d'annulation",
            ],
            [
                [
                    o.id,
                    timezone.localtime(o.date_operation).replace(tzinfo=None),
                    o.get_type_display(),
                    o.service.nom if o.service_id else "Caisse",
                    o.montant,
                    o.commission,
                    o.reference,
                    o.employe.get_full_name() or o.employe.username,
                    o.get_statut_display(),
                    o.motif_annulation,
                ]
                for o in operations
            ],
            colonnes_montant=(5, 6),
        )
        for cellule in ws.iter_rows(min_row=2, min_col=2, max_col=2):
            cellule[0].number_format = "DD/MM/YYYY HH:MM"

    tampon = BytesIO()
    classeur.save(tampon)
    return tampon.getvalue()
