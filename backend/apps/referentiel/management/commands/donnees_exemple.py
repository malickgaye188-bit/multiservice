"""
Commande : python manage.py donnees_exemple

Remplit la base avec des données de démonstration :
  - 1 point de vente « Boutique principale » ;
  - 1 administrateur, 1 gérant, 2 employés ;
  - les 10 services du Sénégal cités dans le cahier des charges ;
  - les soldes de départ (caisse 100 000 F, Wave 200 000 F…) ;
  - des barèmes de commission D'EXEMPLE (à remplacer par les vrais) ;
  - 2 clients.

La commande est idempotente : la relancer ne crée pas de doublons.
Elle refuse de tourner en production (DEBUG désactivé) sans --force, pour ne
jamais créer de comptes avec un mot de passe de démonstration sur le vrai site.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.comptes.models import Role, Utilisateur
from apps.credits.models import Client
from apps.referentiel.models import (
    BaremeCommission,
    ConnexionService,
    ModeConnexion,
    PointDeVente,
    Service,
    SoldeDepart,
)

# (nom, code, couleur). Couleurs choisies pour être distinctes entre elles et
# lisibles sur fond blanc ; ce ne sont PAS les chartes ni logos des opérateurs.
SERVICES = [
    ("Wave", "wave", "#0EA5E9"),
    ("Orange Money", "orange-money", "#F97316"),
    ("Free Money", "free-money", "#DC2626"),
    ("Wizall", "wizall", "#7C3AED"),
    ("Kapay", "kapay", "#0D9488"),
    ("Western Union", "western-union", "#CA8A04"),
    ("Ria", "ria", "#DB2777"),
    ("Baobab", "baobab", "#15803D"),
    ("Ecobank", "ecobank", "#1E40AF"),
    ("Canal Plus", "canal-plus", "#374151"),
]

# Soldes électroniques de départ (en F CFA). La caisse cash démarre à 100 000 F.
SOLDES_DEPART = {"wave": 200_000, "orange-money": 150_000, "free-money": 50_000}
CAISSE_DEPART = 100_000

# Barèmes FICTIFS pour la démonstration : (code, type, min, max, fixe, taux/10000).
# Les vrais barèmes dépendent des contrats de la boutique avec chaque opérateur.
BAREMES_EXEMPLE = [
    ("wave", "DEPOT", 1, None, 0, 100),  # 1 % du montant
    ("wave", "RETRAIT", 1, None, 0, 150),  # 1,5 %
    ("orange-money", "DEPOT", 1, 50_000, 250, 0),
    ("orange-money", "DEPOT", 50_001, None, 500, 0),
    ("orange-money", "RETRAIT", 1, None, 0, 100),
]

COMPTES = [
    # (identifiant, prénom, nom, rôle, rattaché au point de vente ?)
    ("admin", "Propriétaire", "Boutique", Role.ADMIN, False),
    ("gerant", "Fatou", "Sarr", Role.GERANT, True),
    ("awa", "Awa", "Ndiaye", Role.EMPLOYE, True),
    ("moussa", "Moussa", "Diop", Role.EMPLOYE, True),
]


class Command(BaseCommand):
    help = "Crée les données de démonstration (point de vente, comptes, services, soldes)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--mot-de-passe",
            default="Demo-Senegal-2026",
            help="Mot de passe donné aux comptes de démonstration créés.",
        )
        parser.add_argument("--force", action="store_true", help="Autorise l'exécution hors mode DEBUG.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG and not options["force"]:
            raise CommandError("Refusé hors développement (DEBUG=false). Ajoutez --force si vous êtes sûr.")

        mdp = options["mot_de_passe"]
        aujourd_hui = timezone.localdate()

        pdv, _ = PointDeVente.objects.get_or_create(
            nom="Boutique principale",
            defaults={"adresse": "Dakar, Sénégal", "telephone": "+221 33 000 00 00"},
        )

        # --- Comptes ---------------------------------------------------------
        utilisateurs = {}
        for identifiant, prenom, nom, role, avec_pdv in COMPTES:
            user, cree = Utilisateur.objects.get_or_create(
                username=identifiant,
                defaults={
                    "first_name": prenom,
                    "last_name": nom,
                    "role": role,
                    "point_de_vente": pdv if avec_pdv else None,
                    # Seul l'administrateur accède aussi à l'interface d'admin Django (secours).
                    "is_staff": role == Role.ADMIN,
                    "is_superuser": role == Role.ADMIN,
                },
            )
            if cree:
                user.set_password(mdp)  # mot de passe haché, jamais stocké en clair
                user.save()
            utilisateurs[identifiant] = user
        admin = utilisateurs["admin"]

        # --- Services, connexions (mode manuel) ------------------------------
        services = {}
        for ordre, (nom, code, couleur) in enumerate(SERVICES, start=1):
            service, _ = Service.objects.get_or_create(
                code=code,
                defaults={
                    "nom": nom,
                    "couleur": couleur,
                    "ordre": ordre,
                    # Seuil d'alerte seulement pour les services qui ont un solde de départ.
                    "seuil_alerte_solde": 25_000 if code in SOLDES_DEPART else 0,
                },
            )
            services[code] = service
            ConnexionService.objects.get_or_create(
                service=service, point_de_vente=pdv, defaults={"mode": ModeConnexion.MANUEL}
            )

        # --- Soldes de départ -------------------------------------------------
        if not SoldeDepart.objects.filter(point_de_vente=pdv, service__isnull=True).exists():
            SoldeDepart.objects.create(
                point_de_vente=pdv, service=None, montant=CAISSE_DEPART, date_effet=aujourd_hui, cree_par=admin
            )
        for code, service in services.items():
            if not SoldeDepart.objects.filter(point_de_vente=pdv, service=service).exists():
                SoldeDepart.objects.create(
                    point_de_vente=pdv,
                    service=service,
                    montant=SOLDES_DEPART.get(code, 0),
                    date_effet=aujourd_hui,
                    cree_par=admin,
                )

        # --- Barèmes d'exemple -----------------------------------------------
        for code, type_op, mini, maxi, fixe, taux in BAREMES_EXEMPLE:
            BaremeCommission.objects.get_or_create(
                service=services[code],
                type_operation=type_op,
                montant_min=mini,
                defaults={"montant_max": maxi, "commission_fixe": fixe, "taux_pour_10000": taux},
            )

        # --- Clients ----------------------------------------------------------
        Client.objects.get_or_create(point_de_vente=pdv, nom="Client A", defaults={"telephone": "+221770000001"})
        Client.objects.get_or_create(point_de_vente=pdv, nom="Client B", defaults={"telephone": "+221780000002"})

        self.stdout.write(self.style.SUCCESS("Données d'exemple prêtes."))
        self.stdout.write(f"  Comptes : {', '.join(utilisateurs)} (mot de passe : {mdp})")
        self.stdout.write(
            f"  Services : {len(services)} — Caisse de départ : {CAISSE_DEPART:,} F CFA".replace(",", " ")
        )
        self.stdout.write(self.style.WARNING("  Les barèmes de commission sont FICTIFS : remplacez-les par les vrais."))
