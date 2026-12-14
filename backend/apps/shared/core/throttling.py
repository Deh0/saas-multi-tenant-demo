"""Limite de requisições por IP em rotas sensíveis (login, cadastro, senha).

Diferente do throttle padrão do DRF, as taxas são lidas do settings a cada requisição
(LIMITES_DE_TAXA). Assim os testes conseguem mudá-las com override_settings.
"""

from django.conf import settings
from rest_framework.throttling import ScopedRateThrottle

from apps.shared.users.auditoria import ip_do_cliente


class LimiteDeTaxa(ScopedRateThrottle):
    def get_rate(self):
        return getattr(settings, "LIMITES_DE_TAXA", {}).get(self.scope)

    def get_ident(self, request):
        return ip_do_cliente(request) or super().get_ident(request)
