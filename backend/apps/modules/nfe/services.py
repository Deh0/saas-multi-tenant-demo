"""Emissão de NF-e (modelo 55) pela Focus NFe.

Fluxo: pedido pago -> emitir() envia a nota -> a SEFAZ processa em alguns segundos ->
consultar() atualiza o status (autorizado, com DANFE e XML, ou erro, com o motivo).

ATENÇÃO (regras fiscais): os padrões usados aqui (CFOP 5102/6102, CSOSN 102,
PIS/COFINS 07) servem para revenda de mercadoria no Simples Nacional. Cada empresa
tem a sua situação: a loja deve confirmar com o contador e ajustar nas configurações.
"""

from datetime import date
from types import SimpleNamespace
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.integrations.focus.client import FocusNFeClient
from apps.integrations.http import ErroIntegracao
from apps.modules.shipping.services import somente_digitos

from .models import FiscalInformation, Invoice

AUTORIZADO = "autorizado"
PROCESSANDO = "processando_autorizacao"
CANCELADO = "cancelado"


class ErroNotaFiscal(Exception):
    """Erro com mensagem para mostrar ao lojista."""


def configuracao(tenant):
    config = FiscalInformation.objects.filter(tenant=tenant).first()
    if config is None or not (config.focus_token and config.cnpj and config.state):
        return None
    return config


def cliente(config):
    return FocusNFeClient(config.focus_token, homologacao=config.focus_sandbox)


def _ratear(total, pesos):
    """Divide um valor (ex.: frete) entre os itens, proporcionalmente; o último fica com o resto."""
    soma = sum(pesos)
    if not total or not soma:
        return [Decimal("0.00")] * len(pesos)
    partes = [(total * p / soma).quantize(Decimal("0.01")) for p in pesos[:-1]]
    return partes + [total - sum(partes)]


def montar_nota(config, order):
    """Converte o pedido no JSON da Focus NFe."""
    # Endereço copiado no checkout: é o que vale para a nota, mesmo que o cliente mude depois.
    snapshot = order.delivery_address_snapshot or {}
    if not snapshot.get("cep"):
        raise ErroNotaFiscal("O pedido não tem endereço de entrega, que é obrigatório na NF-e.")
    endereco = SimpleNamespace(
        street=snapshot.get("street", ""),
        number=snapshot.get("number", ""),
        complement=snapshot.get("complement") or "",
        district=snapshot.get("district", ""),
        city=snapshot.get("city", ""),
        state=snapshot.get("state", ""),
        cep=snapshot.get("cep", ""),
    )
    itens = list(order.items.select_related("product_variant__product").order_by("id"))
    sem_ncm = [i.product_name_snapshot for i in itens if not i.product_variant.product.ncm]
    if sem_ncm:
        raise ErroNotaFiscal("Cadastre o NCM destes produtos antes de emitir a nota: " + ", ".join(sem_ncm))

    mesmo_estado = endereco.state.upper() == config.state.upper()
    cfop = config.cfop_internal if mesmo_estado else config.cfop_interstate
    frete_por_item = _ratear(order.freight_value, [i.subtotal for i in itens])
    # Desconto do cupom: a SEFAZ exige que a soma dos descontos dos itens seja igual ao total
    desconto_por_item = _ratear(order.discount_value, [i.subtotal for i in itens])
    user = order.user

    return {
        "natureza_operacao": config.nature_of_operation,
        "data_emissao": timezone.localtime().isoformat(timespec="seconds"),
        "tipo_documento": 1,  # 1 = saída
        "finalidade_emissao": 1,  # 1 = normal
        "cnpj_emitente": somente_digitos(config.cnpj),
        "nome_destinatario": f"{user.name} {user.surname}".strip(),
        "cpf_destinatario": somente_digitos(user.cpf),
        "email_destinatario": user.email,
        "telefone_destinatario": somente_digitos(user.phone_number) or None,
        "logradouro_destinatario": endereco.street,
        "numero_destinatario": endereco.number,
        "complemento_destinatario": endereco.complement or None,
        "bairro_destinatario": endereco.district,
        "municipio_destinatario": endereco.city,
        "uf_destinatario": endereco.state.upper(),
        "cep_destinatario": somente_digitos(endereco.cep),
        "pais_destinatario": "Brasil",
        "indicador_inscricao_estadual_destinatario": 9,  # 9 = não contribuinte (pessoa física)
        "consumidor_final": 1,
        "presenca_comprador": 2,  # 2 = operação pela internet
        "local_destino": 1 if mesmo_estado else 2,  # 1 = interna, 2 = interestadual
        "modalidade_frete": 0 if order.freight_value else 9,  # 0 = por conta do emitente, 9 = sem frete
        "valor_frete": str(order.freight_value),
        "valor_produtos": str(order.subtotal_price),
        "valor_desconto": str(order.discount_value),
        "valor_total": str(order.total_price),
        "items": [
            {
                "numero_item": numero,
                "codigo_produto": item.product_variant.sku,
                "descricao": item.product_name_snapshot,
                "codigo_ncm": item.product_variant.product.ncm,
                "cfop": cfop,
                "unidade_comercial": "UN",
                "quantidade_comercial": item.quantity,
                "valor_unitario_comercial": str(item.unit_price),
                "unidade_tributavel": "UN",
                "quantidade_tributavel": item.quantity,
                "valor_unitario_tributavel": str(item.unit_price),
                "valor_bruto": str(item.subtotal),
                "valor_frete": str(frete) if frete else None,
                "valor_desconto": str(desconto) if desconto else None,
                "icms_origem": 0,  # 0 = nacional
                "icms_situacao_tributaria": config.icms_csosn,
                "pis_situacao_tributaria": config.pis_cofins_cst,
                "cofins_situacao_tributaria": config.pis_cofins_cst,
            }
            for numero, (item, frete, desconto) in enumerate(zip(itens, frete_por_item, desconto_por_item), start=1)
        ],
    }


