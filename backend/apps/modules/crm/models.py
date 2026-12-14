"""Gestão de clientes no ERP (RF064). Fica em TENANT_APPS.

Os clientes em si são os `users.User` da loja; aqui ficam só as configurações da página.
"""

from django.db import models
from django.utils.translation import gettext_lazy as _


class ConfiguracaoClientes(models.Model):
    """Regra de "cliente recorrente" (RF064.3.1), configurável por loja. Registro único."""

    pedidos_minimos = models.PositiveSmallIntegerField(_("Pedidos para ser recorrente"), default=3)
    dias = models.PositiveSmallIntegerField(_("Nos últimos (dias)"), default=90)

    class Meta:
        verbose_name = _("Configuração de clientes")
        verbose_name_plural = _("Configuração de clientes")

    @classmethod
    def atual(cls):
        return cls.objects.first() or cls.objects.create()
