"""Funcionários e cargos (RF082 a RF086). Só o DONO da loja acessa.

GET/POST            /api/v1/staff/roles/                     cargos {name, permissions: ["financeiro", ...]}
PATCH/DELETE        /api/v1/staff/roles/<id>/                (DELETE ?confirm=1 quando há funcionários)
GET                 /api/v1/staff/employees/?status=active|inactive
POST                /api/v1/staff/employees/                 cadastra; devolve a senha provisória UMA vez
GET/PATCH           /api/v1/staff/employees/<id>/            perfil + atividades / cargo, função, permissões
POST                /api/v1/staff/employees/<id>/deactivate/  | /reactivate/ | /reset-password/
GET                 /api/v1/staff/indicators/?days=30
GET                 /api/v1/staff/modules/                   módulos que podem ser liberados
"""

import re

from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from rest_framework import mixins, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.shared.core.permissions import MODULOS_ERP, eh_dono
from apps.shared.users import funcionarios as servico
from apps.shared.users.auditoria import registrar
from apps.shared.users.models import AuditLog, Employee, Role, validate_cpf


class SoODono(permissions.BasePermission):
    message = "Só o dono da loja gerencia funcionários e cargos."

    def has_permission(self, request, view):
        return eh_dono(request.user)


class CargoSerializer(serializers.ModelSerializer):
    funcionarios = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = ["id", "name", "description", "permissions", "status", "funcionarios"]

    def get_funcionarios(self, obj):
        return obj.employees.filter(status="active").count()

    def validate_permissions(self, valor):
        try:
            return servico.validar_modulos(valor)
        except servico.ErroFuncionarios as erro:
            raise serializers.ValidationError(str(erro))


class FuncionarioSerializer(serializers.ModelSerializer):
    nome = serializers.CharField(source="user.get_full_name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    cargo = serializers.CharField(source="role.name", read_only=True, default=None)
    modulos = serializers.SerializerMethodField()
    dois_fatores = serializers.SerializerMethodField()
    ultimo_acesso = serializers.DateTimeField(source="user.last_login", read_only=True)

    class Meta:
        model = Employee
        fields = [
            "id",
            "nome",
            "email",
            "role",
            "cargo",
            "employee_function",
            "admission_date",
            "termination_date",
            "status",
            "permissions_override",
            "modulos",
            "dois_fatores",
            "ultimo_acesso",
            "created_at",
        ]
        read_only_fields = ["termination_date", "status", "created_at"]

    def get_modulos(self, obj):
        if obj.permissions_override is not None:
            return obj.permissions_override
        return (obj.role.permissions or []) if obj.role else []

    def get_dois_fatores(self, obj):
        return obj.user.totp_enabled_at is not None

    def validate_permissions_override(self, valor):
        if valor is None:
            return None
        try:
            return servico.validar_modulos(valor)
        except servico.ErroFuncionarios as erro:
            raise serializers.ValidationError(str(erro))


class NovoFuncionarioSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    surname = serializers.CharField(max_length=255)
    email = serializers.EmailField()
    cpf = serializers.CharField(max_length=14)
    phone_number = serializers.CharField(max_length=20, required=False, allow_blank=True)
    employee_function = serializers.CharField(max_length=255, required=False, allow_blank=True)
    admission_date = serializers.DateField(required=False, allow_null=True)
    role = serializers.PrimaryKeyRelatedField(queryset=Role.objects.all(), required=False, allow_null=True)

    def validate_cpf(self, valor):
        cpf = re.sub(r"\D", "", valor)
        from django.core.exceptions import ValidationError

        try:
            validate_cpf(cpf)
        except ValidationError as erro:
            raise serializers.ValidationError(erro.messages)
        if get_user_model().objects.filter(cpf=cpf).exists():
            raise serializers.ValidationError("Já existe uma conta com este CPF nesta loja.")
        return cpf


class CargoViewSet(viewsets.ModelViewSet):
    serializer_class = CargoSerializer
    permission_classes = [SoODono]
    queryset = Role.objects.all().order_by("name")
    pagination_class = None

    def perform_create(self, serializer):
        cargo = serializer.save()
        registrar(
            self.request, AuditLog.FUNCIONARIOS, operacao="criar_cargo", cargo=cargo.name, modulos=cargo.permissions
        )

    def perform_update(self, serializer):
        cargo = serializer.save()
        registrar(
            self.request, AuditLog.FUNCIONARIOS, operacao="alterar_cargo", cargo=cargo.name, modulos=cargo.permissions
        )

    def destroy(self, request, *args, **kwargs):
        cargo = self.get_object()
        try:
            servico.excluir_cargo(cargo, confirmar=request.query_params.get("confirm") == "1")
        except servico.ErroFuncionarios as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_409_CONFLICT)
        registrar(request, AuditLog.FUNCIONARIOS, operacao="excluir_cargo", cargo=cargo.name)
        return Response(status=status.HTTP_204_NO_CONTENT)


class FuncionarioViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet
):
    serializer_class = FuncionarioSerializer
    permission_classes = [SoODono]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = Employee.objects.select_related("user", "role").order_by("user__name")
        filtro = self.request.query_params.get("status", "active")
        return qs.filter(status="active") if filtro == "active" else qs.exclude(status="active")

    def get_object(self):
        # o perfil abre também para desativados (histórico preservado, RF083.1)
        return get_object_or_404(Employee.objects.select_related("user", "role"), pk=self.kwargs["pk"])

    def create(self, request):
        entrada = NovoFuncionarioSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        dados = dict(entrada.validated_data)
        try:
            funcionario, senha = servico.cadastrar(dados, cargo=dados.pop("role", None))
        except servico.ErroFuncionarios as erro:
            return Response({"detail": str(erro)}, status=status.HTTP_400_BAD_REQUEST)
        registrar(request, AuditLog.FUNCIONARIOS, operacao="cadastrar", funcionario=funcionario.user.email)
        # A senha provisória aparece só nesta resposta: o dono repassa ao funcionário
        return Response(
            {**FuncionarioSerializer(funcionario).data, "senha_provisoria": senha}, status=status.HTTP_201_CREATED
        )

    def retrieve(self, request, *args, **kwargs):
        funcionario = self.get_object()
        return Response(
            {
                **FuncionarioSerializer(funcionario).data,
                "desempenho": servico.desempenho(funcionario),
                "atividades": [
                    {"data": a.created_at, "acao": a.action, "detalhes": a.details}
                    for a in servico.atividades(funcionario)
                ],
            }
        )

    def perform_update(self, serializer):
        funcionario = serializer.save()
        registrar(
            self.request,
            AuditLog.FUNCIONARIOS,
            operacao="alterar",
            funcionario=funcionario.user.email,
            campos=sorted(serializer.validated_data),
        )

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        funcionario = self.get_object()
        if funcionario.user_id == request.user.pk:
            return Response({"detail": "Você não pode desativar a própria conta."}, status=400)
        servico.desativar(funcionario)
        registrar(request, AuditLog.FUNCIONARIOS, operacao="desativar", funcionario=funcionario.user.email)
        return Response(FuncionarioSerializer(funcionario).data)

    @action(detail=True, methods=["post"])
    def reactivate(self, request, pk=None):
        funcionario = self.get_object()
        servico.reativar(funcionario)
        registrar(request, AuditLog.FUNCIONARIOS, operacao="reativar", funcionario=funcionario.user.email)
        return Response(FuncionarioSerializer(funcionario).data)

    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, pk=None):
        funcionario = self.get_object()
        senha = servico.redefinir_senha(funcionario)
        registrar(request, AuditLog.FUNCIONARIOS, operacao="nova_senha", funcionario=funcionario.user.email)
        return Response({"senha_provisoria": senha})


class IndicadoresView(APIView):
    permission_classes = [SoODono]

    def get(self, request):
        try:
            dias = int(request.query_params.get("days", 30))
        except ValueError:
            dias = 30
        return Response(servico.indicadores(dias if dias in (7, 30, 90) else 30))


class ModulosView(APIView):
    permission_classes = [SoODono]

    def get(self, request):
        return Response([{"id": k, "nome": v} for k, v in MODULOS_ERP.items()])
