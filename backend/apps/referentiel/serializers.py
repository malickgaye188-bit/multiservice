from rest_framework import serializers

from .models import BaremeCommission, PointDeVente, Service, SoldeDepart


class BaremeSerializer(serializers.ModelSerializer):
    class Meta:
        model = BaremeCommission
        fields = [
            "id",
            "service",
            "type_operation",
            "montant_min",
            "montant_max",
            "commission_fixe",
            "taux_pour_10000",
            "actif",
        ]

    def validate(self, donnees):
        mini = donnees.get("montant_min", getattr(self.instance, "montant_min", 0))
        maxi = donnees.get("montant_max", getattr(self.instance, "montant_max", None))
        if maxi is not None and maxi < mini:
            raise serializers.ValidationError({"montant_max": "Le maximum doit être supérieur ou égal au minimum."})
        return donnees


class ServiceSerializer(serializers.ModelSerializer):
    baremes = BaremeSerializer(many=True, read_only=True)

    class Meta:
        model = Service
        fields = [
            "id",
            "nom",
            "code",
            "couleur",
            "actif",
            "ordre",
            "seuil_alerte_solde",
            "seuil_confirmation",
            "baremes",
        ]

    def validate_nom(self, valeur):
        return valeur.strip()


class SoldeDepartSerializer(serializers.ModelSerializer):
    service_nom = serializers.CharField(source="service.nom", read_only=True, default="Caisse (cash)")
    point_de_vente = serializers.PrimaryKeyRelatedField(queryset=PointDeVente.objects.all())

    class Meta:
        model = SoldeDepart
        fields = ["id", "point_de_vente", "service", "service_nom", "montant", "date_effet", "cree_le"]
        read_only_fields = ["cree_le"]
        validators = []  # l'unicité est vérifiée ci-dessous avec un message en français

    def validate(self, donnees):
        cle = {k: donnees.get(k, getattr(self.instance, k, None)) for k in ("point_de_vente", "service", "date_effet")}
        doublon = SoldeDepart.objects.filter(**cle).exclude(pk=getattr(self.instance, "pk", None))
        if doublon.exists():
            raise serializers.ValidationError("Un solde de départ existe déjà pour cette date : modifiez-le.")
        return donnees
