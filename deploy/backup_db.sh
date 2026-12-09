#!/usr/bin/env bash
# SQLite 备份：调用项目内的 backup_db.py，默认保留最近 5 份。
set -euo pipefail

PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export PATH

# 同时支持脚本放在项目根目录或 deploy/ 目录。
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$(basename "$SCRIPT_DIR")" = "deploy" ]; then
    PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
else
    PROJECT_DIR="$SCRIPT_DIR"
fi

# IMAGE 必须显式传入，避免误用旧镜像。
: "${IMAGE:?请设置 IMAGE，例如 scrapy-lab:YYYYMMDD}"

DATA_DIR="$PROJECT_DIR/data"
BACKUP_DIR="$PROJECT_DIR/backups"
KEEP="${KEEP:-5}"

mkdir -p "$DATA_DIR" "$BACKUP_DIR"

# 把宿主机 data/ 和 backups/ 分别挂载到容器内，备份文件不会写进容器层。
# "$@" 允许调用方继续追加参数，例如 --label after_manual_full。
docker run --rm \
    -v "$DATA_DIR:/app/data" \
    -v "$BACKUP_DIR:/app/backups" \
    --user "$(id -u):$(id -g)" \
    -e HOME=/tmp \
    --entrypoint python \
    "$IMAGE" \
    scripts/backup_db.py \
    --db /app/data/scrapy_lab.db \
    --backup-dir /app/backups \
    --keep "$KEEP" \
    "$@"
