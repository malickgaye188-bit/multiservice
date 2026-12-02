"""Interface d'administration Django (outil de secours pour l'administrateur)."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Utilisateur


@admin.register(Utilisateur)
class UtilisateurAdmin(UserAdmin):
    list_display = ("username", "first_name", "last_name", "role", "point_de_vente", "is_active")
    list_filter = ("role", "point_de_vente", "is_active")
    fieldsets = UserAdmin.fieldsets + (("Rôle et point de vente", {"fields": ("role", "telephone", "point_de_vente")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Rôle et point de vente", {"fields": ("role", "point_de_vente")}),)
