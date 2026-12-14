"""Venda no balcão / PDV (RF051): vendas presenciais registradas no mesmo sistema da loja online.

Assim o estoque, o financeiro e os relatórios enxergam TODAS as vendas. O pagamento é feito na
hora (dinheiro, Pix ou maquininha), então o pedido já nasce pago e entregue, com o nome de quem
vendeu (RF051.1) para o desempenho da equipe.
"""

import re
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction

from apps.modules.inventory import services as estoque
from apps.modules.payments.models import Payment
from apps.shared.users.models import validate_cpf

from . import services as pedidos
from .models import Order, OrderItem

FORMAS_DE_PAGAMENTO = {
    "dinheiro": "Dinheiro",
    "pix": "Pix",
    "cartao_credito": "Cartão de crédito (maquininha)",
    "cartao_debito": "Cartão de débito (maquininha)",
}
EMAIL_CONSUMIDOR_FINAL = "consumidor-final@balcao.invalid"


def consumidor_final():
    """Conta genérica para quem não quer se identificar (não aparece na lista de clientes)."""
    User = get_user_model()
    user = User.objects.filter(email=EMAIL_CONSUMIDOR_FINAL).first()
    if user is None:
        # CPF de 14 dígitos: nunca colide com um CPF real (11) e mantém o campo único
        user = User.objects.create_user(
            email=EMAIL_CONSUMIDOR_FINAL, password=None, cpf="70000000000000", name="Consumidor", surname="final"
        )
    return user


def cliente_por_cpf(cpf, nome="", sobrenome="", email=""):
    """Reaproveita a conta do cliente (mesmo CPF) ou cria uma, sem senha utilizável."""
    User = get_user_model()
    cpf = re.sub(r"\D", "", cpf or "")
    try:
        validate_cpf(cpf)
    except ValidationError as erro:
        raise pedidos.RegraDeNegocio("CPF inválido.") from erro
    user = User.objects.filter(cpf=cpf).first()
    if user is not None:
        return user
    if not nome:
        raise pedidos.RegraDeNegocio("Informe o nome do cliente para cadastrá-lo.")
    email = (email or "").strip().lower() or f"balcao-{cpf}@sem-email.invalid"
    if User.objects.filter(email=email).exists():
        raise pedidos.RegraDeNegocio("Já existe uma conta com este e-mail e outro CPF.")
    # Sem senha: se quiser comprar online depois, o cliente usa "Esqueci minha senha"
    return User.objects.create_user(email=email, password=None, cpf=cpf, name=nome, surname=sobrenome or "")


@transaction.atomic
def vender(vendedor, itens, forma_de_pagamento, cliente=None, desconto=Decimal("0.00")):
    """itens: [(variacao, quantidade)]. Retorna o pedido já pago e entregue."""
    if forma_de_pagamento not in FORMAS_DE_PAGAMENTO:
        raise pedidos.RegraDeNegocio("Forma de pagamento inválida.")
    if not itens:
        raise pedidos.RegraDeNegocio("Adicione ao menos um produto.")
    cliente = cliente or consumidor_final()

    subtotal = Decimal("0.00")
    linhas = []
    for variacao, quantidade in itens:
        if quantidade < 1:
            raise pedidos.RegraDeNegocio("Quantidade inválida.")
        if variacao.product.status != "active" or variacao.status != "active":
            raise pedidos.RegraDeNegocio(f"O produto '{variacao.product.name}' não está ativo.")
        preco = variacao.final_price  # preço calculado no servidor (nunca o enviado pela tela)
        linhas.append((variacao, quantidade, preco))
        subtotal += preco * quantidade
    desconto = min(max(Decimal(desconto or 0), Decimal("0.00")), subtotal)
    total = subtotal - desconto

    order = Order.objects.create(
        user=cliente,
        status=pedidos.AGUARDANDO_PAGAMENTO,
        subtotal_price=subtotal,
        freight_value=Decimal("0.00"),
        discount_value=desconto,
        total_price=total,
        channel="balcao",
        sold_by=vendedor,
    )
    for variacao, quantidade, preco in linhas:
        try:
            estoque.movimentar(
                variacao,
                "reservation",
                quantidade,
                user=vendedor,
                motivo="Venda no balcão",
                referencia_tipo="order",
                referencia_id=order.id,
            )
        except estoque.EstoqueInsuficiente as erro:
            raise pedidos.RegraDeNegocio(str(erro)) from erro
        OrderItem.objects.create(
            order=order,
            product_variant=variacao,
            quantity=quantidade,
            unit_price=preco,
            campaign_id=(variacao.campaign or {}).get("id"),
            discount_value=Decimal("0.00"),
            product_name_snapshot=variacao.product.name,
            variant_snapshot=pedidos._descricao_variacao(variacao),
            subtotal=preco * quantidade,
        )
    Payment.objects.create(
        order=order, payment_method=forma_de_pagamento, amount=total, status="approved", gateway="balcao"
    )
    # Baixa o estoque, lança a venda no financeiro e avisa a equipe (mesmas regras da loja online)
    order = pedidos.marcar_como_pago(order, user=vendedor)
    # O cliente leva na hora: o pedido termina como entregue
    order.status = "delivered"
    order.save(update_fields=["status", "updated_at"])
    pedidos._registrar_historico(order, "delivered", vendedor)
    return order
