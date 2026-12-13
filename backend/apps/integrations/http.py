"""Base comum para chamar APIs externas (Mercado Pago, Focus NFe, Melhor Envio).

- Sempre com tempo limite: sem isso, uma API lenta trava o nosso servidor.
- Erros viram ErroIntegracao, com uma mensagem que dá para mostrar ao lojista.
"""

import logging

import requests

logger = logging.getLogger(__name__)

TIMEOUT = (5, 30)  # (segundos para conectar, segundos para receber a resposta)


class ErroIntegracao(Exception):
    def __init__(self, mensagem, status=None, dados=None):
        super().__init__(mensagem)
        self.status = status
        self.dados = dados


def requisitar(servico, metodo, url, **kwargs):
    """Faz a requisição e devolve o JSON da resposta (ou None, se vier vazia)."""
    kwargs.setdefault("timeout", TIMEOUT)
    try:
        resposta = requests.request(metodo, url, **kwargs)
    except requests.RequestException as erro:
        logger.warning("%s: falha de conexão em %s %s: %s", servico, metodo, url, erro)
        raise ErroIntegracao(f"{servico}: não foi possível conectar ({erro.__class__.__name__}).") from erro

    try:
        dados = resposta.json() if resposta.content else None
    except ValueError:
        dados = {"texto": resposta.text[:500]}

    if resposta.status_code >= 400:
        logger.warning("%s: erro %s em %s %s: %s", servico, resposta.status_code, metodo, url, dados)
        raise ErroIntegracao(
            f"{servico}: {extrair_mensagem(dados) or 'erro ' + str(resposta.status_code)}",
            status=resposta.status_code,
            dados=dados,
        )
    return dados


def extrair_mensagem(dados):
    """Tenta achar a mensagem de erro nos formatos usados pelas APIs."""
    if not isinstance(dados, dict):
        return None
    for chave in ("mensagem", "message", "error", "erro", "texto"):
        if isinstance(dados.get(chave), str):
            mensagem = dados[chave]
            # Mercado Pago detalha os problemas em "cause"; Focus NFe em "erros"
            detalhes = dados.get("cause") or dados.get("erros") or []
            if isinstance(detalhes, list) and detalhes:
                textos = [d.get("description") or d.get("mensagem") for d in detalhes if isinstance(d, dict)]
                textos = [t for t in textos if t]
                if textos:
                    mensagem += " (" + "; ".join(textos) + ")"
            return mensagem
    if isinstance(dados.get("errors"), dict):  # Melhor Envio: {"errors": {"campo": ["msg"]}}
        return "; ".join(f"{k}: {' '.join(v) if isinstance(v, list) else v}" for k, v in dados["errors"].items())
    return None
