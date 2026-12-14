#!/bin/sh
# Backup do banco de TODAS as lojas (todos os schemas), para rodar no servidor pelo cron.
#
#   ./scripts/backup.sh                       # guarda em /root/backups e mantém 14 dias
#   BACKUP_DIR=/mnt/volume BACKUP_DIAS=30 ./scripts/backup.sh
#
# Formato "custom" do pg_dump (-Fc): compactado e restaurável com pg_restore (veja docs/deploy.md).
# IMPORTANTE: um backup que fica só no próprio servidor some junto com ele. Copie para fora
# (ex.: Spaces da Digital Ocean com rclone) - instruções em docs/deploy.md.
set -eu

PROJETO=$(cd "$(dirname "$0")/.." && pwd)
BACKUP_DIR=${BACKUP_DIR:-/root/backups}
BACKUP_DIAS=${BACKUP_DIAS:-14}
ARQUIVO="$BACKUP_DIR/saas-$(date +%Y-%m-%d_%H%M).dump"

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"  # o backup tem dados pessoais: só o root lê
cd "$PROJETO"

# As variáveis POSTGRES_* são lidas DENTRO do container (não aparecem na lista de processos)
docker compose -f docker-compose.prod.yml exec -T db \
    sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$ARQUIVO.parcial"

# Só considera o backup válido se o arquivo não estiver vazio e o pg_restore conseguir lê-lo
if [ ! -s "$ARQUIVO.parcial" ] || ! docker compose -f docker-compose.prod.yml exec -T db pg_restore -l < "$ARQUIVO.parcial" > /dev/null; then
    rm -f "$ARQUIVO.parcial"
    echo "[backup] ERRO: o backup falhou ou está corrompido." >&2
    exit 1
fi
mv "$ARQUIVO.parcial" "$ARQUIVO"
chmod 600 "$ARQUIVO"

# Fotos dos produtos (volume media_data). Se as fotos estiverem no Spaces, a pasta fica vazia.
FOTOS="$BACKUP_DIR/fotos-$(date +%Y-%m-%d_%H%M).tar.gz"
docker compose -f docker-compose.prod.yml exec -T backend tar czf - -C /app/media . > "$FOTOS"
chmod 600 "$FOTOS"

# Apaga backups locais mais antigos que BACKUP_DIAS
find "$BACKUP_DIR" \( -name 'saas-*.dump' -o -name 'fotos-*.tar.gz' \) -type f -mtime +"$BACKUP_DIAS" -delete

echo "[backup] OK: $ARQUIVO ($(du -h "$ARQUIVO" | cut -f1)) e $FOTOS ($(du -h "$FOTOS" | cut -f1))"
