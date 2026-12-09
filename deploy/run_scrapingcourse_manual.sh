#!/usr/bin/env bash
# ScrapingCourse 手动全量采集：全量详情 -> 容器内检查 -> 备份 SQLite。
# 这是手动任务，不默认加入 cron，避免频繁全量采集。
set -euo pipefail

PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export PATH

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$(basename "$SCRIPT_DIR")" = "deploy" ]; then
    PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
else
    PROJECT_DIR="$SCRIPT_DIR"
fi

# IMAGE 必须显式传入，避免误用旧镜像。
: "${IMAGE:?请设置 IMAGE，例如 scrapy-lab:YYYYMMDD}"
# 子脚本 backup_db.sh 也需要读取 IMAGE。
export IMAGE

DATA_DIR="$PROJECT_DIR/data"
LOG_DIR="$PROJECT_DIR/logs"
LOG="$LOG_DIR/scrapingcourse_manual_$(date '+%F_%H%M%S').log"

mkdir -p "$DATA_DIR" "$LOG_DIR"

# 同一次手动全量只允许一个进程运行。
exec 9> "/tmp/$(basename "$PROJECT_DIR")-scrapingcourse.lock"
if ! flock -n 9; then
    echo "任务已在运行，跳过：$(date '+%F %T')"
    exit 1
fi

exec >> "$LOG" 2>&1

echo "===== 开始 ScrapingCourse 手动全量：$(date '+%F %T') ====="

# detail=1 表示采集详情页，并继续采集变体；不传 max_pages 表示跑默认全量。
docker run --rm \
    -v "$DATA_DIR:/app/data" \
    --user "$(id -u):$(id -g)" \
    -e HOME=/tmp \
    "$IMAGE" scrapingcourse \
    -a detail=1

# 只读检查 SQLite 商品、变体和价格历史。
docker run --rm \
    -v "$DATA_DIR:/app/data" \
    --user "$(id -u):$(id -g)" \
    -e HOME=/tmp \
    --entrypoint python \
    "$IMAGE" \
    scripts/check_scrapingcourse.py \
    --db /app/data/scrapy_lab.db

# 检查脚本正常退出后备份；label 便于在备份文件名中识别本次操作。
"$SCRIPT_DIR/backup_db.sh" \
    --label after_manual_full

echo "===== 完成 ScrapingCourse 手动全量：$(date '+%F %T') ====="
