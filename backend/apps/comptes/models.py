"""
Comptes utilisateurs et rôles.

On étend l'utilisateur standard de Django (mot de passe haché, dernière
connexion, activation…) en lui ajoutant :
  - un rôle (administrateur, gérant de point de vente, employé) ;
  - le point de vente auquel il est rattaché.

Le rôle est un simple champ plutôt qu'un système de groupes : il n'y a que
trois profils, et un champ est plus facile à lire, tester et expliquer.
"""

from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.db.models import Q


class Role(models.TextChoices):
    ADMIN = "ADMIN", "Administrateur"
    GERANT = "GERANT", "Gérant de point de vente"
    EMPLOYE = "EMPLOYE", "Employé (caissier)"


class GestionnaireUtilisateurs(UserManager):
    """`manage.py createsuperuser` crée automatiquement un ADMINISTRATEUR."""

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", Role.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class Utilisateur(AbstractUser):
    role = models.CharField("rôle", max_length=10, choices=Role.choices, default=Role.EMPLOYE)
    telephone = models.CharField(
        "téléphone",
        max_length=20,
        blank=True,
        help_text="Format international, ex. +221 77 123 45 67",
    )
    point_de_vente = models.ForeignKey(
        "referentiel.PointDeVente",
        on_delete=models.PROTECT,  # on ne supprime pas un point de vente qui a du personnel
        null=True,
        blank=True,
        related_name="personnel",
        verbose_name="point de vente",
    )

    # --- Double authentification (TOTP, codes à 6 chiffres type Google Authenticator) ---
    # Secret partagé avec l'application d'authentification du téléphone. Il n'est
    # jamais renvoyé par l'API une fois la double authentification activée.
    totp_secret = models.CharField("secret 2FA", max_length=64, blank=True)
    totp_active = models.BooleanField("double authentification activée", default=False)
    # Dernier « pas de 30 s » utilisé : empêche de rejouer deux fois le même code.
    totp_dernier_pas = models.BigIntegerField(null=True, blank=True)

    objects = GestionnaireUtilisateurs()

    class Meta:
        db_table = "users"
        verbose_name = "utilisateur"
        constraints = [
            # Un employé ou un gérant travaille obligatoirement dans un point de vente.
            # L'administrateur (propriétaire) voit tous les points de vente.
            models.CheckConstraint(
                name="users_pdv_obligatoire_sauf_admin",
                condition=Q(role="ADMIN") | Q(point_de_vente__isnull=False),
            ),
        ]

    # Raccourcis lisibles dans le code et les permissions.
    @property
    def est_admin(self) -> bool:
        return self.role == Role.ADMIN

    @property
    def est_gerant(self) -> bool:
        return self.role == Role.GERANT

    @property
    def est_employe(self) -> bool:
        return self.role == Role.EMPLOYE

    def __str__(self) -> str:
        return self.get_full_name() or self.username


class TentativeConnexion(models.Model):
    """
    Chaque tentative de connexion (réussie ou non) est enregistrée.
    Sert à bloquer temporairement un identifiant après trop d'échecs
    (protection contre la devinette de mots de passe) et à l'audit.
    """

    identifiant = models.CharField(max_length=150)
    adresse_ip = models.GenericIPAddressField("adresse IP", null=True, blank=True)
    reussie = models.BooleanField(default=False)
    cree_le = models.DateTimeField("date", auto_now_add=True)

    class Meta:
        db_table = "tentatives_connexion"
        verbose_name = "tentative de connexion"
        verbose_name_plural = "tentatives de connexion"
        indexes = [models.Index(fields=["identifiant", "cree_le"])]

    def __str__(self) -> str:
        return f"{self.identifiant} {'OK' if self.reussie else 'échec'} {self.cree_le:%d/%m/%Y %H:%M}"
