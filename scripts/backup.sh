#!/usr/bin/env bash
# 每日資料庫備份：pg_dump -Fc 存到 ~/backups/，保留 14 天。
set -euo pipefail

cd "$(dirname "$0")/.."
BACKUP_DIR="${BACKUP_DIR:-$HOME/backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"
mkdir -p "$BACKUP_DIR"

out="$BACKUP_DIR/db-$(date +%Y%m%d-%H%M%S).dump"
# 帳密取自 db 容器內的環境變數，不在主機上展開 .env
docker compose -f compose.yaml exec -T db \
  sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$out.tmp"
mv "$out.tmp" "$out"

find "$BACKUP_DIR" -name 'db-*.dump' -mtime +"$((KEEP_DAYS - 1))" -delete
echo "$(date '+%F %T') 備份完成：$out ($(du -h "$out" | cut -f1))"
