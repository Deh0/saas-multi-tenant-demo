"""Preço com campanha (RF072/RF072.1).

`desconto_da_campanha(produto, preco_base)` é chamado pelo `ProductVariant.final_price`, então
vitrine, carrinho, checkout e balcão usam o mesmo preço, sempre calculado no servidor.
As campanhas ativas da loja ficam 60 s em cache (uma consulta por loja, e não uma por produto).
"""

from decimal import ROUND_HALF_UP, Decimal

from django.core.cache import cache
from django.db import connection
from django.utils import timezone

CENTAVO = Decimal("0.01")
PRECO_MINIMO = Decimal("0.01")


def _chave():
    return f"campanhas-ativas:{connection.schema_name}"


def limpar_cache():
    cache.delete(_chave())


def campanhas_ativas():
    dados = cache.get(_chave())
    if dados is None:
        from .models import Campanha

        agora = timezone.now()
        dados = [
            {
                "id": c.id,
                "nome": c.name,
                "tipo": c.discount_type,
                "valor": c.discount_value,
                "fim": c.end_at,
                "produtos": set(c.products.values_list("id", flat=True)),
                "colecoes": set(c.collections.values_list("id", flat=True)),
            }
            for c in Campanha.objects.filter(is_active=True, start_at__lte=agora, end_at__gt=agora)
        ]
        cache.set(_chave(), dados, 60)
    agora = timezone.now()
    return [c for c in dados if c["fim"] > agora]  # o cache pode passar do fim da campanha


def melhor_campanha(produto, preco_base):
    """(campanha, desconto) de maior desconto para o produto, ou (None, 0)."""
    melhor, maior = None, Decimal("0.00")
    for c in campanhas_ativas():
        if produto.pk not in c["produtos"] and produto.collection_id not in c["colecoes"]:
            continue
        if c["tipo"] == "percentage":
            desconto = (preco_base * c["valor"] / 100).quantize(CENTAVO, rounding=ROUND_HALF_UP)
        else:
            desconto = c["valor"]
        desconto = min(desconto, preco_base - PRECO_MINIMO)  # nunca de graça
        if desconto > maior:
            melhor, maior = c, desconto
    return melhor, maior


def desempenho(campanha):
    """RF072.2: pedidos, receita e mais vendidos com o preço da campanha."""
    from django.db.models import Count, Sum

    from apps.modules.orders.models import OrderItem

    vendidos = ["payment_confirmed", "in_production", "ready_to_ship", "shipped", "delivered"]
    itens = OrderItem.objects.filter(campaign=campanha, order__status__in=vendidos)
    resumo = itens.aggregate(pedidos=Count("order", distinct=True), receita=Sum("subtotal"), unidades=Sum("quantity"))
    top = itens.values("product_name_snapshot").annotate(qtd=Sum("quantity")).order_by("-qtd")[:5]
    return {
        "pedidos": resumo["pedidos"],
        "receita": str(resumo["receita"] or "0.00"),
        "unidades": resumo["unidades"] or 0,
        "mais_vendidos": [{"produto": t["product_name_snapshot"], "quantidade": t["qtd"]} for t in top],
    }
