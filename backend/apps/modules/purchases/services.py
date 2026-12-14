"""Regras das solicitações de compra (RF068.3 a RF068.5)."""

import re
from datetime import timedelta
from decimal import Decimal
from urllib.parse import quote

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.modules.finance import services as financeiro
from apps.modules.finance.models import DESPESA, Lancamento
from apps.modules.inventory import services as estoque
from apps.modules.inventory.models import Stock
from apps.modules.suppliers.models import SupplierProduct
from apps.shared.core.emails import nome_da_loja

from .models import PurchaseOrder, PurchaseOrderItem

# Caminho normal da compra. Cancelar é permitido enquanto não foi finalizada.
PROXIMO = {
    PurchaseOrder.AGUARDANDO: PurchaseOrder.CONFIRMADO,
    PurchaseOrder.CONFIRMADO: PurchaseOrder.EM_TRANSITO,
    PurchaseOrder.EM_TRANSITO: PurchaseOrder.ENTREGUE,
    PurchaseOrder.ENTREGUE: PurchaseOrder.FINALIZADO,
}
DATA_DO_STATUS = {
    PurchaseOrder.CONFIRMADO: "confirmed_at",
    PurchaseOrder.EM_TRANSITO: "shipped_at",
    PurchaseOrder.ENTREGUE: "delivered_at",
    PurchaseOrder.FINALIZADO: "finished_at",
}


class ErroCompra(Exception):
    pass


# ------------------------------------------------------------------ solicitação + WhatsApp


@transaction.atomic
def criar_solicitacao(fornecedor, itens, user=None, observacoes=""):
    """itens: [(variacao, quantidade, custo_unitario_ou_None)]. Status inicial: aguardando confirmação."""
    if not itens:
        raise ErroCompra("Adicione ao menos um produto.")
    if not fornecedor.is_active:
        raise ErroCompra("Este fornecedor está desativado.")
    compra = PurchaseOrder.objects.create(supplier=fornecedor, requested_by=user, notes=observacoes)
    for variacao, quantidade, custo in itens:
        if custo is None:
            vinculo = SupplierProduct.objects.filter(supplier=fornecedor, product=variacao.product).first()
            custo = vinculo.unit_cost if vinculo else None
        PurchaseOrderItem.objects.create(
            purchase_order=compra, product_variant=variacao, quantity=quantidade, unit_cost=custo
        )
    return compra


def mensagem_whatsapp(compra):
    """Texto pronto para o fornecedor, com produto, categoria, cor, tamanho e quantidade."""
    linhas = [f"Olá, {compra.supplier.name}! Aqui é da {nome_da_loja()}.", "Gostaríamos de fazer o pedido:"]
    for item in compra.items.select_related("product_variant__product__category"):
        variacao = item.product_variant
        produto = variacao.product
        detalhes = [
            d
            for d in [
                produto.category.name if produto.category_id else "",
                f"cor {variacao.color}" if getattr(variacao, "color", None) else "",
                f"tamanho {variacao.size}" if getattr(variacao, "size", None) else "",
            ]
            if d
        ]
        extra = f" ({', '.join(detalhes)})" if detalhes else ""
        linhas.append(f"- {item.quantity}x {produto.name}{extra}")
    if compra.notes:
        linhas.append(f"Obs.: {compra.notes}")
    linhas.append(f"Nosso pedido de compra: #{compra.id}. Pode confirmar o prazo e o valor?")
    return "\n".join(linhas)


def link_whatsapp(compra):
    """https://wa.me/55DDDNUMERO?text=... (abre o WhatsApp com a mensagem preenchida)."""
    digitos = re.sub(r"\D", "", compra.supplier.whatsapp or "")
    if not digitos:
        return None
    if len(digitos) <= 11:  # número brasileiro sem o código do país
        digitos = "55" + digitos
    return f"https://wa.me/{digitos}?text={quote(mensagem_whatsapp(compra))}"


# ------------------------------------------------------------------ andamento


