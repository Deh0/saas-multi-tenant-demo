"""Armazenamento de arquivos em objeto (S3 / Spaces da Digital Ocean), separado por loja.

O django-tenants já separa os arquivos por loja no disco (TenantFileSystemStorage). Para o
Spaces, usamos o S3Storage do django-storages com o schema da loja como prefixo do caminho:
"loja_x/produtos/abc.webp". Ativado em production.py quando MEDIA_BUCKET está no .env.
"""

from django.db import connection
from storages.backends.s3 import S3Storage


class TenantS3Storage(S3Storage):
    default_acl = "public-read"  # fotos de produto são públicas (aparecem na vitrine)
    file_overwrite = False

    def _normalize_name(self, name):
        return super()._normalize_name(f"{connection.schema_name}/{name}")
