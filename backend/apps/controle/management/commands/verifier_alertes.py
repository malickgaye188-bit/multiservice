"""Vérifications périodiques (à planifier chaque matin en production, ex. Render Cron Job)."""

from django.core.management.base import BaseCommand

from apps.controle.alertes import verifier_prets_en_retard


class Command(BaseCommand):
    help = "Crée les alertes « prêt en retard » manquantes."

    def handle(self, *args, **options):
        n = verifier_prets_en_retard()
        self.stdout.write(self.style.SUCCESS(f"{n} nouvelle(s) alerte(s) de prêt en retard."))
