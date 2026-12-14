from django.contrib import admin

from .models import EtapaDeProducao, MaterialDaOrdem, OrdemDeProducao, TempoDeProducao


class EtapaInline(admin.TabularInline):
    model = EtapaDeProducao
    extra = 0


class MaterialInline(admin.TabularInline):
    model = MaterialDaOrdem
    extra = 0


@admin.register(OrdemDeProducao)
class OrdemDeProducaoAdmin(admin.ModelAdmin):
    list_display = ["id", "product_variant", "quantity", "status", "due_date", "responsible"]
    list_filter = ["status"]
    inlines = [EtapaInline, MaterialInline]


admin.site.register(TempoDeProducao)
