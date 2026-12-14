"""Regras das avaliações de produtos."""

from django.db.models import Avg, Count, OuterRef, Subquery

from apps.modules.orders.models import Order

from .models import Review

# A compra conta para avaliar a partir do envio (o cliente pode já ter recebido)
STATUS_QUE_PERMITEM_AVALIAR = ["shipped", "delivered"]


class AvaliacaoNaoPermitida(Exception):
    pass


def pedido_que_comprova(user, product):
    return (
        Order.objects.filter(user=user, status__in=STATUS_QUE_PERMITEM_AVALIAR, items__product_variant__product=product)
        .order_by("-created_at")
        .first()
    )


def avaliar(user, product, rating, title="", comment=""):
    """Cria ou atualiza a avaliação do cliente. Sempre volta para moderação."""
    pedido = pedido_que_comprova(user, product)
    if pedido is None:
        raise AvaliacaoNaoPermitida("Você pode avaliar este produto depois de recebê-lo.")
    review, criada = Review.objects.update_or_create(
        user=user,
        product=product,
        defaults={
            "order": pedido,
            "rating": rating,
            "title": title,
            "comment": comment,
            "status": Review.PENDENTE,
            "store_reply": "",
        },
    )
    if rating <= 2:
        # RF077.2: avaliação negativa é chance de resolver o problema antes que ele cresça
        from apps.shared.core.emails import avisar_equipe

        avisar_equipe(
            f"Avaliação negativa ({rating}★): {product.name}",
            f"{user.get_full_name()} avaliou com {rating} estrela(s).\n\n{title}\n{comment}\n\n"
            "Ela está aguardando moderação: responda publicamente mostrando como a loja vai resolver.",
            tipo="avaliacao_negativa",
        )
    return review


def resumo(product):
    dados = Review.objects.filter(product=product, status=Review.APROVADA).aggregate(
        media=Avg("rating"), total=Count("id")
    )
    return {"average": round(dados["media"], 1) if dados["media"] else None, "count": dados["total"]}


def anotar_notas(queryset):
    """Acrescenta rating_average e rating_count aos produtos (subconsultas: sem duplicar linhas)."""
    aprovadas = Review.objects.filter(product=OuterRef("pk"), status=Review.APROVADA).values("product")
    return queryset.annotate(
        rating_average=Subquery(aprovadas.annotate(m=Avg("rating")).values("m")[:1]),
        rating_count=Subquery(aprovadas.annotate(c=Count("id")).values("c")[:1]),
    )


def nome_publico(user):
    """'Maria S.': identifica sem expor o nome completo (minimização, LGPD)."""
    inicial = f" {user.surname[:1]}." if user.surname else ""
    return f"{user.name}{inicial}" if user.is_active else "Cliente"
