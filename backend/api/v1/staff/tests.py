"""Funcionários e cargos: só o dono gerencia, senha provisória, primeiro acesso e desativação."""

from django.core import mail

from apps.shared.core.testing import LojaTestCase
from apps.shared.users.models import AuditLog, Employee, Role

URL = "/api/v1/staff/"
LOGIN = "/api/v1/auth/token/"
REFRESH = "/api/v1/auth/token/refresh/"


class FuncionariosTests(LojaTestCase):
    def setUp(self):
        super().setUp()
        self.api_dono = self.cliente_api(self.dono)
        self.cargo = Role.objects.create(name="Vendedor", permissions=["clientes"])

    def cadastrar(self, **extra):
        dados = {
            "name": "Ana",
            "surname": "Lima",
            "email": "ana@loja.com",
            "cpf": "390.533.447-05",
            "role": self.cargo.id,
        }
        resposta = self.api_dono.post(f"{URL}employees/", {**dados, **extra})
        self.assertEqual(resposta.status_code, 201, resposta.data)
        return resposta.data

    def entrar(self, senha, email="ana@loja.com"):
        return self.cliente_api().post(LOGIN, {"email": email, "password": senha})

    def test_cadastro_gera_senha_provisoria_e_boas_vindas_sem_a_senha(self):
        dados = self.cadastrar()
        senha = dados["senha_provisoria"]
        self.assertEqual(len(senha), 12)
        self.assertEqual(dados["modulos"], ["clientes"])
        self.assertIn("ana@loja.com", mail.outbox[0].to)
        self.assertNotIn(senha, mail.outbox[0].body)  # a senha não vai por e-mail
        # a senha não aparece de novo
        self.assertNotIn("senha_provisoria", self.api_dono.get(f"{URL}employees/{dados['id']}/").data)

    def test_primeiro_acesso_exige_criar_a_senha(self):
        senha = self.cadastrar()["senha_provisoria"]
        tokens = self.entrar(senha).data
        api = self.cliente_api()
        api.credentials(HTTP_X_ACCESS_TOKEN=f"Bearer {tokens['access']}")

        bloqueado = api.get("/api/v1/customers/")
        self.assertEqual(bloqueado.status_code, 403)
        self.assertEqual(bloqueado.data["code"], "password_change_required")
        self.assertTrue(api.get("/api/v1/auth/me/").data["must_change_password"])

        troca = api.post(
            "/api/v1/auth/password-change/", {"current_password": senha, "new_password": "Minha-senha-nova-9"}
        )
        self.assertEqual(troca.status_code, 200, troca.data)
        novo = self.entrar("Minha-senha-nova-9").data
        api.credentials(HTTP_X_ACCESS_TOKEN=f"Bearer {novo['access']}")
        self.assertEqual(api.get("/api/v1/customers/").status_code, 200)  # o cargo libera "clientes"
        self.assertEqual(api.get("/api/v1/finance/entries/").status_code, 403)  # mas não o financeiro

    def test_permissao_individual_substitui_a_do_cargo(self):
        dados = self.cadastrar()
        self.api_dono.patch(f"{URL}employees/{dados['id']}/", {"permissions_override": ["financeiro"]}, format="json")
        funcionario = Employee.objects.get(pk=dados["id"])
        funcionario.user.must_change_password = False
        funcionario.user.save()
        api = self.cliente_api(funcionario.user)
        self.assertEqual(api.get("/api/v1/finance/entries/").status_code, 200)
        self.assertEqual(api.get("/api/v1/customers/").status_code, 403)

    def test_modulo_inexistente_e_recusado(self):
        resposta = self.api_dono.post(f"{URL}roles/", {"name": "X", "permissions": ["funcionarios"]}, format="json")
        self.assertEqual(resposta.status_code, 400)

    def test_funcionario_nao_gerencia_funcionarios(self):
        dados = self.cadastrar()
        funcionario = Employee.objects.get(pk=dados["id"]).user
        funcionario.must_change_password = False
        funcionario.save()
        api = self.cliente_api(funcionario)
        # Tentativa de escalada: dar a si mesmo o financeiro
        self.assertEqual(
            api.patch(f"{URL}roles/{self.cargo.id}/", {"permissions": ["financeiro"]}, format="json").status_code, 403
        )
        self.assertEqual(api.get(f"{URL}employees/").status_code, 403)

    def test_desativar_derruba_sessao_e_reativar_volta(self):
        dados = self.cadastrar()
        senha = dados["senha_provisoria"]
        tokens = self.entrar(senha).data

        self.api_dono.post(f"{URL}employees/{dados['id']}/deactivate/")

        self.assertEqual(self.cliente_api().post(REFRESH, {"refresh": tokens["refresh"]}).status_code, 401)
        self.assertEqual(self.entrar(senha).status_code, 401)
        self.assertEqual(len(self.api_dono.get(f"{URL}employees/?status=inactive").data["results"]), 1)
        self.api_dono.post(f"{URL}employees/{dados['id']}/reactivate/")
        self.assertEqual(self.entrar(senha).status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.FUNCIONARIOS, details__operacao="desativar").exists())

    def test_excluir_cargo_com_funcionarios_pede_confirmacao(self):
        self.cadastrar()
        self.assertEqual(self.api_dono.delete(f"{URL}roles/{self.cargo.id}/").status_code, 409)
        self.assertEqual(self.api_dono.delete(f"{URL}roles/{self.cargo.id}/?confirm=1").status_code, 204)
        self.assertIsNone(Employee.objects.get().role)

    def test_nova_senha_pelo_dono(self):
        dados = self.cadastrar()
        nova = self.api_dono.post(f"{URL}employees/{dados['id']}/reset-password/").data["senha_provisoria"]
        self.assertNotEqual(nova, dados["senha_provisoria"])
        self.assertEqual(self.entrar(nova).status_code, 200)

    def test_cargo_no_me(self):
        dados = self.cadastrar()
        user = Employee.objects.get(pk=dados["id"]).user
        self.assertEqual(self.cliente_api(user).get("/api/v1/auth/me/").data["role_name"], "Vendedor")
        self.assertEqual(self.api_dono.get("/api/v1/auth/me/").data["role_name"], "Dono(a) da loja")
