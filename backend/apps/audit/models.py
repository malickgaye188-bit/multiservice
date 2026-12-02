"""
Journal d'audit : qui a fait quoi, quand, avec l'ancienne et la nouvelle valeur.

Le journal est NON MODIFIABLE : le code ne fait que des ajouts, et un
déclencheur PostgreSQL (migration 0002_journal_non_modifiable) refuse toute
modification ou suppression, même faite directement en SQL.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class JournalAudit(models.Model):
    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        help_text="Vide pour une action automatique (tâche planifiée).",
    )
    action = models.CharField(max_length=40, help_text="Ex. CREATION, ANNULATION, CLOTURE, CONNEXION…")
    objet_type = models.CharField("type d'objet", max_length=60, help_text="Ex. operation, service, users")
    objet_id = models.CharField("identifiant de l'objet", max_length=40, blank=True)
    ancienne_valeur = models.JSONField("ancienne valeur", null=True, blank=True)
    nouvelle_valeur = models.JSONField("nouvelle valeur", null=True, blank=True)
    adresse_ip = models.GenericIPAddressField("adresse IP", null=True, blank=True)
    cree_le = models.DateTimeField("date", auto_now_add=True)

    class Meta:
        db_table = "journal_audit"
        verbose_name = "entrée du journal d'audit"
        verbose_name_plural = "journal d'audit"
        ordering = ["-cree_le", "-id"]
        indexes = [
            models.Index(fields=["objet_type", "objet_id"]),
            models.Index(fields=["utilisateur", "cree_le"]),
            models.Index(fields=["cree_le"]),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("Le journal d'audit ne se modifie pas.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Le journal d'audit ne se supprime pas.")

    def __str__(self) -> str:
        return f"{self.cree_le:%d/%m/%Y %H:%M} {self.utilisateur} {self.action} {self.objet_type}#{self.objet_id}"
