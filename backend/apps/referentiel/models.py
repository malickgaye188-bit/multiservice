"""
Référentiel : les « paramètres » de la plateforme, gérés par l'administrateur.

  - PointDeVente     : une boutique (la boutique du père, puis d'autres).
  - Service          : Wave, Orange Money, Free Money… (ajoutables à volonté).
  - SoldeDepart      : la caisse et le solde de chaque service au démarrage.
  - BaremeCommission : grille qui PROPOSE une commission selon le montant.
  - ConnexionService : prépare l'import automatique futur (CSV/Excel puis API).

Règle : tous les montants sont des entiers en francs CFA (PositiveBigIntegerField),
jamais des nombres à virgule, pour éviter toute erreur d'arrondi.
"""

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import F, Q

couleur_hex = RegexValidator(r"^#[0-9A-Fa-f]{6}$", "Couleur au format #RRGGBB.")


class PointDeVente(models.Model):
    nom = models.CharField(max_length=120, unique=True)
    adresse = models.CharField(max_length=255, blank=True)
    telephone = models.CharField("téléphone", max_length=20, blank=True)
    actif = models.BooleanField(default=True)
    cree_le = models.DateTimeField("créé le", auto_now_add=True)

    class Meta:
        db_table = "points_de_vente"
        verbose_name = "point de vente"
        verbose_name_plural = "points de vente"
        ordering = ["nom"]

    def __str__(self) -> str:
        return self.nom


class Service(models.Model):
    """
    Un système de transaction d'argent. Le nom et la couleur sont constants
    dans toute l'application (on n'utilise pas les logos protégés des opérateurs).
    """

    nom = models.CharField(max_length=60, unique=True)
    code = models.SlugField(max_length=30, unique=True, help_text="Identifiant court, ex. wave")
    couleur = models.CharField(max_length=7, validators=[couleur_hex], default="#2563EB")
    actif = models.BooleanField(default=True, help_text="Un service inactif ne peut plus recevoir d'opérations.")
    ordre = models.PositiveSmallIntegerField(default=0, help_text="Ordre d'affichage des boutons.")
    seuil_alerte_solde = models.PositiveBigIntegerField(
        "seuil d'alerte de solde (F CFA)",
        default=0,
        help_text="Alerte quand le solde théorique passe sous ce montant (0 = pas d'alerte).",
    )
    seuil_confirmation = models.PositiveBigIntegerField(
        "seuil de confirmation (F CFA)",
        default=500_000,
        help_text="Au-dessus de ce montant, l'employé doit confirmer l'opération.",
    )
    cree_le = models.DateTimeField("créé le", auto_now_add=True)

    class Meta:
        db_table = "services"
        ordering = ["ordre", "nom"]

    def __str__(self) -> str:
        return self.nom


class SoldeDepart(models.Model):
    """
    Point de départ des calculs pour un point de vente, à une date donnée.
      - service vide  -> c'est la caisse (cash) ;
      - service rempli -> c'est le solde électronique de ce service.
    Les soldes théoriques = solde de départ + effet des opérations depuis date_effet.
    """

    point_de_vente = models.ForeignKey(PointDeVente, on_delete=models.PROTECT, related_name="soldes_depart")
    service = models.ForeignKey(
        Service,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="soldes_depart",
        help_text="Laisser vide pour la caisse (cash).",
    )
    montant = models.PositiveBigIntegerField("montant (F CFA)")
    date_effet = models.DateField("date d'effet")
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    cree_le = models.DateTimeField("créé le", auto_now_add=True)

    class Meta:
        db_table = "soldes_depart"
        verbose_name = "solde de départ"
        verbose_name_plural = "soldes de départ"
        constraints = [
            # Un seul solde de départ par (point de vente, service, date).
            models.UniqueConstraint(
                fields=["point_de_vente", "service", "date_effet"],
                condition=Q(service__isnull=False),
                name="soldes_depart_unique_service",
            ),
            # Et une seule caisse de départ par (point de vente, date).
            # (Deux règles car en SQL, NULL n'est jamais égal à NULL.)
            models.UniqueConstraint(
                fields=["point_de_vente", "date_effet"],
                condition=Q(service__isnull=True),
                name="soldes_depart_unique_caisse",
            ),
        ]

    def __str__(self) -> str:
        cible = self.service.nom if self.service_id else "Caisse"
        return f"{cible} — {self.montant} F au {self.date_effet:%d/%m/%Y}"


