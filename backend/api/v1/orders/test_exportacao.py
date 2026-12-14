import csv
import io

from apps.modules.orders.models import Order
from apps.shared.core.testing import LojaTestCase
from apps.shared.users.models import AuditLog

URL = "/api/v1/orders/export/"


class ExportacaoCsvTests(LojaTestCase):
    def linhas(self, resposta):
        texto = resposta.content.decode("utf-8")
        self.assertTrue(texto.startswith("﻿"))  # BOM para o Excel
        return list(csv.reader(io.StringIO(texto.lstrip("﻿")), delimiter=";"))

    def test_planilha_no_formato_brasileiro(self):
        Order.objects.create(user=self.cliente, subtotal_price=60, freight_value="22.50", total_price="82.50")

        resposta = self.cliente_api(self.dono).get(URL)

        self.assertEqual(resposta.status_code, 200)
        self.assertIn("attachment", resposta["Content-Disposition"])
        cabecalho, linha = self.linhas(resposta)
        self.assertEqual(linha[cabecalho.index("Total (R$)")], "82,50")
        self.assertEqual(linha[cabecalho.index("CPF")], "11144477735")
        self.assertTrue(AuditLog.objects.filter(action=AuditLog.DADOS_EXPORTADOS, user=self.dono).exists())

    def test_nome_com_formula_vira_texto(self):
        self.cliente.name = '=HYPERLINK("http://golpe")'
        self.cliente.save()
        Order.objects.create(user=self.cliente, subtotal_price=10, total_price=10)

        cabecalho, linha = self.linhas(self.cliente_api(self.dono).get(URL))

        self.assertTrue(linha[cabecalho.index("Cliente")].startswith("'="))

    def test_filtro_por_data_e_so_equipe(self):
        Order.objects.create(user=self.cliente, subtotal_price=10, total_price=10)
        self.assertEqual(len(self.linhas(self.cliente_api(self.dono).get(URL + "?start=2000-01-01&end=2000-01-31"))), 1)
        self.assertEqual(self.cliente_api(self.cliente).get(URL).status_code, 403)
