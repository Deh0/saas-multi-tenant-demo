"""Upload de fotos de produto: só imagens de verdade, sem metadados, separadas por loja."""

import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from apps.modules.catalog.models import Product, ProductImage
from apps.shared.core.testing import LojaTestCase

PASTA = tempfile.mkdtemp(prefix="media-teste-")


def imagem(formato="JPEG", tamanho=(800, 600), exif=None):
    saida = io.BytesIO()
    extra = {"exif": exif} if exif else {}
    Image.new("RGB", tamanho, (200, 80, 40)).save(saida, format=formato, **extra)
    return saida.getvalue()


# O default_storage do Django é criado uma vez só (e o TenantFileSystemStorage guarda a pasta em
# cache). Para o teste NÃO gravar na pasta media/ real do projeto, trocamos o storage do módulo
# de upload por uma instância nova, apontando para uma pasta temporária.
@override_settings(MEDIA_ROOT=PASTA)
class UploadDeImagemTests(LojaTestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(PASTA, ignore_errors=True)

    def setUp(self):
        super().setUp()
        from unittest import mock

        from django_tenants.files.storage import TenantFileSystemStorage

        self.storage = TenantFileSystemStorage(location=f"{PASTA}/{self.tenant.schema_name}")
        troca = mock.patch("apps.shared.core.uploads.default_storage", self.storage)
        troca.start()
        self.addCleanup(troca.stop)
        self.produto = Product.objects.create(name="Caneca", sku="C", slug="caneca", price=30)
        self.url = f"/api/v1/catalog/products/{self.produto.slug}/upload-image/"

    def arquivo_salvo(self):
        nome = ProductImage.objects.get().image_url.split(f"/{self.tenant.schema_name}/", 1)[1]
        caminho = self.storage.path(nome)
        self.assertTrue(caminho.startswith(PASTA))  # gravou na pasta do teste, não na real
        return caminho

    def enviar(self, conteudo, nome="foto.jpg", user=None):
        arquivo = SimpleUploadedFile(nome, conteudo, content_type="image/jpeg")
        return self.cliente_api(user or self.dono).post(self.url, {"image": arquivo}, format="multipart")

    def test_jpeg_vira_webp_na_pasta_da_loja_e_primeira_e_principal(self):
        resposta = self.enviar(imagem())
        self.assertEqual(resposta.status_code, 201, resposta.data)
        url = resposta.data["image_url"]
        self.assertTrue(url.endswith(".webp"))
        self.assertIn(f"/{self.tenant.schema_name}/produtos/", url)  # separado por loja
        self.assertTrue(resposta.data["is_primary"])
        self.assertFalse(self.enviar(imagem()).data["is_primary"])  # a segunda não troca a principal

    def test_remove_exif_com_localizacao(self):
        exif = Image.Exif()
        exif[0x8825] = {2: (25, 25, 0)}  # GPSInfo: latitude
        exif[0x010F] = "MarcaDoCelular"
        self.assertEqual(self.enviar(imagem(exif=exif.tobytes())).status_code, 201)
        with Image.open(self.arquivo_salvo()) as salva:
            self.assertEqual(dict(salva.getexif()), {})

    def test_arquivos_que_nao_sao_imagem_sao_recusados(self):
        for conteudo, nome in [
            (b"MZ\x90\x00 executavel", "virus.jpg"),
            (b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', "logo.svg"),
            (b"<html><script>alert(1)</script></html>", "pagina.png"),
        ]:
            resposta = self.enviar(conteudo, nome)
            self.assertEqual(resposta.status_code, 400, nome)
        self.assertFalse(ProductImage.objects.exists())

    def test_bomba_de_pixels_e_recusada(self):
        self.assertEqual(self.enviar(imagem(formato="PNG", tamanho=(8000, 8000))).status_code, 400)

    def test_imagem_grande_e_reduzida(self):
        self.enviar(imagem(tamanho=(4000, 3000)))
        with Image.open(self.arquivo_salvo()) as salva:
            self.assertEqual(max(salva.size), 2000)

    def test_so_a_equipe(self):
        self.assertEqual(self.enviar(imagem(), user=self.cliente).status_code, 403)

    def test_principal_unica_e_excluir_apaga_o_arquivo(self):
        primeira = self.enviar(imagem()).data
        segunda = self.enviar(imagem()).data
        api = self.cliente_api(self.dono)
        r = api.patch(f"/api/v1/catalog/images/{segunda['id']}/", {"is_primary": True}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(
            list(ProductImage.objects.filter(is_primary=True).values_list("id", flat=True)), [segunda["id"]]
        )

        nome = segunda["image_url"].split(f"/{self.tenant.schema_name}/", 1)[1]
        self.assertTrue(self.storage.exists(nome))
        self.assertEqual(api.delete(f"/api/v1/catalog/images/{segunda['id']}/").status_code, 204)
        self.assertFalse(self.storage.exists(nome))
        self.assertTrue(ProductImage.objects.filter(pk=primeira["id"]).exists())

    def test_logo_da_loja(self):
        from unittest import mock

        arquivo = SimpleUploadedFile("logo.png", imagem("PNG", (300, 300)), content_type="image/png")
        with mock.patch("apps.shared.core.uploads.default_storage", self.storage):
            resposta = self.cliente_api(self.dono).post("/api/v1/store/logo/", {"image": arquivo}, format="multipart")
        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertIn(f"/{self.tenant.schema_name}/loja/", resposta.data["logo_url"])
        lixo = SimpleUploadedFile("x.png", b"nao sou imagem", content_type="image/png")
        self.assertEqual(
            self.cliente_api(self.dono).post("/api/v1/store/logo/", {"image": lixo}, format="multipart").status_code,
            400,
        )
