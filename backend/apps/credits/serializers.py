from rest_framework import serializers

from apps.caisse.serializers import MONTANT_MAX
from apps.comptes.serializers import normaliser_telephone
from apps.referentiel.models import PointDeVente

from . import calculs
from .models import Client


class ClientSerializer(serializers.ModelSerializer):
    reste_du = serializers.SerializerMethodField()
    point_de_vente = serializers.PrimaryKeyRelatedField(
        queryset=PointDeVente.objects.filter(actif=True), required=False
    )

    class Meta:
        model = Client
        fields = ["id", "nom", "telephone", "note", "point_de_vente", "reste_du", "cree_le"]
        read_only_fields = ["cree_le"]
        validators = []  # unicité du téléphone vérifiée ci-dessous, avec un message en français

    def get_reste_du(self, client) -> int:
        if hasattr(client, "reste_du_calcule"):
            return client.reste_du_calcule
        return calculs.reste_du_client(client)

    def validate_nom(self, valeur):
        valeur = valeur.strip()
        if len(valeur) < 2:
            raise serializers.ValidationError("Nom trop court.")
        return valeur

    def validate_telephone(self, valeur):
        return normaliser_telephone(valeur)

    def validate(self, donnees):
        # Point de vente du client : celui fourni (admin), sinon celui de la fiche, sinon celui de l'employé.
        pdv = (
            donnees.get("point_de_vente")
            or getattr(self.instance, "point_de_vente", None)
            or self.context["request"].user.point_de_vente
        )
        tel = donnees.get("telephone", getattr(self.instance, "telephone", ""))
        if pdv and tel:
            doublon = Client.objects.filter(point_de_vente=pdv, telephone=tel).exclude(
                pk=getattr(self.instance, "pk", None)
            )
            if doublon.exists():
                raise serializers.ValidationError({"telephone": "Un client avec ce numéro existe déjà."})
        return donnees


class NouveauClientSerializer(serializers.Serializer):
    nom = serializers.CharField(min_length=2, max_length=120)
    telephone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")

    def validate_nom(self, valeur):
        return valeur.strip()

    def validate_telephone(self, valeur):
        return normaliser_telephone(valeur)


class OctroiPretSerializer(serializers.Serializer):
    cle_idempotence = serializers.UUIDField()
    client = serializers.PrimaryKeyRelatedField(queryset=Client.objects.all(), required=False, allow_null=True)
    nouveau_client = NouveauClientSerializer(required=False)
    montant = serializers.IntegerField(
        min_value=1, max_value=MONTANT_MAX, error_messages={"min_value": "Le montant doit être supérieur à 0."}
    )
    date_echeance = serializers.DateField(required=False, allow_null=True)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    confirme = serializers.BooleanField(default=False)

    def validate(self, donnees):
        if not donnees.get("client") and not donnees.get("nouveau_client"):
            raise serializers.ValidationError({"client": "Choisissez un client ou créez-en un."})
        return donnees


class RemboursementSaisieSerializer(serializers.Serializer):
    cle_idempotence = serializers.UUIDField()
    montant = serializers.IntegerField(
        min_value=1, max_value=MONTANT_MAX, error_messages={"min_value": "Le montant doit être supérieur à 0."}
    )


def remboursement_json(r) -> dict:
    op = r.operation
    return {
        "id": r.id,
        "operation": op.id,
        "montant": op.montant,
        "date": op.date_operation,
        "employe_nom": op.employe.get_full_name(),
        "statut": op.statut,
        "motif_annulation": op.motif_annulation,
    }


def pret_json(pret) -> dict:
    """Prêt annoté par calculs.prets_avec_soldes()."""
    op = pret.operation
    return {
        "id": pret.id,
        "operation": op.id,
        "client": pret.client_id,
        "client_nom": pret.client.nom,
        "client_telephone": pret.client.telephone,
        "montant": pret.montant_prete,
        "rembourse": pret.rembourse,
        "reste": pret.reste,
        "statut": calculs.statut_pret(pret),
        "date": op.date_operation,
        "date_echeance": pret.date_echeance,
        "note": pret.note,
        "employe_nom": op.employe.get_full_name(),
        "motif_annulation": op.motif_annulation,
        "remboursements": [
            remboursement_json(r) for r in sorted(pret.remboursements.all(), key=lambda r: r.operation.date_operation)
        ],
    }
