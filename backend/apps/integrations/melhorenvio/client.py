"""Cliente da API do Melhor Envio (cotação de frete e etiquetas).

Por que Melhor Envio? Ele reúne várias transportadoras (Correios, Jadlog, Loggi, J&T,
Azul Cargo...) em UMA API, com preços negociados, sem contrato próprio com cada uma.
Tem ambiente de testes (sandbox) gratuito.

Fluxo de etiqueta: inserir no carrinho do Melhor Envio -> comprar (checkout, debita o
saldo da conta da loja) -> gerar -> imprimir (URL do PDF).

Autenticação: token da conta da loja (gerado no painel do Melhor Envio, em
Integrações > Permissões de acesso). A API exige um User-Agent com nome e e-mail de contato.

Documentação: https://docs.melhorenvio.com.br/
"""

from django.conf import settings

from apps.integrations.http import requisitar

URL_PRODUCAO = "https://melhorenvio.com.br"
URL_SANDBOX = "https://sandbox.melhorenvio.com.br"


class MelhorEnvioClient:
    def __init__(self, token, sandbox=True, contato="contato@exemplo.com"):
        # MELHORENVIO_API_URL permite apontar para um servidor falso em testes locais
        self.base_url = getattr(settings, "MELHORENVIO_API_URL", None) or (URL_SANDBOX if sandbox else URL_PRODUCAO)
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": f"Plataforma SaaS Demo ({contato})",
        }

    def _req(self, metodo, caminho, **kwargs):
        return requisitar("Melhor Envio", metodo, f"{self.base_url}/api/v2/me{caminho}", headers=self.headers, **kwargs)

    def cotar(self, cep_origem, cep_destino, produtos):
        """produtos: [{"id", "width", "height", "length", "weight", "insurance_value", "quantity"}]"""
        return self._req(
            "POST",
            "/shipment/calculate",
            json={"from": {"postal_code": cep_origem}, "to": {"postal_code": cep_destino}, "products": produtos},
        )

    def adicionar_ao_carrinho(self, dados):
        return self._req("POST", "/cart", json=dados)

    def comprar(self, ids):
        return self._req("POST", "/shipment/checkout", json={"orders": ids})

    def gerar(self, ids):
        return self._req("POST", "/shipment/generate", json={"orders": ids})

    def imprimir(self, ids):
        return self._req("POST", "/shipment/print", json={"orders": ids})

    def rastrear(self, ids):
        return self._req("POST", "/shipment/tracking", json={"orders": ids})
