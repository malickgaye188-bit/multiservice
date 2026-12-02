from django.contrib import admin

from .models import BaremeCommission, ConnexionService, PointDeVente, Service, SoldeDepart


@admin.register(PointDeVente)
class PointDeVenteAdmin(admin.ModelAdmin):
    list_display = ("nom", "adresse", "telephone", "actif")


class BaremeInline(admin.TabularInline):
    model = BaremeCommission
    extra = 0


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ("nom", "code", "couleur", "actif", "ordre", "seuil_alerte_solde", "seuil_confirmation")
    list_editable = ("actif", "ordre")
    inlines = [BaremeInline]


@admin.register(SoldeDepart)
class SoldeDepartAdmin(admin.ModelAdmin):
    list_display = ("point_de_vente", "service", "montant", "date_effet", "cree_par")
    list_filter = ("point_de_vente", "service")


@admin.register(ConnexionService)
class ConnexionServiceAdmin(admin.ModelAdmin):
    list_display = ("service", "point_de_vente", "mode", "actif", "dernier_import_le")
