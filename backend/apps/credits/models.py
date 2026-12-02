"""
Crédits : clients, prêts et remboursements.

Le mouvement de cash d'un prêt ou d'un remboursement est enregistré dans le
registre des opérations (types PRET et REMBOURSEMENT) : la caisse reste ainsi
calculée à partir d'une seule source. Les tables `prets` et `remboursements`
ajoutent le contexte (quel client, quelle échéance, quel prêt est remboursé).

Reste dû par un client = montant prêté − remboursements reçus (opérations
non annulées uniquement). Il est toujours calculé, jamais stocké.
"""

from django.db import models
from django.db.models import Q


class Client(models.Model):
    """Client à qui on prête. Données réduites au strict nécessaire."""

    point_de_vente = models.ForeignKey("referentiel.PointDeVente", on_delete=models.PROTECT, related_name="clients")
    nom = models.CharField(max_length=120)
    telephone = models.CharField("téléphone", max_length=20, blank=True)
    note = models.CharField(max_length=255, blank=True)
    cree_le = models.DateTimeField("créé le", auto_now_add=True)

    class Meta:
        db_table = "clients"
        ordering = ["nom"]
        constraints = [
            # Un même numéro ne correspond qu'à un client dans un point de vente.
            models.UniqueConstraint(
                fields=["point_de_vente", "telephone"], condition=~Q(telephone=""), name="clients_tel_unique_par_pdv"
            ),
        ]
        indexes = [models.Index(fields=["point_de_vente", "nom"])]

    def __str__(self) -> str:
        return self.nom


class Pret(models.Model):
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="prets")
    # L'opération de type PRET qui fait sortir le cash ; le montant est lu sur elle.
    operation = models.OneToOneField(
        "caisse.Operation",
        on_delete=models.PROTECT,
        related_name="pret",
        limit_choices_to={"type": "PRET"},
    )
    date_echeance = models.DateField("date d'échéance", null=True, blank=True)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "prets"
        verbose_name = "prêt"
        indexes = [models.Index(fields=["client", "date_echeance"])]

    @property
    def montant(self) -> int:
        return self.operation.montant

    def __str__(self) -> str:
        return f"Prêt #{self.pk} à {self.client}"


class Remboursement(models.Model):
    pret = models.ForeignKey(Pret, on_delete=models.PROTECT, related_name="remboursements")
    # L'opération de type REMBOURSEMENT qui fait rentrer le cash.
    operation = models.OneToOneField(
        "caisse.Operation",
        on_delete=models.PROTECT,
        related_name="remboursement",
        limit_choices_to={"type": "REMBOURSEMENT"},
    )

    class Meta:
        db_table = "remboursements"

    def __str__(self) -> str:
        return f"Remboursement #{self.pk} du prêt #{self.pret_id}"
