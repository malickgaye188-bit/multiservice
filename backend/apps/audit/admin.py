from django.contrib import admin

from .models import JournalAudit


@admin.register(JournalAudit)
class JournalAuditAdmin(admin.ModelAdmin):
    """Consultation uniquement : le journal ne se modifie ni ne se supprime."""

    list_display = ("cree_le", "utilisateur", "action", "objet_type", "objet_id", "adresse_ip")
    list_filter = ("action", "objet_type")
    search_fields = ("objet_id",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
