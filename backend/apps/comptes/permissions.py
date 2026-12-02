"""
Droits d'accès, vérifiés CÔTÉ SERVEUR sur chaque requête de l'API.

Masquer un bouton dans React ne suffit pas : quelqu'un peut appeler l'API
directement. Chaque vue déclare donc la permission exigée, et Django REST
Framework répond « 403 Interdit » si le rôle ne convient pas.
"""

from rest_framework.permissions import BasePermission


class EstConnecte(BasePermission):
    message = "Vous devez être connecté."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_active)


class EstAdmin(EstConnecte):
    message = "Accès réservé à l'administrateur."

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.est_admin


class EstAdminOuGerant(EstConnecte):
    message = "Accès réservé à l'administrateur ou au gérant."

    def has_permission(self, request, view):
        return super().has_permission(request, view) and (request.user.est_admin or request.user.est_gerant)


def filtrer_par_point_de_vente(queryset, utilisateur, champ="point_de_vente"):
    """
    Restreint une liste aux données que l'utilisateur a le droit de voir :
      - administrateur : tout ;
      - gérant / employé : son point de vente uniquement.
    (Les vues employé filtrent en plus sur l'employé lui-même.)
    """
    if utilisateur.est_admin:
        return queryset
    return queryset.filter(**{champ: utilisateur.point_de_vente_id})
