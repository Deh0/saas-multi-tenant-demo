"""Cliente da API da Focus NFe (emissão de NF-e).

Como funciona:
- A loja cadastra a empresa (CNPJ, endereço, certificado digital A1) no painel da Focus NFe
  e recebe um TOKEN. Aqui só enviamos os dados da venda.
- A emissão é ASSÍNCRONA: o POST devolve "processando_autorizacao" e a SEFAZ responde
  alguns segundos depois. Por isso consultamos o status depois (GET).
- Cada nota tem uma "referência" (ref) escolhida por nós, usada para consultar e cancelar.
- Autenticação: HTTP Basic, com o token como usuário e senha vazia.

Documentação: https://focusnfe.com.br/doc/
"""

from django.conf import settings

from apps.integrations.http import requisitar

URL_PRODUCAO = "https://api.focusnfe.com.br"
URL_HOMOLOGACAO = "https://homologacao.focusnfe.com.br"


class FocusNFeClient:
    def __init__(self, token, homologacao=True):
        self.auth = (token, "")
        # FOCUS_API_URL permite apontar para um servidor falso em testes locais
        self.base_url = getattr(settings, "FOCUS_API_URL", None) or (URL_HOMOLOGACAO if homologacao else URL_PRODUCAO)

    def emitir(self, ref, dados):
        return requisitar(
            "Focus NFe", "POST", f"{self.base_url}/v2/nfe", params={"ref": ref}, json=dados, auth=self.auth
        )

    def consultar(self, ref):
        return requisitar("Focus NFe", "GET", f"{self.base_url}/v2/nfe/{ref}", params={"completa": 0}, auth=self.auth)

    def cancelar(self, ref, justificativa):
        return requisitar(
            "Focus NFe",
            "DELETE",
            f"{self.base_url}/v2/nfe/{ref}",
            json={"justificativa": justificativa},
            auth=self.auth,
        )

    def url_arquivo(self, caminho):
        """A Focus devolve caminhos relativos (ex.: /arquivos/...pdf); aqui viram URLs completas."""
        if not caminho:
            return None
        return caminho if caminho.startswith("http") else f"{self.base_url}{caminho}"
