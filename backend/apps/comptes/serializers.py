"""
Sérialiseurs : traduisent les objets Python en JSON (et inversement) et
VALIDENT toutes les données reçues avant qu'elles touchent la base.
"""

import re

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.referentiel.models import PointDeVente

from .models import Role, Utilisateur

# +221 suivi de 9 chiffres (numéros sénégalais). Les espaces sont tolérés à la saisie.
TELEPHONE_SN = re.compile(r"^\+221\d{9}$")


def normaliser_telephone(valeur: str) -> str:
    """« 77 123 45 67 » ou « +221 77 123 45 67 » -> « +221771234567 ». Vide accepté."""
    brut = re.sub(r"[\s.-]", "", valeur or "")
    if not brut:
        return ""
    if not brut.startswith("+"):
        brut = brut[3:] if brut.startswith("221") and len(brut) == 12 else brut
        brut = "+221" + brut
    if not TELEPHONE_SN.match(brut):
        raise serializers.ValidationError("Numéro sénégalais attendu : +221 suivi de 9 chiffres.")
    return brut


class ConnexionSerializer(serializers.Serializer):
    identifiant = serializers.CharField(max_length=150, trim_whitespace=True)
    mot_de_passe = serializers.CharField(max_length=128, trim_whitespace=False)


class CodeSerializer(serializers.Serializer):
    code = serializers.RegexField(r"^\s*\d{3}\s?\d{3}\s*$", error_messages={"invalid": "Code à 6 chiffres attendu."})


class ChangementMotDePasseSerializer(serializers.Serializer):
    ancien = serializers.CharField(trim_whitespace=False)
    nouveau = serializers.CharField(trim_whitespace=False)

    def validate_nouveau(self, valeur):
        validate_password(valeur, self.context["request"].user)
        return valeur


class UtilisateurSerializer(serializers.ModelSerializer):
    """Lecture et gestion des comptes par l'administrateur."""

    point_de_vente_nom = serializers.CharField(source="point_de_vente.nom", read_only=True, default=None)
    role_libelle = serializers.CharField(source="get_role_display", read_only=True)
    mot_de_passe = serializers.CharField(write_only=True, required=False, trim_whitespace=False)
    point_de_vente = serializers.PrimaryKeyRelatedField(
        queryset=PointDeVente.objects.filter(actif=True), allow_null=True, required=False
    )

    class Meta:
        model = Utilisateur
        fields = [
            "id",
            "username",
            "first_name",
            "last_name",
            "role",
            "role_libelle",
            "telephone",
            "point_de_vente",
            "point_de_vente_nom",
            "is_active",
            "totp_active",
            "last_login",
            "date_joined",
            "mot_de_passe",
        ]
        read_only_fields = ["totp_active", "last_login", "date_joined"]
        extra_kwargs = {"first_name": {"required": True}, "last_name": {"required": True}}

    def validate_telephone(self, valeur):
        return normaliser_telephone(valeur)

    def validate(self, donnees):
        instance = self.instance
        role = donnees.get("role", getattr(instance, "role", Role.EMPLOYE))
        pdv = donnees.get("point_de_vente", getattr(instance, "point_de_vente", None))
        if role != Role.ADMIN and pdv is None:
            raise serializers.ValidationError(
                {"point_de_vente": "Un employé ou un gérant doit avoir un point de vente."}
            )

        if instance is None and not donnees.get("mot_de_passe"):
            raise serializers.ValidationError({"mot_de_passe": "Mot de passe initial obligatoire."})
        if donnees.get("mot_de_passe"):
            utilisateur_test = Utilisateur(username=donnees.get("username", getattr(instance, "username", "")))
            try:
                validate_password(donnees["mot_de_passe"], utilisateur_test)
            except Exception as erreur:  # noqa: BLE001 - on renvoie les messages de Django
                raise serializers.ValidationError({"mot_de_passe": list(erreur.messages)}) from erreur

        # Garde-fou : l'administrateur ne peut pas se bloquer lui-même.
        demandeur = self.context["request"].user
        if instance is not None and instance.pk == demandeur.pk:
            if donnees.get("is_active") is False:
                raise serializers.ValidationError({"is_active": "Vous ne pouvez pas désactiver votre propre compte."})
            if role != Role.ADMIN:
                raise serializers.ValidationError(
                    {"role": "Vous ne pouvez pas retirer votre propre rôle d'administrateur."}
                )
        return donnees

    def create(self, donnees):
        mot_de_passe = donnees.pop("mot_de_passe")
        utilisateur = Utilisateur(**donnees)
        utilisateur.set_password(mot_de_passe)  # haché, jamais stocké en clair
        utilisateur.save()
        return utilisateur

    def update(self, instance, donnees):
        mot_de_passe = donnees.pop("mot_de_passe", None)
        for champ, valeur in donnees.items():
            setattr(instance, champ, valeur)
        if mot_de_passe:
            instance.set_password(mot_de_passe)
        instance.save()
        return instance


def profil(utilisateur: Utilisateur) -> dict:
    """Ce que le front reçoit sur l'utilisateur connecté (aucun secret)."""
    return {
        "id": utilisateur.id,
        "identifiant": utilisateur.username,
        "prenom": utilisateur.first_name,
        "nom": utilisateur.last_name,
        "role": utilisateur.role,
        "role_libelle": utilisateur.get_role_display(),
        "point_de_vente": utilisateur.point_de_vente_id,
        "point_de_vente_nom": utilisateur.point_de_vente.nom if utilisateur.point_de_vente_id else None,
        "totp_active": utilisateur.totp_active,
    }


def instantane(utilisateur: Utilisateur) -> dict:
    """Valeurs d'un compte enregistrées dans le journal d'audit (sans mot de passe ni secret)."""
    return {
        "username": utilisateur.username,
        "nom_complet": utilisateur.get_full_name(),
        "role": utilisateur.role,
        "telephone": utilisateur.telephone,
        "point_de_vente": utilisateur.point_de_vente_id,
        "is_active": utilisateur.is_active,
    }
