import logging
import os
from django.contrib import admin
from django.db.models.signals import post_migrate
from .models import Kanji, Alternativa, QuizSession, Resposta

logger = logging.getLogger(__name__)

# ======================================================================
# 🔑 CRIAÇÃO AUTOMÁTICA DE USUÁRIO
# ======================================================================
def criar_admin_automatico(sender, **kwargs):
    """Cria o superusuário só se as credenciais estiverem configuradas via env var."""
    username = os.environ.get("ADMIN_USERNAME")
    email = os.environ.get("ADMIN_EMAIL")
    password = os.environ.get("ADMIN_PASSWORD")

    if not (username and email and password):
        logger.info("ADMIN_USERNAME/EMAIL/PASSWORD não configurados — pulando criação automática de admin.")
        return

    try:
        from django.contrib.auth.models import User
        if not User.objects.filter(username=username).exists():
            User.objects.create_superuser(username, email, password)
            logger.info("Superusuário '%s' criado automaticamente.", username)
    except Exception:
        logger.exception("Falha ao criar superusuário automático.")


post_migrate.connect(criar_admin_automatico)

# ======================================================================
# 📋 PAINEL ADMINISTRATIVO E FORMULÁRIOS
# ======================================================================
@admin.register(Kanji)
class KanjiAdmin(admin.ModelAdmin):
    list_display = ("kanji", "leitura", "significado", "nivel")
    search_fields = ("kanji", "leitura", "significado", "nivel")
    list_filter = ("nivel",)

admin.site.register(Alternativa)
admin.site.register(QuizSession)
admin.site.register(Resposta)