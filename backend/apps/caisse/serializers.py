"""Validation des saisies de caisse et mise en forme des opérations."""

from rest_framework import serializers

from apps.comptes.serializers import normaliser_telephone
from apps.referentiel.models import PointDeVente, Service

from .models import Operation, SessionCaisse, TypeOperation

# Plafond technique contre les fautes de frappe (un zéro de trop) : 100 millions F CFA.
MONTANT_MAX = 100_000_000


class OuvertureSessionSerializer(serializers.Serializer):
    caisse_ouverture = serializers.IntegerField(min_value=0, max_value=MONTANT_MAX)
    point_de_vente = serializers.PrimaryKeyRelatedField(
        queryset=PointDeVente.objects.filter(actif=True), required=False, allow_null=True
    )


class SaisieOperationSerializer(serializers.Serializer):
    """
    Ce que le téléphone envoie. Les montants sont des ENTIERS : « 12.5 » ou
    « -100 » sont refusés ici, avant même d'atteindre la base.
    """

    cle_idempotence = serializers.UUIDField()
    type = serializers.ChoiceField(
        choices=[
            TypeOperation.DEPOT,
            TypeOperation.RETRAIT,
            TypeOperation.APPROVISIONNEMENT,
            TypeOperation.RAPATRIEMENT,
        ]
    )
    service = serializers.PrimaryKeyRelatedField(queryset=Service.objects.all())
    montant = serializers.IntegerField(
        min_value=1, max_value=MONTANT_MAX, error_messages={"min_value": "Le montant doit être supérieur à 0."}
    )
    commission = serializers.IntegerField(min_value=0, max_value=MONTANT_MAX, default=0)
    reference = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
    telephone_client = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    point_de_vente = serializers.PrimaryKeyRelatedField(
        queryset=PointDeVente.objects.filter(actif=True), required=False, allow_null=True
    )
    confirme = serializers.BooleanField(default=False)

    def validate_reference(self, valeur):
        return valeur.strip()

    def validate_telephone_client(self, valeur):
        return normaliser_telephone(valeur)

    def validate(self, donnees):
        if donnees["commission"] > donnees["montant"]:
            raise serializers.ValidationError({"commission": "La commission ne peut pas dépasser le montant."})
        return donnees


class SoldeConstateSerializer(serializers.Serializer):
    service = serializers.PrimaryKeyRelatedField(queryset=Service.objects.filter(actif=True))
    montant = serializers.IntegerField(min_value=0, max_value=MONTANT_MAX)


class ClotureCaisseSerializer(serializers.Serializer):
    """Ce que l'employé a constaté en fin de journée."""

    cash_compte = serializers.IntegerField(min_value=0, max_value=MONTANT_MAX)
    soldes = SoldeConstateSerializer(many=True, required=False, default=list)
    commentaire = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class AnnulationSerializer(serializers.Serializer):
    motif = serializers.CharField(min_length=5, max_length=500)


class OperationSerializer(serializers.ModelSerializer):
    type_libelle = serializers.CharField(source="get_type_display", read_only=True)
    statut_libelle = serializers.CharField(source="get_statut_display", read_only=True)
    service_nom = serializers.CharField(source="service.nom", read_only=True, default=None)
    service_couleur = serializers.CharField(source="service.couleur", read_only=True, default=None)
    employe_nom = serializers.CharField(source="employe.get_full_name", read_only=True)
    annulee_par_nom = serializers.CharField(source="annulee_par.get_full_name", read_only=True, default=None)
    point_de_vente_nom = serializers.CharField(source="point_de_vente.nom", read_only=True)
    effet_caisse = serializers.IntegerField(read_only=True)
    effet_service = serializers.IntegerField(read_only=True)

    class Meta:
        model = Operation
        fields = [
            "id",
            "cle_idempotence",
            "date_operation",
            "type",
            "type_libelle",
            "service",
            "service_nom",
            "service_couleur",
            "montant",
            "commission",
            "reference",
            "telephone_client",
            "employe",
            "employe_nom",
            "point_de_vente",
            "point_de_vente_nom",
            "session_caisse",
            "statut",
            "statut_libelle",
            "annulee_par_nom",
            "annulee_le",
            "motif_annulation",
            "effet_caisse",
            "effet_service",
            "cree_le",
        ]
        read_only_fields = fields


class SessionSerializer(serializers.ModelSerializer):
    point_de_vente_nom = serializers.CharField(source="point_de_vente.nom", read_only=True)

    class Meta:
        model = SessionCaisse
        fields = ["id", "point_de_vente", "point_de_vente_nom", "caisse_ouverture", "ouverte_le", "fermee_le", "statut"]
        read_only_fields = fields
