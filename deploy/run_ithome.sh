#!/usr/bin/env bash
# IT之家每日采集：采集 -> 容器内检查 -> 备份 JSONL。
# 脚本可以放在项目根目录，也可以放在项目的 deploy/ 目录。
set -euo pipefail

# cron 的环境变量较少，显式补上常用命令路径。
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export PATH

# BASH_SOURCE[0] 指向脚本自身；cd + pwd 得到脚本所在目录的绝对路径。
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# 如果脚本在 deploy/ 下，项目根目录是上一级；否则脚本所在目录就是项目根目录。
if [ "$(basename "$SCRIPT_DIR")" = "deploy" ]; then
    PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
else
    PROJECT_DIR="$SCRIPT_DIR"
fi

# ${VAR:?提示}：IMAGE 未设置时立即退出，避免误跑旧镜像。
: "${IMAGE:?请设置 IMAGE，例如 scrapy-lab:YYYYMMDD}"

DATA_DIR="$PROJECT_DIR/data"
BACKUP_DIR="$PROJECT_DIR/backups/ithome"
LOG_DIR="$PROJECT_DIR/logs"

# cron 在 00:10 运行时采集北京时间的前一天。
DATE="$(TZ=Asia/Shanghai date -d 'yesterday' +%F)"
LOG="$LOG_DIR/ithome_$DATE.log"

mkdir -p "$DATA_DIR" "$BACKUP_DIR" "$LOG_DIR"

# exec 重定向：后续 stdout/stderr 都追加到当天日志。
exec >> "$LOG" 2>&1

# 文件描述符 9 指向锁文件；flock -n 9 非阻塞加锁，拿不到锁就退出。
exec 9> "/tmp/$(basename "$PROJECT_DIR")-ithome.lock"
if ! flock -n 9; then
    echo "任务已在运行，跳过：$(date '+%F %T')"
    exit 1
fi

echo "===== 开始：$DATE $(date '+%F %T') ====="

# 1. 采集。--user 让容器写出的文件归属宿主机当前用户。
docker run --rm \
    -v "$DATA_DIR:/app/data" \
    --user "$(id -u):$(id -g)" \
    -e HOME=/tmp \
    "$IMAGE" ithome \
    -a date="$DATE"

# 2. 容器内检查。--entrypoint 覆盖镜像默认的 scrapy crawl。
docker run --rm \
    -v "$DATA_DIR:/app/data" \
    --user "$(id -u):$(id -g)" \
    -e HOME=/tmp \
    --entrypoint python \
    "$IMAGE" \
    scripts/check_ithome.py \
    --date "$DATE" \
    --data-dir /app/data \
    --min-items 50

# 3. 只有检查通过才备份；gzip -c 不删除原 JSONL。
gzip -c "$DATA_DIR/ithome_$DATE.jsonl" \
    > "$BACKUP_DIR/ithome_$DATE.jsonl.gz"

# 4. 删除 10 天前的备份；-mtime +10 表示修改时间超过 10 个 24 小时。
find "$BACKUP_DIR" -name '*.jsonl.gz' -mtime +10 -delete

echo "===== 完成：$DATE $(date '+%F %T') ====="
