"""
Fonction unique pour écrire dans le journal d'audit.

Toutes les actions sensibles (connexion, création d'un compte, annulation
d'une opération, clôture…) passent par `journaliser`, ce qui garantit un
format homogène : qui, quoi, sur quel objet, ancienne et nouvelle valeur.
"""

from django.conf import settings

from .models import JournalAudit


def adresse_ip(request) -> str | None:
    """
    Adresse IP du client. Derrière l'hébergeur (Render), la vraie adresse est
    dans l'en-tête X-Forwarded-For, ajouté par le proxy de Render.
    """
    if request is None:
        return None
    if getattr(settings, "DERRIERE_PROXY", False):
        transmis = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if transmis:
            return transmis.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def journaliser(request, action, objet_type, objet_id="", ancienne=None, nouvelle=None, utilisateur=None):
    """Ajoute une ligne au journal d'audit (jamais modifiable ensuite)."""
    if utilisateur is None and request is not None and request.user.is_authenticated:
        utilisateur = request.user
    return JournalAudit.objects.create(
        utilisateur=utilisateur,
        action=action,
        objet_type=objet_type,
        objet_id=str(objet_id),
        ancienne_valeur=ancienne,
        nouvelle_valeur=nouvelle,
        adresse_ip=adresse_ip(request),
    )
