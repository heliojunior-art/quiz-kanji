from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from app.models import QuizSession


class Command(BaseCommand):
    help = "Remove sessões de quiz nunca finalizadas e mais antigas que 24h"

    def handle(self, *args, **options):
        limite = timezone.now() - timedelta(hours=24)
        antigas = QuizSession.objects.filter(finalizado_em__isnull=True, criado_em__lt=limite)
        total = antigas.count()
        antigas.delete()
        self.stdout.write(self.style.SUCCESS(f"{total} sessões abandonadas removidas."))