@transaction.atomic
def avancar(compra, novo_status, user=None, recebidos=None):
    """Move a compra para a próxima etapa. Ao FINALIZAR, recebidos = {item_id: quantidade}."""
    compra = PurchaseOrder.objects.select_for_update().get(pk=compra.pk)
    if novo_status == PurchaseOrder.CANCELADO:
        if compra.status == PurchaseOrder.FINALIZADO:
            raise ErroCompra("Compra finalizada não pode ser cancelada.")
    elif PROXIMO.get(compra.status) != novo_status:
        raise ErroCompra(
            f'A compra está "{compra.get_status_display()}": a próxima etapa é '
            f"\"{dict(PurchaseOrder.STATUS_CHOICES).get(PROXIMO.get(compra.status), '-')}\"."
        )
    agora = timezone.now()
    if novo_status == PurchaseOrder.FINALIZADO:
        _receber(compra, recebidos or {}, user)
    # Etapas puladas ficam sem data; a etapa atual recebe a data de agora
    campo = DATA_DO_STATUS.get(novo_status)
    if campo:
        setattr(compra, campo, agora)
    compra.status = novo_status
    compra.save()
    return compra


def _receber(compra, recebidos, user):
    """Confirma as quantidades, dá entrada no estoque e lança a conta a pagar."""
    total = Decimal("0.00")
    for item in compra.items.select_related("product_variant__product"):
        quantidade = int(recebidos.get(str(item.id), recebidos.get(item.id, item.quantity)))
        if quantidade < 0:
            raise ErroCompra("Quantidade recebida inválida.")
        item.received_quantity = quantidade
        item.save(update_fields=["received_quantity"])
        if quantidade:
            estoque.movimentar(
                item.product_variant,
                "entry",
                quantidade,
                user=user,
                motivo=f"Compra #{compra.id} - {compra.supplier.name}",
                referencia_tipo="purchase",
                referencia_id=compra.id,
            )
        if item.unit_cost:
            total += item.unit_cost * quantidade
    if total > 0 and not Lancamento.objects.filter(source=f"compra:{compra.id}").exists():
        # Conta EM ABERTO: o pagamento ao fornecedor é combinado fora do sistema
        Lancamento.objects.create(
            kind=DESPESA,
            category=financeiro.categoria("fornecedores"),
            description=f"Compra #{compra.id} - {compra.supplier.name}",
            amount=total,
            due_date=timezone.localdate(),
            source=f"compra:{compra.id}",
            created_by=user,
        )


# ------------------------------------------------------------------ indicadores


def _media_em_dias(pares):
    dias = [(fim - inicio).total_seconds() / 86400 for inicio, fim in pares if inicio and fim]
    return round(sum(dias) / len(dias), 1) if dias else None


def prazos_do_fornecedor(fornecedor):
    """RF068.4: prazo médio da solicitação (pedido -> finalização) e da entrega (envio -> entrega)."""
    finalizadas = list(
        fornecedor.purchase_orders.filter(status=PurchaseOrder.FINALIZADO).values_list(
            "requested_at", "finished_at", "shipped_at", "delivered_at"
        )
    )
    return {
        "prazo_medio_solicitacao_dias": _media_em_dias([(r, f) for r, f, _, _ in finalizadas]),
        "prazo_medio_entrega_dias": _media_em_dias([(s, d) for _, _, s, d in finalizadas]),
        "compras_finalizadas": len(finalizadas),
    }


def pendentes_ha_mais_de(horas=24):
    """RF068.3.1: solicitações paradas em "Aguardando confirmação"."""
    return PurchaseOrder.objects.filter(
        status=PurchaseOrder.AGUARDANDO, requested_at__lt=timezone.now() - timedelta(hours=horas)
    ).select_related("supplier")


def sugestoes_de_compra():
    """Variações no estoque mínimo, com os fornecedores vinculados ao produto (RF068.2)."""
    baixos = (
        Stock.objects.filter(minimum_quantity__gt=0, quantity__lte=F("reserved_quantity") + F("minimum_quantity"))
        .select_related("product_variant__product")
        .order_by("product_variant__product__name")
    )
    sugestoes = []
    for stock in baixos:
        produto = stock.product_variant.product
        vinculos = SupplierProduct.objects.filter(product=produto, supplier__is_active=True).select_related("supplier")
        sugestoes.append(
            {
                "variant": stock.product_variant_id,
                "produto": str(stock.product_variant),
                "disponivel": stock.available_quantity,
                "minimo": stock.minimum_quantity,
                "fornecedores": [
                    {
                        "id": v.supplier_id,
                        "nome": v.supplier.name,
                        "custo": str(v.unit_cost) if v.unit_cost else None,
                        "principal": v.is_primary,
                    }
                    for v in sorted(vinculos, key=lambda v: not v.is_primary)
                ],
            }
        )
    return sugestoes
