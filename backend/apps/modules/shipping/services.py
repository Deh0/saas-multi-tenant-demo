"""Regras de frete: cotação no checkout e geração de etiqueta (Melhor Envio).

Segurança: o preço do frete NUNCA vem do navegador. No checkout recebemos só o ID do
serviço escolhido e cotamos de novo aqui, no servidor; o preço usado é o desta cotação.
"""

import re
from decimal import Decimal

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction

from apps.integrations.http import ErroIntegracao
from apps.integrations.melhorenvio.client import MelhorEnvioClient

from .models import Shipping, ShippingSettings

# Usado quando o produto não tem medidas cadastradas (tamanho mínimo aceito pelos Correios).
DIMENSOES_PADRAO = {"width": Decimal("11"), "height": Decimal("2"), "length": Decimal("16"), "weight": Decimal("0.3")}


class ErroFrete(Exception):
    """Erro com mensagem para mostrar ao usuário."""


def somente_digitos(texto):
    return re.sub(r"\D", "", texto or "")


def configuracao(tenant):
    """Retorna a configuração de envio da loja, ou None se ainda não estiver pronta."""
    config = ShippingSettings.objects.filter(tenant=tenant).first()
    return config if config and config.configurado else None


def cliente(config):
    return MelhorEnvioClient(config.me_token, sandbox=config.me_sandbox, contato=config.contact_email or "sem-email")


def _medida(detalhes, campo):
    """Lê peso/dimensão do ProductDetail; sem cadastro, usa a medida padrão."""
    valor = getattr(detalhes, campo, None) if detalhes is not None else None
    return float(valor or DIMENSOES_PADRAO[campo])


def _detalhes(product):
    # OneToOne reverso: se o produto não tem ProductDetail, o acesso lança exceção.
    try:
        return product.details
    except ObjectDoesNotExist:
        return None


def _produtos(itens):
    """itens: lista de (variação, quantidade) -> formato de produtos da cotação.

    Peso e dimensões ficam no ProductDetail do produto (opcional).
    """
    produtos = []
    for variante, quantidade in itens:
        detalhes = _detalhes(variante.product)
        produtos.append(
            {
                "id": str(variante.id),
                "width": _medida(detalhes, "width"),
                "height": _medida(detalhes, "height"),
                "length": _medida(detalhes, "length"),
                "weight": _medida(detalhes, "weight"),
                "insurance_value": float(variante.final_price),
                "quantity": quantidade,
            }
        )
    return produtos


def cotar(tenant, cep_destino, itens):
    """Retorna as opções de frete disponíveis, da mais barata para a mais cara."""
    config = configuracao(tenant)
    if config is None:
        raise ErroFrete("Esta loja ainda não configurou o frete.")
    cep = somente_digitos(cep_destino)
    if len(cep) != 8:
        raise ErroFrete("Informe um CEP válido, com 8 dígitos.")
    try:
        resposta = cliente(config).cotar(somente_digitos(config.postal_code), cep, _produtos(itens))
    except ErroIntegracao as erro:
        raise ErroFrete(f"Não foi possível calcular o frete agora. {erro}") from erro

    opcoes = []
    for servico in resposta or []:
        if servico.get("error"):  # serviço indisponível para esse CEP ou tamanho de pacote
            continue
        preco = servico.get("custom_price") or servico.get("price")
        if preco is None:
            continue
        opcoes.append(
            {
                "id": servico["id"],
                "name": servico.get("name"),
                "company": (servico.get("company") or {}).get("name"),
                "price": str(Decimal(str(preco)).quantize(Decimal("0.01"))),
                "delivery_days": servico.get("custom_delivery_time") or servico.get("delivery_time"),
            }
        )
    if not opcoes:
        raise ErroFrete("Nenhuma opção de frete disponível para este CEP.")
    return sorted(opcoes, key=lambda o: Decimal(o["price"]))


def cotacao_do_servico(tenant, cep_destino, itens, service_id):
    """Cota de novo e devolve a opção escolhida (com o preço calculado no servidor)."""
    for opcao in cotar(tenant, cep_destino, itens):
        if str(opcao["id"]) == str(service_id):
            return opcao
    raise ErroFrete("A opção de frete escolhida não está mais disponível. Calcule o frete novamente.")


def _endereco_remetente(config):
    documento = somente_digitos(config.sender_document)
    dados = {
        "name": config.sender_name,
        "phone": somente_digitos(config.sender_phone),
        "email": config.contact_email,
        "address": config.street,
        "number": config.number,
        "complement": config.complement,
        "district": config.district,
        "city": config.city,
        "state_abbr": config.state,
        "country_id": "BR",
        "postal_code": somente_digitos(config.postal_code),
    }
    if len(documento) == 14:
        dados["company_document"] = documento
        dados["state_register"] = config.sender_state_registration
    else:
        dados["document"] = documento
    return dados


