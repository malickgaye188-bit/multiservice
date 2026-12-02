"""
Périodes des bilans, toutes calculées à la date du jour (heure de Dakar).

    aujourdhui    : aujourd'hui
    depuis_lundi  : du dernier lundi (inclus) à aujourd'hui
    depuis_jeudi  : du dernier jeudi (inclus) à aujourd'hui
    semaine       : les 7 derniers jours
    mois          : du 1er du mois à aujourd'hui
    annee         : du 1er janvier à aujourd'hui
    libre         : dates choisies (du ... au ...)

Chaque période a une « période précédente » de même nature, pour la comparaison :
hier, la semaine d'avant (même jours), le mois d'avant (jusqu'au même jour),
l'année d'avant, ou la période de même durée juste avant.
"""

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

LUNDI, JEUDI = 0, 3

LIBELLES = {
    "aujourdhui": "Aujourd'hui",
    "depuis_lundi": "Depuis lundi",
    "depuis_jeudi": "Depuis jeudi",
    "semaine": "7 derniers jours",
    "mois": "Mois en cours",
    "annee": "Année en cours",
    "libre": "Période libre",
}
DUREE_MAX_JOURS = 366 * 3


class PeriodeInvalide(ValueError):
    pass


@dataclass(frozen=True)
class Periode:
    code: str
    du: date
    au: date

    @property
    def libelle(self) -> str:
        return f"{LIBELLES[self.code]} ({self.du:%d/%m/%Y} – {self.au:%d/%m/%Y})"

    @property
    def nb_jours(self) -> int:
        return (self.au - self.du).days + 1


def dernier_jour_de_semaine(jour: date, jour_semaine: int) -> date:
    """Le plus récent `jour_semaine` (0 = lundi) avant ou égal à `jour`."""
    return jour - timedelta(days=(jour.weekday() - jour_semaine) % 7)


def meme_jour_borne(annee: int, mois: int, jour: int) -> date:
    """Même numéro de jour, ramené au dernier jour du mois si besoin (31 -> 30, 29/02 -> 28/02)."""
    return date(annee, mois, min(jour, calendar.monthrange(annee, mois)[1]))


def periode(code: str, aujourd_hui: date, du: date | None = None, au: date | None = None) -> Periode:
    if code == "aujourdhui":
        return Periode(code, aujourd_hui, aujourd_hui)
    if code == "depuis_lundi":
        return Periode(code, dernier_jour_de_semaine(aujourd_hui, LUNDI), aujourd_hui)
    if code == "depuis_jeudi":
        return Periode(code, dernier_jour_de_semaine(aujourd_hui, JEUDI), aujourd_hui)
    if code == "semaine":
        return Periode(code, aujourd_hui - timedelta(days=6), aujourd_hui)
    if code == "mois":
        return Periode(code, aujourd_hui.replace(day=1), aujourd_hui)
    if code == "annee":
        return Periode(code, date(aujourd_hui.year, 1, 1), aujourd_hui)
    if code == "libre":
        if du is None or au is None:
            raise PeriodeInvalide("Choisissez les deux dates de la période.")
        if du > au:
            raise PeriodeInvalide("La date de début doit précéder la date de fin.")
        if (au - du).days + 1 > DUREE_MAX_JOURS:
            raise PeriodeInvalide("Période trop longue (3 ans maximum).")
        return Periode(code, du, au)
    raise PeriodeInvalide(f"Période inconnue : {code}.")


def periode_precedente(p: Periode) -> Periode:
    if p.code == "mois":
        mois_prec = p.du - timedelta(days=1)  # dernier jour du mois précédent
        return Periode(p.code, mois_prec.replace(day=1), meme_jour_borne(mois_prec.year, mois_prec.month, p.au.day))
    if p.code == "annee":
        annee = p.du.year - 1
        return Periode(p.code, date(annee, 1, 1), meme_jour_borne(annee, p.au.month, p.au.day))
    if p.code in ("depuis_lundi", "depuis_jeudi"):
        return Periode(p.code, p.du - timedelta(days=7), p.au - timedelta(days=7))
    # aujourd'hui, 7 jours, libre : même durée, juste avant
    return Periode(p.code, p.du - timedelta(days=p.nb_jours), p.du - timedelta(days=1))
