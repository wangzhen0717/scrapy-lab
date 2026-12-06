#!/usr/bin/env python3
"""SQLite 数据库备份工具。

设计说明：
1. 使用 SQLite 官方 backup API，而不是直接复制文件。
   原因：数据库写入过程中直接 cp 可能得到不一致的快照。
   备选：sqlite3 .backup 命令行、VACUUM INTO、cp。
   其中 cp 最简单但不适合有并发写入的场景。

2. 源数据库使用只读连接（mode=ro）。
   原因：备份工具不应该修改源数据库，只读连接可以避免误写。

3. 手动触发，而不是每次爬虫自动备份。
   原因：日常 upsert 不需要每次备份，自动备份会产生大量文件。
   备选：在 Spider.open_spider 中自动备份。
   如果以后做定时任务，可以再改成自动备份 + 保留策略。

4. 默认保留最近 5 份备份。
   原因：个人项目保留几次重大操作前的快照即可，磁盘占用可控。
   备选：按天数保留、永久保留、完全不清理。
   可以用 --keep 调整，0 表示不自动清理。

5. 备份后执行 integrity_check。
   原因：确认备份文件可读、结构完整。
   备选：quick_check 更快，但检查不如 integrity_check 彻底；
   完全不检查速度最快，但无法确认备份是否可用。

6. 使用时间戳 + 可选 label 命名。
   原因：避免覆盖旧备份，便于回溯。
   备选：固定 latest.db、内容 hash 命名。
"""

import argparse
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DB = BASE_DIR / "data" / "scrapy_lab.db"
DEFAULT_BACKUP_DIR = BASE_DIR / "data" / "backups"
DEFAULT_KEEP = 5


def parse_args():
    """解析备份命令行参数。"""
    parser = argparse.ArgumentParser(description="SQLite 数据库备份工具")
    parser.add_argument(
        "--db",
        default=str(DEFAULT_DB),
        help=f"源数据库路径，默认：{DEFAULT_DB}",
    )
    parser.add_argument(
        "--backup-dir",
        default=str(DEFAULT_BACKUP_DIR),
        help=f"备份目录，默认：{DEFAULT_BACKUP_DIR}",
    )
    parser.add_argument(
        "--label",
        default="",
        help="备份标签，例如 before_full_variants",
    )
    parser.add_argument(
        "--keep",
        type=int,
        default=DEFAULT_KEEP,
        help=f"保留最近 N 份备份，0 表示不自动清理，默认：{DEFAULT_KEEP}",
    )
    return parser.parse_args()


def connect_readonly(db_path: Path):
    """以只读模式连接 SQLite 数据库。"""
    # 只读连接：备份过程不修改源库，也避免误操作
    uri = f"file:{quote(str(db_path.resolve()))}?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=5)


def sanitize_label(label: str) -> str:
    """把标签清理成只包含字母、数字、下划线和短横线的安全片段。"""
    return re.sub(r"[^0-9A-Za-z_-]+", "_", label).strip("_")


def build_backup_path(db_path: Path, backup_dir: Path, label: str) -> Path:
    """生成带时间戳和可选标签的备份文件路径。"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    parts = [db_path.stem, timestamp]
    if label:
        parts.append(label)
    base = backup_dir / ("_".join(parts) + ".db")
    candidate = base
    index = 1
    while candidate.exists():
        candidate = backup_dir / (f"{base.stem}_{index}.db")
        index += 1
    return candidate


def table_counts(conn) -> dict:
    """统计数据库中商品表和变体表的行数。"""
    tables = {
        row[0]
        for row in conn.execute(
            "select name from sqlite_master where type = 'table'"
        )
    }
    counts = {}
    for table in ("scrapingcourse_products", "scrapingcourse_variants"):
        if table in tables:
            counts[table] = conn.execute(
                f'select count(*) from "{table}"'
            ).fetchone()[0]
    return counts


def cleanup_old_backups(backup_dir: Path, prefix: str, keep: int):
    """按保留数量删除最旧的备份文件。"""
    if keep <= 0:
        return []
    backups = sorted(
        backup_dir.glob(f"{prefix}_*.db"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    to_delete = backups[keep:]
    for path in to_delete:
        path.unlink()
    return to_delete


def main():
    """执行数据库备份、完整性检查和保留策略。"""
    args = parse_args()

    if args.keep < 0:
        print("--keep 不能是负数")
        return 2

    db_path = Path(args.db)
    backup_dir = Path(args.backup_dir)

    if not db_path.exists():
        print(f"源数据库不存在：{db_path}")
        return 1

    backup_dir.mkdir(parents=True, exist_ok=True)
    label = sanitize_label(args.label)
    backup_path = build_backup_path(db_path, backup_dir, label)

    # 使用 backup API 而不是 cp：
    # cp 在数据库写入时可能复制到不一致状态。
    source = connect_readonly(db_path)
    source_counts = table_counts(source)
    destination = sqlite3.connect(backup_path)

    try:
        source.backup(destination)
    except sqlite3.Error as exc:
        print(f"备份失败：{exc}")
        backup_path.unlink(missing_ok=True)
        return 1
    finally:
        destination.close()
        source.close()

    # integrity_check 比 quick_check 更彻底；备份文件不大时优先使用
    check_conn = connect_readonly(backup_path)
    try:
        integrity = check_conn.execute("pragma integrity_check").fetchone()[0]
        backup_counts = table_counts(check_conn)
    finally:
        check_conn.close()

    print("源数据库:", db_path.resolve())
    print("备份文件:", backup_path.resolve())
    print("integrity_check:", integrity)
    for table, count in source_counts.items():
        print(f"源库 {table}: {count}")
    for table, count in backup_counts.items():
        print(f"备份 {table}: {count}")

    if integrity != "ok":
        print("备份完整性检查失败，保留文件供排查")
        return 1

    deleted = cleanup_old_backups(backup_dir, db_path.stem, args.keep)
    if args.keep == 0:
        print("保留策略: 不自动清理")
    else:
        print(f"保留策略: 最近 {args.keep} 份")
    for path in deleted:
        print("已删除旧备份:", path)

    return 0


if __name__ == "__main__":
    sys.exit(main())