def _endereco_destinatario(order):
    # Endereço copiado no checkout (Order.delivery_address_snapshot)
    user, endereco = order.user, order.delivery_address_snapshot or {}
    return {
        "name": f"{user.name} {user.surname}".strip(),
        "phone": somente_digitos(user.phone_number),
        "email": user.email,
        "document": somente_digitos(user.cpf),
        "address": endereco.get("street", ""),
        "number": endereco.get("number", ""),
        "complement": endereco.get("complement") or "",
        "district": endereco.get("district", ""),
        "city": endereco.get("city", ""),
        "state_abbr": endereco.get("state", ""),
        "country_id": "BR",
        "postal_code": somente_digitos(endereco.get("cep")),
    }


@transaction.atomic
def gerar_etiqueta(tenant, order):
    """Compra e gera a etiqueta do pedido no Melhor Envio (debita o saldo da conta da loja)."""
    shipping = Shipping.objects.select_for_update().filter(order=order).first()
    if shipping is None or not shipping.service_id:
        raise ErroFrete("Este pedido não tem um frete do Melhor Envio escolhido.")
    if shipping.label_url:
        raise ErroFrete("A etiqueta deste pedido já foi gerada.")
    if order.status != "payment_confirmed":
        raise ErroFrete("Gere a etiqueta só depois que o pedido for pago.")
    config = configuracao(tenant)
    if config is None:
        raise ErroFrete("Configure o Melhor Envio nas configurações da loja.")

    itens = list(order.items.select_related("product_variant__product"))
    nota = order.invoices.filter(status="autorizado").first()
    opcoes = {"insurance_value": float(order.subtotal_price), "receipt": False, "own_hand": False}
    if nota and nota.access_key:
        opcoes["invoice"] = {"key": nota.access_key}
    else:
        # Sem NF-e autorizada, o envio segue com declaração de conteúdo (não comercial)
        opcoes["non_commercial"] = True

    volume = _produtos([(i.product_variant, i.quantity) for i in itens])
    dados = {
        "service": shipping.service_id,
        "from": _endereco_remetente(config),
        "to": _endereco_destinatario(order),
        "products": [
            {"name": i.product_name_snapshot, "quantity": i.quantity, "unitary_value": float(i.unit_price)}
            for i in itens
        ],
        # Simplificação do MVP: um volume com as maiores medidas e a soma dos pesos
        "volumes": [
            {
                "width": max(p["width"] for p in volume),
                "height": sum(p["height"] * p["quantity"] for p in volume),
                "length": max(p["length"] for p in volume),
                "weight": round(sum(p["weight"] * p["quantity"] for p in volume), 3),
            }
        ],
        "options": {**opcoes, "platform": "Plataforma SaaS Demo", "tags": [{"tag": f"Pedido {order.id}"}]},
    }

    api = cliente(config)
    try:
        carrinho = api.adicionar_ao_carrinho(dados)
        etiqueta_id = carrinho["id"]
        api.comprar([etiqueta_id])
        api.gerar([etiqueta_id])
        impressao = api.imprimir([etiqueta_id])
    except ErroIntegracao as erro:
        raise ErroFrete(str(erro)) from erro

    shipping.external_id = etiqueta_id
    shipping.label_url = impressao.get("url")
    shipping.delivery_status = "label_generated"
    shipping.save()
    return shipping


def atualizar_rastreio(tenant, order):
    shipping = Shipping.objects.filter(order=order).first()
    if shipping is None or not shipping.external_id:
        raise ErroFrete("Este pedido ainda não tem etiqueta.")
    config = configuracao(tenant)
    if config is None:
        raise ErroFrete("Configure o Melhor Envio nas configurações da loja.")
    try:
        resposta = cliente(config).rastrear([shipping.external_id]) or {}
    except ErroIntegracao as erro:
        raise ErroFrete(str(erro)) from erro
    dados = resposta.get(shipping.external_id) or {}
    codigo_anterior = shipping.tracking_number
    shipping.tracking_number = dados.get("tracking") or shipping.tracking_number
    shipping.delivery_status = dados.get("status") or shipping.delivery_status
    shipping.save()
    _sincronizar_pedido(order, shipping, codigo_anterior)
    return shipping


# Status do Melhor Envio que movem o pedido automaticamente
STATUS_DO_PEDIDO_POR_ENVIO = {"posted": "shipped", "delivered": "delivered"}


def _sincronizar_pedido(order, shipping, codigo_anterior):
    """Avisa o cliente do código de rastreio e acompanha postagem/entrega no pedido."""
    from apps.modules.orders import notificacoes
    from apps.modules.orders import services as pedidos  # import aqui: pedidos já importa este módulo

    if shipping.tracking_number and shipping.tracking_number != codigo_anterior:
        notificacoes.codigo_de_rastreio(order, shipping.tracking_number)

    alvo = STATUS_DO_PEDIDO_POR_ENVIO.get(shipping.delivery_status)
    caminho = ["shipped", "delivered"] if alvo == "delivered" else [alvo] if alvo else []
    for status in caminho:
        order.refresh_from_db()
        if status in pedidos.TRANSICOES_DA_EQUIPE.get(order.status, set()):
            pedidos.avancar_status(order, status)
