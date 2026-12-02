"""
Le registre est en LECTURE SEULE dans l'admin Django : les opérations se
saisissent et s'annulent uniquement par l'application (avec contrôles et audit).
"""

from django.contrib import admin

from .models import Operation, SessionCaisse


class LectureSeuleAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Operation)
class OperationAdmin(LectureSeuleAdmin):
    list_display = (
        "id",
        "date_operation",
        "point_de_vente",
        "employe",
        "service",
        "type",
        "montant",
        "commission",
        "statut",
    )
    list_filter = ("statut", "type", "service", "point_de_vente", "employe")
    search_fields = ("reference", "telephone_client")
    date_hierarchy = "date_operation"


@admin.register(SessionCaisse)
class SessionCaisseAdmin(LectureSeuleAdmin):
    list_display = ("id", "employe", "point_de_vente", "caisse_ouverture", "ouverte_le", "fermee_le", "statut")
    list_filter = ("statut", "point_de_vente", "employe")
