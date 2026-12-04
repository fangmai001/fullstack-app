#!/usr/bin/env bash
# 每週把 ~/backups/ 同步到 R2 備份 bucket（預設 fullstack-app-backup）。
# 使用 .env 中的 R2 金鑰，金鑰需有備份 bucket 的寫入權限。
set -euo pipefail

cd "$(dirname "$0")/.."
BACKUP_DIR="${BACKUP_DIR:-$HOME/backups}"

env_get() {
  grep -E "^$1=" .env | tail -1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//' -e "s/^'//" -e "s/'$//"
}

account="$(env_get R2_ACCOUNT_ID)"
bucket="$(env_get R2_BACKUP_BUCKET)"
bucket="${bucket:-fullstack-app-backup}"

docker run --rm \
  -e AWS_ACCESS_KEY_ID="$(env_get R2_ACCESS_KEY_ID)" \
  -e AWS_SECRET_ACCESS_KEY="$(env_get R2_SECRET_ACCESS_KEY)" \
  -e AWS_DEFAULT_REGION=auto \
  -e AWS_REQUEST_CHECKSUM_CALCULATION=when_required \
  -e AWS_RESPONSE_CHECKSUM_VALIDATION=when_required \
  -v "$BACKUP_DIR":/backups:ro \
  amazon/aws-cli s3 sync /backups "s3://$bucket/db/" \
    --exclude '*' --include 'db-*.dump' \
    --endpoint-url "https://$account.r2.cloudflarestorage.com"

echo "$(date '+%F %T') 已同步到 s3://$bucket/db/"
