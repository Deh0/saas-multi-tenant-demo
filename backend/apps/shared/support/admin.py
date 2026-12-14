"""Atendimento pela equipe da plataforma (admin do domínio público)."""

from django.contrib import admin
from django.db import connection
from django_tenants.utils import get_public_schema_name

from .models import Chamado, MensagemChamado
from .services import avisar_loja_da_resposta


class MensagemInline(admin.StackedInline):
    model = MensagemChamado
    extra = 1
    fields = ["author_kind", "author_name", "text", "created_at"]
    readonly_fields = ["created_at"]


@admin.register(Chamado)
class ChamadoAdmin(admin.ModelAdmin):
    list_display = ["protocol", "tenant", "subject", "category", "status", "updated_at"]
    list_filter = ["status", "category", "tenant"]
    search_fields = ["protocol", "subject", "opened_by_email"]
    readonly_fields = ["protocol", "tenant", "opened_by_name", "opened_by_email", "created_at"]
    fields = [
        "protocol",
        "tenant",
        "subject",
        "category",
        "status",
        "opened_by_name",
        "opened_by_email",
        "created_at",
        "quote_amount",
        "quote_days",
        "quote_status",
    ]

    def save_model(self, request, obj, form, change):
        # RF081: ao informar valor e prazo, o orçamento fica "orçado" e a loja é avisada
        orcou = obj.category == "orcamento" and obj.quote_amount and obj.quote_status in ("", "requested")
        if orcou:
            obj.quote_status = "quoted"
        super().save_model(request, obj, form, change)
        if orcou:
            avisar_loja_da_resposta(obj)

    inlines = [MensagemInline]

    def has_module_permission(self, request):
        # Só aparece no admin da PLATAFORMA (o admin de cada loja não vê chamados de ninguém)
        return connection.schema_name == get_public_schema_name() and super().has_module_permission(request)

    def save_formset(self, request, form, formset, change):
        novas = [m for m in formset.save(commit=False) if m.pk is None]
        for mensagem in novas:
            mensagem.author_kind = MensagemChamado.PLATAFORMA
            mensagem.author_name = mensagem.author_name or request.user.get_full_name() or "Suporte"
        formset.save()
        if novas:
            chamado = form.instance
            if chamado.status == "open":
                chamado.status = "waiting_store"
                chamado.save(update_fields=["status", "updated_at"])
            avisar_loja_da_resposta(chamado)
