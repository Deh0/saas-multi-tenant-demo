from django.apps import AppConfig


class CampaignsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.modules.campaigns"
    label = "campaigns"
    verbose_name = "Campanhas"

    def ready(self):
        from . import signals  # noqa: F401 - limpa o cache de campanhas ao salvar
