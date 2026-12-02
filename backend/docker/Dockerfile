# Imagem do backend Django para DESENVOLVIMENTO.
# O build é feito a partir da pasta backend/ (veja o docker-compose-backend.yml).
FROM python:3.11-slim

# Não gera arquivos .pyc e mostra os logs na hora (sem buffer)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Copiamos só os requirements primeiro: assim o Docker reaproveita a camada de
# instalação enquanto as dependências não mudarem, e o build fica bem mais rápido.
COPY requirements/ requirements/
RUN pip install -r requirements/base.txt -r requirements/development.txt

COPY . .

EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
