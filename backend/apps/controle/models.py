"""
Contrôle : vérifications de caisse, clôtures de période et alertes.

  - Controle : à la clôture de sa session, l'employé saisit ce qu'il CONSTATE
    (cash compté, solde réel de chaque service). Seule la valeur réelle est
    stockée ; l'écart = réel − théorique est recalculé à partir du registre.
  - Cloture  : verrouille un jour, un mois ou une année. Une période clôturée
    n'accepte plus ni nouvelle opération ni annulation. La réouverture est
    possible mais toujours tracée (qui, quand, pourquoi).
  - Alerte   : message généré automatiquement (solde bas, écart, etc.).
"""

from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Controle(models.Model):
    session_caisse = models.ForeignKey("caisse.SessionCaisse", on_delete=models.PROTECT, related_name="controles")
    # Service vide = contrôle du cash ; rempli = contrôle du solde de ce service.
    service = models.ForeignKey(
        "referentiel.Service", on_delete=models.PROTECT, null=True, blank=True, related_name="controles"
    )
    montant_reel = models.PositiveBigIntegerField("montant réel constaté (F CFA)")
    commentaire = models.CharField(max_length=255, blank=True)
    saisi_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    saisi_le = models.DateTimeField("saisi le", auto_now_add=True)

    class Meta:
        db_table = "controles"
        verbose_name = "contrôle de caisse"
        verbose_name_plural = "contrôles de caisse"
        constraints = [
            models.UniqueConstraint(
                fields=["session_caisse", "service"],
                condition=Q(service__isnull=False),
                name="controles_unique_service",
            ),
            models.UniqueConstraint(
                fields=["session_caisse"], condition=Q(service__isnull=True), name="controles_unique_cash"
            ),
        ]

    def __str__(self) -> str:
        cible = self.service.nom if self.service_id else "Cash"
        return f"Contrôle {cible} — session {self.session_caisse_id}"


class TypeCloture(models.TextChoices):
    JOUR = "JOUR", "Jour"
    MOIS = "MOIS", "Mois"
    ANNEE = "ANNEE", "Année"


class StatutCloture(models.TextChoices):
    CLOTUREE = "CLOTUREE", "Clôturée"
    ROUVERTE = "ROUVERTE", "Rouverte"


class Cloture(models.Model):
    point_de_vente = models.ForeignKey("referentiel.PointDeVente", on_delete=models.PROTECT, related_name="clotures")
    type = models.CharField(max_length=6, choices=TypeCloture.choices)
    date_debut = models.DateField("début de la période")
    date_fin = models.DateField("fin de la période (incluse)")
    statut = models.CharField(max_length=10, choices=StatutCloture.choices, default=StatutCloture.CLOTUREE)
    cloturee_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    cloturee_le = models.DateTimeField("clôturée le", auto_now_add=True)
    rouverte_par = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    rouverte_le = models.DateTimeField("rouverte le", null=True, blank=True)
    motif_reouverture = models.TextField("motif de réouverture", blank=True)

    class Meta:
        db_table = "clotures"
        verbose_name = "clôture"
        ordering = ["-date_debut"]
        constraints = [
            models.CheckConstraint(name="clotures_periode_valide", condition=Q(date_fin__gte=F("date_debut"))),
            # Une seule clôture ACTIVE pour une même période d'un point de vente.
            models.UniqueConstraint(
                fields=["point_de_vente", "type", "date_debut"],
                condition=Q(statut="CLOTUREE"),
                name="clotures_unique_active",
            ),
            # Une réouverture est toujours justifiée.
            models.CheckConstraint(
                name="clotures_reouverture_tracee",
                condition=(
                    Q(statut="CLOTUREE")
                    | (
                        Q(statut="ROUVERTE", rouverte_par__isnull=False, rouverte_le__isnull=False)
                        & ~Q(motif_reouverture="")
                    )
                ),
            ),
        ]
        indexes = [models.Index(fields=["point_de_vente", "statut", "date_debut", "date_fin"])]

    def __str__(self) -> str:
        return f"Clôture {self.get_type_display()} {self.date_debut:%d/%m/%Y}–{self.date_fin:%d/%m/%Y}"


class TypeAlerte(models.TextChoices):
    SOLDE_BAS = "SOLDE_BAS", "Solde bas"
    ECART_CAISSE = "ECART_CAISSE", "Écart de caisse"
    MONTANT_INHABITUEL = "MONTANT_INHABITUEL", "Montant inhabituel"
    ANNULATIONS_REPETEES = "ANNULATIONS_REPETEES", "Annulations répétées"
    PRET_EN_RETARD = "PRET_EN_RETARD", "Prêt en retard"


class NiveauAlerte(models.TextChoices):
    INFO = "INFO", "Information"
    ATTENTION = "ATTENTION", "Attention"
    CRITIQUE = "CRITIQUE", "Critique"


class Alerte(models.Model):
    point_de_vente = models.ForeignKey("referentiel.PointDeVente", on_delete=models.PROTECT, related_name="alertes")
    type = models.CharField(max_length=25, choices=TypeAlerte.choices)
    niveau = models.CharField(max_length=10, choices=NiveauAlerte.choices, default=NiveauAlerte.ATTENTION)
    message = models.CharField(max_length=255)
    # Liens facultatifs vers l'objet concerné (un seul est généralement rempli).
    service = models.ForeignKey(
        "referentiel.Service", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    operation = models.ForeignKey("caisse.Operation", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    session_caisse = models.ForeignKey(
        "caisse.SessionCaisse", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    employe = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    pret = models.ForeignKey("credits.Pret", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    traitee = models.BooleanField("traitée", default=False)
    traitee_par = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    traitee_le = models.DateTimeField("traitée le", null=True, blank=True)
    cree_le = models.DateTimeField("créée le", auto_now_add=True)

    class Meta:
        db_table = "alertes"
        ordering = ["-cree_le"]
        indexes = [models.Index(fields=["point_de_vente", "traitee", "cree_le"])]

    def __str__(self) -> str:
        return f"[{self.get_niveau_display()}] {self.message}"
