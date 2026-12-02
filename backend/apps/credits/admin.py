from django.contrib import admin

from .models import Client, Pret, Remboursement


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("nom", "telephone", "point_de_vente")
    search_fields = ("nom", "telephone")


@admin.register(Pret)
class PretAdmin(admin.ModelAdmin):
    list_display = ("id", "client", "operation", "date_echeance")
    readonly_fields = ("operation",)


@admin.register(Remboursement)
class RemboursementAdmin(admin.ModelAdmin):
    list_display = ("id", "pret", "operation")
    readonly_fields = ("pret", "operation")
