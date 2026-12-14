"""Planilhas CSV para o Excel brasileiro, com proteção contra "CSV injection".

- separador ";", vírgula decimal e UTF-8 com BOM (sem o BOM o Excel mostra os acentos errados);
- texto digitado por terceiros que comece com = + - @ seria executado como FÓRMULA ao abrir a
  planilha: ganha um apóstrofo na frente e vira texto comum.
"""

import csv
import io
from decimal import Decimal

PERIGOSOS = ("=", "+", "-", "@", "\t", "\r")


def celula_texto(valor):
    texto = "" if valor is None else str(valor)
    return "'" + texto if texto.startswith(PERIGOSOS) else texto


def celula_dinheiro(valor):
    return f"{Decimal(valor):.2f}".replace(".", ",")


def planilha_csv(cabecalho, linhas):
    saida = io.StringIO()
    saida.write("﻿")
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(cabecalho)
    escritor.writerows(linhas)
    return saida.getvalue()
