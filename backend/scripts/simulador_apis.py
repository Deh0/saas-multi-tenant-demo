"""SIMULADOR das APIs do Mercado Pago, Focus NFe e Melhor Envio, para testes LOCAIS.

Permite testar todo o fluxo (frete, Pix, NF-e, etiqueta) sem credenciais e sem custo.
NÃO valida nada de verdade: só devolve respostas no formato esperado.

Como usar (em um terminal separado, dentro de backend/):
    python scripts/simulador_apis.py

E suba o Django com estas variáveis (ex.: no arquivo backend/.env):
    MERCADOPAGO_API_URL=http://localhost:9999
    FOCUS_API_URL=http://localhost:9999
    MELHORENVIO_API_URL=http://localhost:9999

Comportamento:
- Frete: sempre 3 opções (Jadlog, PAC e SEDEX).
- Cartão: o formulário do Mercado Pago (Brick) precisa das credenciais de teste reais;
  com o simulador, use o Pix.
- Pix: fica "pendente" e é aprovado na 2ª consulta (a tela consulta a cada 5 segundos).
- Simula a API de Orders do Mercado Pago (/v1/orders), a mesma que o projeto usa.
- NF-e: fica "processando" ao emitir e "autorizada" ao clicar em Atualizar.
"""

import base64
import json
import struct
import zlib
from http.server import BaseHTTPRequestHandler, HTTPServer


def png_qr():  # um PNG 21x21 quadriculado só para aparecer algo na tela
    w = h = 21
    raw = b"".join(b"\x00" + bytes(0 if (x // 3 + y // 3) % 2 else 255 for x in range(w)) for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    return base64.b64encode(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    ).decode()


ESTADO = {"pagamentos": {}, "consultas": {}, "notas": {}}
LOG = []


class H(BaseHTTPRequestHandler):
    def _send(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def log_message(self, *a):
        pass

    def do_POST(self):
        corpo = self._body()
        p = self.path.split("?")[0]
        LOG.append((self.command, self.path, corpo))
        if p == "/v1/orders":  # API de Orders do Mercado Pago
            oid = f"ORDSIM{1000 + len(ESTADO['pagamentos'])}"
            pagamento = corpo["transactions"]["payments"][0]
            metodo = dict(pagamento["payment_method"])
            pix = metodo.get("id") == "pix"
            status, detalhe = ("action_required", "waiting_transfer") if pix else ("processed", "accredited")
            if pix:
                metodo.update(
                    qr_code="00020126580014br.gov.bcb.pix0136pix-falso-de-teste5204000053039865802BR",
                    qr_code_base64=png_qr(),
                )
            dados = {
                "id": oid,
                "status": status,
                "status_detail": detalhe,
                "external_reference": corpo.get("external_reference"),
                "total_amount": corpo.get("total_amount"),
                "transactions": {
                    "payments": [
                        {"id": f"PAY{oid}", "status": status, "status_detail": detalhe, "payment_method": metodo}
                    ]
                },
            }
            ESTADO["pagamentos"][oid] = dados
            return self._send(201, dados)
        if p == "/v2/nfe":
            ref = self.path.split("ref=")[1]
            ESTADO["notas"][ref] = corpo
            return self._send(202, {"status": "processando_autorizacao", "ref": ref})
        if p.endswith("/shipment/calculate"):
            return self._send(
                200,
                [
                    {"id": 1, "name": "PAC", "price": "24.90", "delivery_time": 8, "company": {"name": "Correios"}},
                    {"id": 2, "name": "SEDEX", "price": "44.70", "delivery_time": 3, "company": {"name": "Correios"}},
                    {"id": 3, "name": ".Package", "price": "21.30", "delivery_time": 6, "company": {"name": "Jadlog"}},
                ],
            )
        if p.endswith("/me/cart"):
            return self._send(201, {"id": "etq-fake-001"})
        if p.endswith("/shipment/checkout") or p.endswith("/shipment/generate"):
            return self._send(200, {"ok": True})
        if p.endswith("/shipment/print"):
            return self._send(200, {"url": "http://localhost:9999/etiqueta.pdf"})
        if p.endswith("/shipment/tracking"):
            return self._send(200, {"etq-fake-001": {"tracking": "BR123456789BR", "status": "posted"}})
        self._send(404, {"message": "rota falsa inexistente " + p})

    def do_GET(self):
        p = self.path.split("?")[0]
        LOG.append((self.command, self.path, None))
        if p.startswith("/v1/orders/"):
            oid = p.rsplit("/", 1)[1]
            dados = json.loads(json.dumps(ESTADO["pagamentos"][oid]))
            n = ESTADO["consultas"][oid] = ESTADO["consultas"].get(oid, 0) + 1
            if n >= 2:  # o Pix "cai" na 2ª consulta
                dados.update(status="processed", status_detail="accredited")
                dados["transactions"]["payments"][0].update(status="processed", status_detail="accredited")
            return self._send(200, dados)
        if p.startswith("/v2/nfe/"):
            return self._send(
                200,
                {
                    "status": "autorizado",
                    "numero": "1",
                    "serie": "1",
                    "chave_nfe": "NFe33261212345678000190550010000000011000000011",
                    "caminho_danfe": "/arquivos/danfe-falsa.pdf",
                    "caminho_xml_nota_fiscal": "/arquivos/nota.xml",
                    "protocolo": "1",
                },
            )
        if p == "/log":
            return self._send(200, LOG)
        self._send(404, {"message": "rota falsa inexistente"})


if __name__ == "__main__":
    print("Simulador das APIs rodando em http://localhost:9999 (Ctrl+C para parar)")
    HTTPServer(("127.0.0.1", 9999), H).serve_forever()
