"""
Caisse : sessions de caisse et REGISTRE DES OPÉRATIONS.

Le registre (`operations`) est la source unique de vérité :
  - on n'y fait que des AJOUTS ;
  - une erreur se corrige par une ANNULATION motivée (la ligne reste visible
    mais sort des calculs), jamais par une suppression ni une modification ;
  - tous les bilans (caisse, soldes, bénéfice) sont RECALCULÉS à partir de lui,
    jamais saisis ni stockés comme chiffres figés.

Cette règle est garantie à deux niveaux :
  1. dans le code Python (méthodes save/delete ci-dessous) ;
  2. dans la base elle-même, par un déclencheur PostgreSQL
     (migration 0002_protection_registre) : même une requête SQL directe ne
     peut ni supprimer une opération ni changer son montant.
"""

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


class StatutSession(models.TextChoices):
    OUVERTE = "OUVERTE", "Ouverte"
    CLOTUREE = "CLOTUREE", "Clôturée"


class SessionCaisse(models.Model):
    """
    Période de travail d'un employé : de l'ouverture (il déclare le cash qu'il
    prend en charge) à la clôture (il compte le cash et relève les soldes).
    """

    point_de_vente = models.ForeignKey("referentiel.PointDeVente", on_delete=models.PROTECT, related_name="sessions")
    employe = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="sessions_caisse")
    caisse_ouverture = models.PositiveBigIntegerField("cash déclaré à l'ouverture (F CFA)")
    ouverte_le = models.DateTimeField("ouverte le", default=timezone.now)
    fermee_le = models.DateTimeField("fermée le", null=True, blank=True)
    statut = models.CharField(max_length=10, choices=StatutSession.choices, default=StatutSession.OUVERTE)

    class Meta:
        db_table = "sessions_caisse"
        verbose_name = "session de caisse"
        verbose_name_plural = "sessions de caisse"
        ordering = ["-ouverte_le"]
        constraints = [
            # Un employé ne peut avoir qu'UNE session ouverte à la fois.
            models.UniqueConstraint(
                fields=["employe"], condition=Q(statut="OUVERTE"), name="sessions_une_ouverte_par_employe"
            ),
            # Session clôturée <=> date de fermeture renseignée.
            models.CheckConstraint(
                name="sessions_fermeture_coherente",
                condition=(Q(statut="OUVERTE", fermee_le__isnull=True) | Q(statut="CLOTUREE", fermee_le__isnull=False)),
            ),
        ]
        indexes = [models.Index(fields=["point_de_vente", "ouverte_le"])]

    def __str__(self) -> str:
        return f"Session {self.pk} — {self.employe} — {self.ouverte_le:%d/%m/%Y %H:%M}"


class TypeOperation(models.TextChoices):
    DEPOT = "DEPOT", "Dépôt"
    RETRAIT = "RETRAIT", "Retrait"
    APPROVISIONNEMENT = "APPRO", "Approvisionnement du service"
    RAPATRIEMENT = "RAPATRIEMENT", "Rapatriement du service"
    PRET = "PRET", "Prêt à un client"
    REMBOURSEMENT = "REMBOURSEMENT", "Remboursement d'un client"


# Effet de chaque type d'opération, en signe (+1 / -1 / 0), sur :
#   (la caisse cash, le solde électronique du service)
# C'est la traduction directe des règles de calcul du cahier des charges :
#   Dépôt   : le client donne du cash   -> caisse +, service -
#   Retrait : le client reçoit du cash  -> caisse -, service +
#   Approvisionnement : la boutique paie le rechargement du service avec le cash
#                       de la caisse -> caisse -, service +  (choix validé par le client)
#   Rapatriement      : l'argent du service revient en cash -> caisse +, service -
#   Prêt : sort de la caisse (ce n'est pas une dépense) ; Remboursement : y rentre
# La commission, elle, s'ajoute toujours à la caisse et constitue le bénéfice.
EFFETS = {
    TypeOperation.DEPOT: (+1, -1),
    TypeOperation.RETRAIT: (-1, +1),
    TypeOperation.APPROVISIONNEMENT: (-1, +1),
    TypeOperation.RAPATRIEMENT: (+1, -1),
    TypeOperation.PRET: (-1, 0),
    TypeOperation.REMBOURSEMENT: (+1, 0),
}

TYPES_AVEC_SERVICE = [
    TypeOperation.DEPOT,
    TypeOperation.RETRAIT,
    TypeOperation.APPROVISIONNEMENT,
    TypeOperation.RAPATRIEMENT,
]
TYPES_AVEC_COMMISSION = [TypeOperation.DEPOT, TypeOperation.RETRAIT]
TYPES_AVEC_SESSION = [TypeOperation.DEPOT, TypeOperation.RETRAIT, TypeOperation.PRET, TypeOperation.REMBOURSEMENT]


class StatutOperation(models.TextChoices):
    VALIDEE = "VALIDEE", "Validée"
    ANNULEE = "ANNULEE", "Annulée"


# Seuls ces champs peuvent changer après l'enregistrement (lors d'une annulation).
CHAMPS_ANNULATION = {"statut", "annulee_par", "annulee_le", "motif_annulation"}