class TypeBareme(models.TextChoices):
    DEPOT = "DEPOT", "Dépôt"
    RETRAIT = "RETRAIT", "Retrait"


class BaremeCommission(models.Model):
    """
    Une tranche de la grille de commission d'un service.
    Commission proposée = commission_fixe + montant × taux_pour_10000 / 10000 (arrondi à l'entier inférieur).
    L'employé peut toujours corriger la commission proposée : la valeur
    réellement perçue est celle enregistrée sur l'opération.
    """

    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name="baremes")
    type_operation = models.CharField("type d'opération", max_length=10, choices=TypeBareme.choices)
    montant_min = models.PositiveBigIntegerField("montant minimum (inclus)")
    montant_max = models.PositiveBigIntegerField(
        "montant maximum (inclus)", null=True, blank=True, help_text="Vide = sans limite."
    )
    commission_fixe = models.PositiveBigIntegerField("commission fixe (F CFA)", default=0)
    taux_pour_10000 = models.PositiveIntegerField(
        "taux (pour 10 000)", default=0, help_text="Ex. 100 = 1 %. Entier pour éviter les virgules."
    )
    actif = models.BooleanField(default=True)

    class Meta:
        db_table = "baremes_commission"
        verbose_name = "tranche de barème de commission"
        verbose_name_plural = "barèmes de commission"
        ordering = ["service", "type_operation", "montant_min"]
        constraints = [
            models.CheckConstraint(
                name="baremes_tranche_coherente",
                condition=Q(montant_max__isnull=True) | Q(montant_max__gte=F("montant_min")),
            ),
        ]
        indexes = [models.Index(fields=["service", "type_operation", "actif"])]

    def calculer(self, montant: int) -> int:
        """Commission proposée pour un montant (calcul 100 % entier)."""
        return self.commission_fixe + (montant * self.taux_pour_10000) // 10_000

    def __str__(self) -> str:
        borne = f"{self.montant_max}" if self.montant_max is not None else "∞"
        return f"{self.service} {self.get_type_operation_display()} {self.montant_min}–{borne}"


class ModeConnexion(models.TextChoices):
    MANUEL = "MANUEL", "Saisie manuelle"
    IMPORT = "IMPORT", "Import de relevé (CSV / Excel)"
    API = "API", "API de l'opérateur"


class ConnexionService(models.Model):
    """
    Prépare l'automatisation future, service par service.
    Aujourd'hui tout est en mode MANUEL : la plateforme N'APPELLE AUCUNE API
    d'opérateur. Aucun identifiant ni secret n'est stocké ici : si une API est
    un jour branchée, ses clés iront dans des variables d'environnement dont
    on ne garde que le NOM dans `configuration`.
    """

    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name="connexions")
    point_de_vente = models.ForeignKey(PointDeVente, on_delete=models.CASCADE, related_name="connexions")
    mode = models.CharField(max_length=10, choices=ModeConnexion.choices, default=ModeConnexion.MANUEL)
    configuration = models.JSONField(
        default=dict,
        blank=True,
        help_text="Paramètres NON secrets (ex. correspondance des colonnes du CSV).",
    )
    actif = models.BooleanField(default=False)
    dernier_import_le = models.DateTimeField("dernier import le", null=True, blank=True)

    class Meta:
        db_table = "connexions_services"
        verbose_name = "connexion de service"
        verbose_name_plural = "connexions de services"
        constraints = [
            models.UniqueConstraint(fields=["service", "point_de_vente"], name="connexions_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.service} @ {self.point_de_vente} ({self.get_mode_display()})"
