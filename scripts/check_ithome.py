#!/usr/bin/env python3
"""只读检查 IT之家按日 JSONL 数据。"""

import argparse
import json
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = BASE_DIR / "data"
REQUIRED_FIELDS = ("url", "title", "publish_time", "content")


def parse_args():
    """解析命令行参数。"""
    parser = argparse.ArgumentParser(description="只读检查 IT之家 JSONL 数据")
    parser.add_argument(
        "--data-dir",
        default=str(DEFAULT_DATA_DIR),
        help=f"数据目录，默认：{DEFAULT_DATA_DIR}",
    )
    parser.add_argument(
        "--date",
        default=(date.today() - timedelta(days=1)).isoformat(),
        help="目标日期，格式 YYYY-MM-DD，默认昨天",
    )
    parser.add_argument(
        "--min-items",
        type=int,
        default=1,
        help="最少条数，低于该值视为异常，默认 1",
    )
    return parser.parse_args()


def load_items(path: Path):
    """读取 JSONL，返回合法 Item 和非法行。"""
    items = []
    bad_lines = []

    with path.open(encoding="utf-8") as file:
        for line_no, line in enumerate(file, 1):
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                bad_lines.append((line_no, str(exc)))
                continue

            if isinstance(item, dict):
                items.append(item)
            else:
                bad_lines.append((line_no, "not a JSON object"))

    return items, bad_lines


def main():
    """执行检查并返回退出码。"""
    args = parse_args()
    data_dir = Path(args.data_dir)
    file_path = data_dir / f"ithome_{args.date}.jsonl"

    issues = []
    warnings = []

    print("== IT之家数据检查 ==")
    print("文件:", file_path)
    print("日期:", args.date)

    if not file_path.exists():
        print("结果: 文件不存在")
        return 1

    if file_path.stat().st_size == 0:
        print("结果: 文件为空")
        return 1

    items, bad_lines = load_items(file_path)
    print("条数:", len(items))
    print("非法 JSON 行:", len(bad_lines))

    if bad_lines:
        issues.append(f"非法 JSON 行：{len(bad_lines)}")
        for line_no, error in bad_lines[:5]:
            print("  行", line_no, error)

    min_items = max(args.min_items, 1)
    if len(items) < min_items:
        issues.append(f"条数低于阈值：{len(items)} < {min_items}")

    urls = [str(item.get("url", "")).strip() for item in items]
    duplicate_urls = [
        url for url, count in Counter(urls).items() if url and count > 1
    ]

    print("重复 URL:", len(duplicate_urls))
    for url in duplicate_urls[:5]:
        print("  ", url)

    if duplicate_urls:
        warnings.append(f"重复 URL：{len(duplicate_urls)}")

    for field in REQUIRED_FIELDS:
        missing = sum(
            1 for item in items if not str(item.get(field, "")).strip()
        )
        print(f"{field} 为空:", missing)
        if missing:
            warnings.append(f"{field} 为空：{missing}")

    print("\n== 结果 ==")
    if issues:
        for issue in issues:
            print("-", issue)
        print("检查失败")
        return 1

    if warnings:
        for warning in warnings:
            print("-", warning)
        print("检查通过，但有警告")
        return 0

    print("检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