def _aplicar_resposta(invoice, config, dados):
    dados = dados or {}
    invoice.status = dados.get("status") or invoice.status
    invoice.invoice_number = dados.get("numero") or invoice.invoice_number
    invoice.series = dados.get("serie") or invoice.series
    invoice.access_key = dados.get("chave_nfe") or invoice.access_key
    invoice.sefaz_protocol = dados.get("protocolo") or invoice.sefaz_protocol
    api = cliente(config)
    invoice.danfe_url = api.url_arquivo(dados.get("caminho_danfe")) or invoice.danfe_url
    invoice.xml_url = api.url_arquivo(dados.get("caminho_xml_nota_fiscal")) or invoice.xml_url
    if invoice.status == AUTORIZADO and not invoice.issued_date:
        invoice.issued_date = date.today()
    if invoice.status.startswith("erro") or invoice.status == "denegado":
        invoice.rejection_reason = dados.get("mensagem_sefaz") or dados.get("mensagem") or invoice.rejection_reason
    invoice.save()
    return invoice


@transaction.atomic
def emitir(tenant, order):
    config = configuracao(tenant)
    if config is None:
        raise ErroNotaFiscal("Configure os dados fiscais e o token da Focus NFe nas configurações da loja.")
    if order.status != "payment_confirmed":
        raise ErroNotaFiscal("A NF-e só pode ser emitida para pedidos pagos.")
    if order.invoices.filter(status__in=[AUTORIZADO, PROCESSANDO]).exists():
        raise ErroNotaFiscal("Este pedido já tem uma NF-e autorizada ou em processamento.")

    dados = montar_nota(config, order)
    # Uma referência por tentativa: se a SEFAZ rejeitar, corrigimos e emitimos com outra referência.
    tentativa = order.invoices.count() + 1
    ref = f"pedido-{order.id}-{tentativa}"
    invoice = Invoice.objects.create(order=order, focus_ref=ref, amount=order.total_price, status=PROCESSANDO)
    try:
        resposta = cliente(config).emitir(ref, dados)
    except ErroIntegracao as erro:
        invoice.status = "erro_envio"
        invoice.rejection_reason = str(erro)
        invoice.save()
        return invoice
    return _aplicar_resposta(invoice, config, resposta)


def consultar(tenant, invoice):
    config = configuracao(tenant)
    if config is None:
        raise ErroNotaFiscal("Configure a Focus NFe nas configurações da loja.")
    try:
        resposta = cliente(config).consultar(invoice.focus_ref)
    except ErroIntegracao as erro:
        raise ErroNotaFiscal(str(erro)) from erro
    return _aplicar_resposta(invoice, config, resposta)


def cancelar(tenant, invoice, justificativa):
    justificativa = (justificativa or "").strip()
    if not 15 <= len(justificativa) <= 255:
        raise ErroNotaFiscal("A justificativa do cancelamento deve ter entre 15 e 255 caracteres.")
    if invoice.status != AUTORIZADO:
        raise ErroNotaFiscal("Só é possível cancelar notas autorizadas.")
    config = configuracao(tenant)
    if config is None:
        raise ErroNotaFiscal("Configure a Focus NFe nas configurações da loja.")
    try:
        resposta = cliente(config).cancelar(invoice.focus_ref, justificativa)
    except ErroIntegracao as erro:
        raise ErroNotaFiscal(str(erro)) from erro
    return _aplicar_resposta(invoice, config, resposta)


def emitir_automaticamente(tenant, order):
    """Chamado quando o pedido é pago. Nunca deixa um erro da nota afetar o pagamento."""
    config = FiscalInformation.objects.filter(tenant=tenant).first()
    if not (config and config.auto_issue and configuracao(tenant)):
        return None
    try:
        return emitir(tenant, order)
    except ErroNotaFiscal:
        return None  # o lojista vê o problema no painel e emite manualmente
