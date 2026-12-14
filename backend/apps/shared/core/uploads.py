"""Upload seguro de imagens (fotos de produto, logo).

Por que não guardar o arquivo do jeito que veio?
1. A extensão mente: "foto.jpg" pode ser um executável ou um HTML com script. Abrimos o
   arquivo com o Pillow: se não for uma imagem de verdade, é recusado.
2. Fotos de celular carregam metadados EXIF, às vezes com a LOCALIZAÇÃO GPS de quem fotografou
   (a casa do lojista, por exemplo). Regravar a imagem descarta esses metadados.
3. Arquivos "poliglotas" (imagem válida + script escondido) deixam de existir na regravação.
4. "Bomba de descompressão": um PNG pequeno que vira 50.000 x 50.000 pixels na memória.
   Limitamos os pixels antes de decodificar.

O resultado é sempre WebP (leve, aceito por todos os navegadores atuais), com nome aleatório,
dentro da pasta da loja (o storage separa por schema).
"""

import io
import uuid

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image, ImageOps, UnidentifiedImageError

TAMANHO_MAXIMO = 8 * 1024 * 1024  # 8 MB no envio
PIXELS_MAXIMOS = 40_000_000  # ~ 6300 x 6300: acima disso é suspeito para foto de produto
LADO_MAXIMO = 2000  # a imagem salva tem no máximo 2000 px no lado maior
FORMATOS_ACEITOS = {"JPEG", "PNG", "WEBP", "GIF", "MPO"}  # MPO = JPEG de alguns celulares


class ImagemInvalida(Exception):
    pass


def salvar_imagem(arquivo, pasta="produtos"):
    """Valida, limpa e grava a imagem. Retorna o caminho relativo no storage."""
    if arquivo is None:
        raise ImagemInvalida("Envie uma imagem.")
    if arquivo.size > TAMANHO_MAXIMO:
        raise ImagemInvalida("A imagem passa de 8 MB. Reduza o tamanho e tente de novo.")
    try:
        with Image.open(arquivo) as conferir:
            formato = conferir.format
            largura, altura = conferir.size
            if formato not in FORMATOS_ACEITOS:
                raise ImagemInvalida("Formato não aceito. Use JPG, PNG, WebP ou GIF.")
            if largura * altura > PIXELS_MAXIMOS:
                raise ImagemInvalida("Imagem grande demais (em pixels).")
            conferir.verify()  # detecta arquivo truncado/corrompido
        arquivo.seek(0)
        with Image.open(arquivo) as imagem:
            imagem = ImageOps.exif_transpose(imagem)  # respeita a rotação da câmera antes de descartar o EXIF
            imagem.thumbnail((LADO_MAXIMO, LADO_MAXIMO))
            imagem = imagem.convert("RGBA" if imagem.mode in ("RGBA", "LA", "P") else "RGB")
            saida = io.BytesIO()
            # Sem passar exif=...: a imagem nova sai SEM os metadados da original
            imagem.save(saida, format="WEBP", quality=85, method=4)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as erro:
        raise ImagemInvalida("O arquivo não é uma imagem válida.") from erro
    nome = f"{pasta}/{uuid.uuid4().hex}.webp"
    return default_storage.save(nome, ContentFile(saida.getvalue()))


def url_publica(caminho, request=None):
    url = default_storage.url(caminho)
    return request.build_absolute_uri(url) if request is not None and url.startswith("/") else url


def apagar_arquivo(url):
    """Apaga do storage o arquivo de uma URL gerada por salvar_imagem (links externos são ignorados)."""
    import re

    from django.db import connection

    achado = re.search(rf"/{re.escape(connection.schema_name)}/((?:produtos|loja)/[0-9a-f]{{32}}\.webp)$", url or "")
    if achado and default_storage.exists(achado.group(1)):
        default_storage.delete(achado.group(1))
