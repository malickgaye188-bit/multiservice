"""
Secours : python manage.py reinitialiser_2fa <identifiant>

Si l'unique administrateur perd son téléphone, personne ne peut réinitialiser
sa double authentification depuis le site. Cette commande, lancée sur le
serveur (accès réservé), le permet. L'action est tracée dans le journal.
"""

from django.core.management.base import BaseCommand, CommandError

from apps.audit.services import journaliser
from apps.comptes.models import Utilisateur


class Command(BaseCommand):
    help = "Réinitialise la double authentification d'un utilisateur."

    def add_arguments(self, parser):
        parser.add_argument("identifiant")

    def handle(self, *args, identifiant, **options):
        try:
            u = Utilisateur.objects.get(username=identifiant)
        except Utilisateur.DoesNotExist as e:
            raise CommandError(f"Utilisateur « {identifiant} » introuvable.") from e
        u.totp_secret, u.totp_active, u.totp_dernier_pas = "", False, None
        u.save(update_fields=["totp_secret", "totp_active", "totp_dernier_pas"])
        journaliser(None, "REINITIALISATION_2FA", "users", u.pk, nouvelle={"par": "commande serveur"})
        self.stdout.write(self.style.SUCCESS(f"2FA réinitialisée pour {identifiant} : il scannera un nouveau QR code."))
