from django.contrib import admin

from .models import Alerte, Cloture, Controle


@admin.register(Controle)
class ControleAdmin(admin.ModelAdmin):
    list_display = ("session_caisse", "service", "montant_reel", "saisi_par", "saisi_le")


@admin.register(Cloture)
class ClotureAdmin(admin.ModelAdmin):
    list_display = ("point_de_vente", "type", "date_debut", "date_fin", "statut", "cloturee_par")
    list_filter = ("type", "statut")


@admin.register(Alerte)
class AlerteAdmin(admin.ModelAdmin):
    list_display = ("cree_le", "point_de_vente", "type", "niveau", "message", "traitee")
    list_filter = ("type", "niveau", "traitee")