class Operation(models.Model):
    # Clé d'idempotence : générée par le téléphone AVANT l'envoi. Si le réseau
    # coupe et que l'employé ré-appuie sur « Enregistrer », le serveur reçoit
    # deux fois la même clé et n'enregistre l'opération qu'une seule fois.
    cle_idempotence = models.UUIDField("clé d'idempotence", unique=True, default=uuid.uuid4, editable=False)

    point_de_vente = models.ForeignKey("referentiel.PointDeVente", on_delete=models.PROTECT, related_name="operations")
    session_caisse = models.ForeignKey(
        SessionCaisse, on_delete=models.PROTECT, null=True, blank=True, related_name="operations"
    )
    employe = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="operations",
        verbose_name="saisie par",
    )
    service = models.ForeignKey(
        "referentiel.Service", on_delete=models.PROTECT, null=True, blank=True, related_name="operations"
    )
    type = models.CharField(max_length=15, choices=TypeOperation.choices)
    montant = models.PositiveBigIntegerField("montant (F CFA)")
    commission = models.PositiveBigIntegerField("commission (F CFA)", default=0)
    reference = models.CharField(
        "référence de la transaction",
        max_length=60,
        blank=True,
        help_text="Numéro de transaction affiché par le terminal ou l'application de l'opérateur.",
    )
    # Collecte minimale de données personnelles : uniquement le numéro, facultatif.
    telephone_client = models.CharField("téléphone du client", max_length=20, blank=True)
    date_operation = models.DateTimeField("date de l'opération", default=timezone.now)

    statut = models.CharField(max_length=10, choices=StatutOperation.choices, default=StatutOperation.VALIDEE)
    annulee_par = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    annulee_le = models.DateTimeField("annulée le", null=True, blank=True)
    motif_annulation = models.TextField("motif d'annulation", blank=True)

    cree_le = models.DateTimeField("enregistrée le", auto_now_add=True)

    class Meta:
        db_table = "operations"
        ordering = ["-date_operation", "-id"]
        constraints = [
            models.CheckConstraint(name="operations_montant_positif", condition=Q(montant__gt=0)),
            # Service obligatoire pour dépôt/retrait/appro/rapatriement, interdit pour prêt/remboursement.
            models.CheckConstraint(
                name="operations_service_selon_type",
                condition=(
                    Q(type__in=TYPES_AVEC_SERVICE, service__isnull=False)
                    | (~Q(type__in=TYPES_AVEC_SERVICE) & Q(service__isnull=True))
                ),
            ),
            # Commission uniquement sur dépôt et retrait.
            models.CheckConstraint(
                name="operations_commission_selon_type",
                condition=Q(type__in=TYPES_AVEC_COMMISSION) | Q(commission=0),
            ),
            # Les opérations faites au guichet sont rattachées à une session de caisse.
            models.CheckConstraint(
                name="operations_session_selon_type",
                condition=~Q(type__in=TYPES_AVEC_SESSION) | Q(session_caisse__isnull=False),
            ),
            # Une annulation a toujours un auteur, une date et un motif.
            models.CheckConstraint(
                name="operations_annulation_complete",
                condition=(
                    Q(statut="VALIDEE", annulee_par__isnull=True, annulee_le__isnull=True, motif_annulation="")
                    | (
                        Q(statut="ANNULEE", annulee_par__isnull=False, annulee_le__isnull=False)
                        & ~Q(motif_annulation="")
                    )
                ),
            ),
        ]
        indexes = [
            # Index choisis d'après les filtres du suivi admin et des bilans.
            models.Index(fields=["point_de_vente", "date_operation"], name="op_pdv_date_idx"),
            models.Index(fields=["employe", "date_operation"], name="op_employe_date_idx"),
            models.Index(fields=["service", "date_operation"], name="op_service_date_idx"),
            models.Index(fields=["statut", "date_operation"], name="op_statut_date_idx"),
            models.Index(fields=["reference"], name="op_reference_idx"),
        ]

    # ---- Protection du registre (niveau Python) ---------------------------------
    def save(self, *args, **kwargs):
        if self.pk is not None:
            ancien = type(self).objects.get(pk=self.pk)
            modifies = {
                f.attname for f in self._meta.concrete_fields if getattr(ancien, f.attname) != getattr(self, f.attname)
            }
            if ancien.statut == StatutOperation.ANNULEE and modifies:
                raise ValidationError("Cette opération est déjà annulée : elle ne peut plus changer.")
            if modifies - {"annulee_par_id", "annulee_le", "motif_annulation", "statut"}:
                raise ValidationError("Une opération enregistrée ne se modifie pas : annulez-la puis ressaisissez-la.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Une opération ne se supprime jamais : utilisez l'annulation motivée.")

    # ---- Effets sur la caisse et le service ------------------------------------
    @property
    def effet_caisse(self) -> int:
        """Variation de la caisse cash (commission comprise). 0 si annulée."""
        if self.statut == StatutOperation.ANNULEE:
            return 0
        signe, _ = EFFETS[self.type]
        return signe * self.montant + self.commission

    @property
    def effet_service(self) -> int:
        """Variation du solde électronique du service. 0 si annulée."""
        if self.statut == StatutOperation.ANNULEE:
            return 0
        _, signe = EFFETS[self.type]
        return signe * self.montant

    def __str__(self) -> str:
        cible = f" {self.service}" if self.service_id else ""
        return f"#{self.pk} {self.get_type_display()}{cible} {self.montant} F"
