from rest_framework.response import Response
from rest_framework.views import APIView

from apps.modules.nfe.models import FiscalInformation
from apps.modules.payments.models import PaymentSettings
from apps.modules.shipping.models import ShippingSettings
from apps.shared.core.permissions import IsTenantStaff

from .serializers import FiscalSettingsSerializer, PaymentSettingsSerializer, ShippingSettingsSerializer

SECOES = {
    "payment": (PaymentSettings, PaymentSettingsSerializer),
    "shipping": (ShippingSettings, ShippingSettingsSerializer),
    "fiscal": (FiscalInformation, FiscalSettingsSerializer),
}


class StoreSettingsView(APIView):
    """GET /api/v1/settings/ -> todas as seções; PATCH {"payment": {...}, "fiscal": {...}}.

    Só a equipe da loja. Cada seção é um registro único por loja (criado na primeira gravação).
    """

    permission_classes = [IsTenantStaff]

    def _instancia(self, model):
        instancia = model.objects.filter(tenant=self.request.tenant).first()
        return instancia or model(tenant=self.request.tenant)

    def get(self, request):
        return Response({nome: serializer(self._instancia(model)).data for nome, (model, serializer) in SECOES.items()})

    def patch(self, request):
        validados = []
        erros = {}
        for nome, (model, serializer_class) in SECOES.items():
            if nome not in request.data:
                continue
            serializer = serializer_class(self._instancia(model), data=request.data[nome], partial=True)
            if serializer.is_valid():
                validados.append(serializer)
            else:
                erros[nome] = serializer.errors
        if erros:
            return Response(erros, status=400)
        for serializer in validados:
            serializer.save(tenant=request.tenant)
        return self.get(request)
