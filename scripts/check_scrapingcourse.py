#!/usr/bin/env python3
"""只读检查 ScrapingCourse 商品与变体数据质量。

设计说明：
1. 使用只读连接，检查脚本不应该修改业务数据。
   备选：读写连接，但存在误写风险。
2. 商品表和变体表分开检查，因为两者字段语义不同。
   商品 attributes 是“可选值数组”，变体 attributes 是“具体值字符串”。
3. 明确区分“严重问题”和“需人工确认”。
   例如某个商品本身没有属性表，不应直接报成数据错误。
4. 默认只打印报告，不生成文件。
   备选：输出 JSON/CSV 报告，适合定时任务和长期追溯。
5. 暂不引入 --strict。
   备选：发现严重问题时返回非 0，适合 CI 或告警。
"""

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path
from urllib.parse import quote

BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DB = BASE_DIR / "data" / "scrapy_lab.db"
DEFAULT_TABLE = "scrapingcourse_products"
IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def parse_args():
    """解析命令行参数。"""
    parser = argparse.ArgumentParser(
        description="只读检查 ScrapingCourse 商品数据质量"
    )
    parser.add_argument(
        "--db",
        default=str(DEFAULT_DB),
        help=f"SQLite 数据库路径，默认：{DEFAULT_DB}",
    )
    parser.add_argument(
        "--table",
        default=DEFAULT_TABLE,
        help=f"商品表名，默认：{DEFAULT_TABLE}",
    )
    return parser.parse_args()


def connect_readonly(db_path: Path):
    """以只读模式连接 SQLite 数据库。"""
    if not db_path.exists():
        print(f"数据库不存在：{db_path}")
        print("请先运行采集，例如：")
        print("  scrapy crawl scrapingcourse -a max_pages=3 -a detail=1")
        sys.exit(1)

    # 只读连接：检查脚本不写数据库，避免误改采集结果
    uri = f"file:{quote(str(db_path.resolve()))}?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=5)


def table_exists(conn, table: str) -> bool:
    """判断指定表是否存在于数据库中。"""
    row = conn.execute(
        "select 1 from sqlite_master where type = 'table' and name = ?",
        (table,),
    ).fetchone()
    return row is not None


def list_tables(conn):
    """列出数据库中的表名。"""
    return [
        row[0]
        for row in conn.execute(
            "select name from sqlite_master where type = 'table' order by name"
        )
    ]


def scalar(conn, sql):
    """执行单值查询。"""
    return conn.execute(sql).fetchone()[0]


def print_rows(rows, empty_text="无"):
    """按行打印查询结果。"""
    rows = list(rows)
    if not rows:
        print(empty_text)
        return
    for row in rows:
        print(row)


def check_variants(conn, products_table, variants_table, issues):
    """检查变体表并追加发现的问题。"""
    vt = f'"{variants_table}"'
    pt = f'"{products_table}"'
    stats = {
        "total": 0,
        "products": 0,
        "empty_attributes": 0,
        "weight_null": 0,
        "dimensions_empty": 0,
        "parent_out_variant_in": 0,
    }

    print("\n== 变体表 ==")
    print("表:", variants_table)

    total = scalar(conn, f"select count(*) from {vt}")
    products = scalar(
        conn, f"select count(distinct product_url) from {vt}"
    )
    stats["total"] = total
    stats["products"] = products
    print("变体总数:", total)
    print("覆盖父商品数:", products)

    counts = [
        row[0]
        for row in conn.execute(
            f"select count(*) from {vt} group by product_url"
        )
    ]
    if counts:
        print(
            "每商品变体数 min / max / avg:",
            (min(counts), max(counts), round(sum(counts) / len(counts), 2)),
        )

    duplicates = conn.execute(
        f"select product_url, variation_id, count(*) c from {vt} "
        "group by product_url, variation_id having c > 1"
    ).fetchall()
    print("重复 (product_url, variation_id):", len(duplicates))
    print_rows(duplicates[:10])
    if duplicates:
        issues.append(f"存在 {len(duplicates)} 个重复变体")

    orphans = conn.execute(
        f"select v.product_url, count(*) from {vt} v "
        f"left join {pt} p on p.detail_url = v.product_url "
        "where p.detail_url is null group by v.product_url"
    ).fetchall()
    print("无法关联到父商品的变体:", len(orphans))
    print_rows(orphans[:10])
    if orphans:
        issues.append(f"存在 {len(orphans)} 个无法关联父商品的变体")

    for field in ["product_url", "variation_id"]:
        count = scalar(
            conn,
            f"select count(*) from {vt} where {field} is null or {field} = ''",
        )
        print(f"{field} 为空:", count)
        if count:
            issues.append(f"变体 {field} 为空：{count} 条")

    print("\n变体字段空值统计:")
    for field in [
        "variant_sku",
        "price",
        "regular_price",
        "is_in_stock",
        "stock_quantity",
        "min_qty",
        "max_qty",
    ]:
        print(f"{field} 为空:", scalar(conn, f"select count(*) from {vt} where {field} is null"))

    price_anomalies = conn.execute(
        f"select product_url, variation_id, price from {vt} "
        "where price is null or price <= 0 or price > 10000"
    ).fetchall()
    print("异常变体价格数量:", len(price_anomalies))
    print_rows(price_anomalies[:10])
    if price_anomalies:
        issues.append(f"存在 {len(price_anomalies)} 条异常变体价格")

    print("\n变体 is_in_stock 分布:")
    print_rows(
        conn.execute(
            f"select is_in_stock, count(*) from {vt} "
            "group by is_in_stock order by is_in_stock"
        )
    )

    qty_anomalies = conn.execute(
        f"select product_url, variation_id, min_qty, max_qty from {vt} "
        "where (min_qty is not null and min_qty <= 0) "
        "or (max_qty is not null and max_qty <= 0) "
        "or (min_qty is not null and max_qty is not null and min_qty > max_qty)"
    ).fetchall()
    print("变体数量限制异常:", len(qty_anomalies))
    print_rows(qty_anomalies[:10])
    if qty_anomalies:
        issues.append(f"存在 {len(qty_anomalies)} 条变体数量限制异常")

    # 变体 attributes 是“具体规格”，值是字符串，例如 {"Size": "L"}
    # 商品 attributes 是“可选值”，值是数组，两者校验规则不同
    bad_attributes = []
    empty_attributes = 0
    null_attributes = 0
    for product_url, variation_id, attrs in conn.execute(
        f"select product_url, variation_id, attributes from {vt}"
    ):
        if attrs is None:
            null_attributes += 1
            continue
        try:
            data = json.loads(attrs)
        except (TypeError, ValueError):
            bad_attributes.append((product_url, variation_id, "invalid json"))
            continue
        if not isinstance(data, dict):
            bad_attributes.append((product_url, variation_id, "not dict"))
            continue
        if not data:
            empty_attributes += 1
        for key, value in data.items():
            if not isinstance(value, str):
                bad_attributes.append((product_url, variation_id, f"{key} not str"))

    stats["empty_attributes"] = empty_attributes
    print("\n变体 attributes 为空字典:", empty_attributes)
    print("变体 attributes 为 NULL:", null_attributes)
    print("变体 attributes 格式异常:", len(bad_attributes))
    print_rows(bad_attributes[:10])
    if bad_attributes:
        issues.append(f"存在 {len(bad_attributes)} 条变体属性格式异常")

    weight_null = scalar(
        conn, f"select count(*) from {vt} where weight is null"
    )
    stats["weight_null"] = weight_null
    print("变体 weight 为空:", weight_null)

    dimensions_null = scalar(
        conn, f"select count(*) from {vt} where dimensions is null"
    )
    dimensions_empty = 0
    for (dimensions,) in conn.execute(
        f"select dimensions from {vt} where dimensions is not null"
    ):
        try:
            data = json.loads(dimensions)
        except (TypeError, ValueError):
            continue
        if isinstance(data, dict) and not any(
            str(value).strip() for value in data.values() if value is not None
        ):
            dimensions_empty += 1
    stats["dimensions_empty"] = dimensions_empty
    print("变体 dimensions 为空对象:", dimensions_empty)
    print("变体 dimensions 为 NULL:", dimensions_null)

    variable_without_variants = conn.execute(
        f"select p.product_name, p.detail_url from {pt} p "
        f"left join {vt} v on v.product_url = p.detail_url "
        "where p.product_type = 'variable' "
        "group by p.detail_url having count(v.variation_id) = 0"
    ).fetchall()
    print("没有任何变体的 variable 商品:", len(variable_without_variants))
    print_rows(variable_without_variants[:20])
    if variable_without_variants:
        print("说明：如果变体尚未全量采集，此项会包含尚未跑变体的商品，需人工确认")
        issues.append(
            f"存在 {len(variable_without_variants)} 个 variable 商品没有任何变体，需人工确认"
        )

    simple_with_variants = conn.execute(
        f"select distinct p.product_name, p.detail_url from {pt} p "
        f"join {vt} v on v.product_url = p.detail_url "
        "where p.product_type = 'simple'"
    ).fetchall()
    print("出现变体的 simple 商品:", len(simple_with_variants))
    print_rows(simple_with_variants[:20])
    if simple_with_variants:
        issues.append(
            f"存在 {len(simple_with_variants)} 个 simple 商品出现变体"
        )

    parent_out_variant_in = scalar(
        conn,
        f"select count(*) from {vt} v "
        f"join {pt} p on p.detail_url = v.product_url "
        "where p.sku_status = 'Out of stock' and v.is_in_stock = 1",
    )
    stats["parent_out_variant_in"] = parent_out_variant_in
    print("父商品 Out of stock 但变体有货:", parent_out_variant_in)

    print(
        "变体 crawled_at min / max:",
        conn.execute(
            f"select min(crawled_at), max(crawled_at) from {vt}"
        ).fetchone(),
    )

    return stats


def check_price_history(conn, products_table, variants_table, history_table, issues):
    """检查价格历史表并追加发现的问题。"""
    ht = f'"{history_table}"'
    pt = f'"{products_table}"'
    vt = f'"{variants_table}"' if variants_table else None

    print("\n== 价格历史表 ==")
    print("表:", history_table)

    total = scalar(conn, f"select count(*) from {ht}")
    product_rows = scalar(
        conn, f"select count(*) from {ht} where variation_id is null"
    )
    variant_rows = scalar(
        conn, f"select count(*) from {ht} where variation_id is not null"
    )
    distinct_products = scalar(
        conn, f"select count(distinct product_url) from {ht}"
    )
    print("历史总数:", total)
    print("商品级历史:", product_rows)
    print("变体级历史:", variant_rows)
    print("覆盖父商品数:", distinct_products)

    for field in ["product_url", "state_hash", "recorded_at"]:
        count = scalar(
            conn,
            f"select count(*) from {ht} where {field} is null or {field} = ''",
        )
        print(f"{field} 为空:", count)
        if count:
            issues.append(f"价格历史 {field} 为空：{count} 条")

    price_anomalies = conn.execute(
        f"select product_url, variation_id, price from {ht} "
        "where price is null or price <= 0 or price > 10000"
    ).fetchall()
    print("异常历史价格数量:", len(price_anomalies))
    print_rows(price_anomalies[:10])
    if price_anomalies:
        issues.append(f"存在 {len(price_anomalies)} 条异常历史价格")

    negative_stock = scalar(
        conn,
        f"select count(*) from {ht} where stock_quantity is not null and stock_quantity < 0",
    )
    print("负库存数量:", negative_stock)
    if negative_stock:
        issues.append(f"存在 {negative_stock} 条负库存历史")

    rows = conn.execute(
        f"select id, product_url, variation_id, state_hash from {ht} "
        "order by product_url, variation_id, id"
    ).fetchall()
    duplicate_hashes = []
    bad_hashes = []
    previous_key = None
    previous_hash = None
    for row_id, product_url, variation_id, state_hash in rows:
        key = (product_url, variation_id)
        if key != previous_key:
            previous_key = key
            previous_hash = None
        if state_hash == previous_hash:
            duplicate_hashes.append((product_url, variation_id, row_id))
        previous_hash = state_hash
        if not isinstance(state_hash, str) or not re.fullmatch(
            r"[0-9a-f]{64}", state_hash
        ):
            bad_hashes.append((product_url, variation_id, row_id))

    print("重复连续 state_hash:", len(duplicate_hashes))
    print_rows(duplicate_hashes[:10])
    if duplicate_hashes:
        issues.append(f"存在 {len(duplicate_hashes)} 条重复连续历史状态")

    print("state_hash 格式异常:", len(bad_hashes))
    print_rows(bad_hashes[:10])
    if bad_hashes:
        issues.append(f"存在 {len(bad_hashes)} 条 state_hash 格式异常")

    orphan_products = conn.execute(
        f"select distinct h.product_url from {ht} h "
        f"left join {pt} p on p.detail_url = h.product_url "
        "where p.detail_url is null"
    ).fetchall()
    print("无法关联父商品的历史:", len(orphan_products))
    print_rows(orphan_products[:10])
    if orphan_products:
        issues.append(
            f"存在 {len(orphan_products)} 个无法关联父商品的价格历史"
        )

    if vt:
        orphan_variants = conn.execute(
            f"select h.product_url, h.variation_id from {ht} h "
            f"left join {vt} v on v.product_url = h.product_url "
            "and v.variation_id = h.variation_id "
            "where h.variation_id is not null and v.variation_id is null"
        ).fetchall()
        print("无法关联变体的历史:", len(orphan_variants))
        print_rows(orphan_variants[:10])
        if orphan_variants:
            issues.append(
                f"存在 {len(orphan_variants)} 条无法关联变体的价格历史"
            )

    variable_product_history = scalar(
        conn,
        f"select count(*) from {ht} h "
        f"join {pt} p on p.detail_url = h.product_url "
        "where p.product_type = 'variable' and h.variation_id is null",
    )
    simple_variant_history = scalar(
        conn,
        f"select count(*) from {ht} h "
        f"join {pt} p on p.detail_url = h.product_url "
        "where p.product_type = 'simple' and h.variation_id is not null",
    )
    print("variable 商品出现商品级历史:", variable_product_history)
    print("simple 商品出现变体级历史:", simple_variant_history)
    if variable_product_history:
        issues.append(
            f"存在 {variable_product_history} 条 variable 商品级价格历史"
        )
    if simple_variant_history:
        issues.append(
            f"存在 {simple_variant_history} 条 simple 变体级价格历史"
        )

    latest = {}
    for product_url, variation_id, price, regular_price, is_in_stock, stock_quantity in conn.execute(
        f"select product_url, variation_id, price, regular_price, "
        f"is_in_stock, stock_quantity from {ht} order by id desc"
    ):
        key = (product_url, variation_id)
        if key not in latest:
            latest[key] = (
                price,
                regular_price,
                is_in_stock,
                stock_quantity,
            )

    mismatches = []
    for product_url, price, sku_status, stock_quantity in conn.execute(
        f"select detail_url, price, sku_status, stock_quantity from {pt} "
        "where product_type = 'simple' and description is not null"
    ):
        key = (product_url, None)
        if key not in latest:
            continue
        expected_in_stock = (
            1
            if sku_status == "In stock"
            else 0
            if sku_status == "Out of stock"
            else None
        )
        expected = (price, None, expected_in_stock, stock_quantity)
        if latest[key] != expected:
            mismatches.append((product_url, None, latest[key], expected))

    if vt:
        for product_url, variation_id, price, regular_price, is_in_stock, stock_quantity in conn.execute(
            f"select product_url, variation_id, price, regular_price, "
            f"is_in_stock, stock_quantity from {vt}"
        ):
            key = (product_url, str(variation_id))
            if key not in latest:
                continue
            expected = (price, regular_price, is_in_stock, stock_quantity)
            if latest[key] != expected:
                mismatches.append(
                    (product_url, variation_id, latest[key], expected)
                )

    print("最新历史与当前状态不一致:", len(mismatches))
    print_rows(mismatches[:10])
    if mismatches:
        issues.append(
            f"存在 {len(mismatches)} 条价格历史与当前状态不一致"
        )

    print(
        "历史 recorded_at min / max:",
        conn.execute(
            f"select min(recorded_at), max(recorded_at) from {ht}"
        ).fetchone(),
    )


def main():
    """执行商品、变体和价格历史检查并打印报告。"""
    args = parse_args()

    if not IDENTIFIER_RE.fullmatch(args.table):
        print(f"非法表名：{args.table!r}")
        sys.exit(2)

    db_path = Path(args.db)
    conn = connect_readonly(db_path)

    if not table_exists(conn, args.table):
        print(f"表不存在：{args.table}")
        print("当前数据库中的表：")
        for name in list_tables(conn):
            print(f"  - {name}")
        conn.close()
        sys.exit(1)

    table = f'"{args.table}"'
    issues = []
    variants_table = None
    price_history_table = None
    if args.table.endswith("_products"):
        prefix = args.table[: -len("_products")]
        variant_candidate = f"{prefix}_variants"
        history_candidate = f"{prefix}_price_history"
        if IDENTIFIER_RE.fullmatch(variant_candidate):
            variants_table = variant_candidate
        if IDENTIFIER_RE.fullmatch(history_candidate):
            price_history_table = history_candidate

    print("== 数据库 ==")
    print("路径:", db_path.resolve())
    print("表:", args.table)

    print("\n== 基础数量 ==")
    total = scalar(conn, f"select count(*) from {table}")
    detail_rows = scalar(
        conn,
        f"select count(*) from {table} where description is not null",
    )
    print("总商品:", total)
    print("详情已填充:", detail_rows)
    for field in ["description", "category_path", "attributes", "stock_quantity"]:
        print(f"{field} 非空:", scalar(conn, f"select count({field}) from {table}"))

    print("\n== 商品类型分布 ==")
    print_rows(
        conn.execute(
            f"select product_type, count(*) from {table} "
            "group by product_type order by 2 desc"
        )
    )

    print("\n== 库存状态分布 ==")
    print_rows(
        conn.execute(
            f"select sku_status, count(*) from {table} "
            "group by sku_status order by 2 desc"
        )
    )

    print("\n== stock_quantity 分布 ==")
    print_rows(
        conn.execute(
            f"select product_type, stock_quantity, count(*) from {table} "
            "group by product_type, stock_quantity "
            "order by product_type, stock_quantity"
        )
    )

    print("\n== 重复 detail_url ==")
    duplicate_urls = conn.execute(
        f"select detail_url, count(*) c from {table} "
        "group by detail_url having c > 1"
    ).fetchall()
    print("数量:", len(duplicate_urls))
    print_rows(duplicate_urls[:10])
    if duplicate_urls:
        issues.append(f"存在 {len(duplicate_urls)} 个重复 detail_url")

    print("\n== 重复 sku ==")
    duplicate_skus = conn.execute(
        f"select sku, count(*) c from {table} "
        "where sku is not null and sku != '' "
        "group by sku having c > 1"
    ).fetchall()
    print("数量:", len(duplicate_skus))
    print_rows(duplicate_skus[:10])
    if duplicate_skus:
        issues.append(f"存在 {len(duplicate_skus)} 个重复 sku")

    print("\n== 价格统计 ==")
    print(
        "min / max / avg:",
        conn.execute(f"select min(price), max(price), avg(price) from {table}").fetchone(),
    )
    price_anomalies = conn.execute(
        f"select product_name, price from {table} "
        "where price is null or price <= 0 or price > 10000"
    ).fetchall()
    print("异常价格数量:", len(price_anomalies))
    print_rows(price_anomalies[:10])
    if price_anomalies:
        issues.append(f"存在 {len(price_anomalies)} 条异常价格")

    print("\n== 类目异常 ==")
    category_anomalies = conn.execute(
        f"select product_name, category_path from {table} "
        "where category_path like '%&amp;%' or category_path like '%|%'"
    ).fetchall()
    print("数量:", len(category_anomalies))
    print_rows(category_anomalies[:10])
    if category_anomalies:
        issues.append(f"存在 {len(category_anomalies)} 条类目异常")

    print("\n== 属性 JSON 校验 ==")
    # 商品 attributes 是可选值数组，例如 {"Size": ["S", "M"]}
    # 变体 attributes 在 check_variants 中按字符串校验
    bad_attributes = []
    for name, attrs in conn.execute(
        f"select product_name, attributes from {table} where attributes is not null"
    ):
        try:
            data = json.loads(attrs)
        except (TypeError, ValueError):
            bad_attributes.append((name, "invalid json"))
            continue
        if not isinstance(data, dict):
            bad_attributes.append((name, "not dict"))
            continue
        for key, value in data.items():
            if not isinstance(value, list):
                bad_attributes.append((name, f"{key} not list"))

    print("异常数量:", len(bad_attributes))
    print_rows(bad_attributes[:10])
    if bad_attributes:
        issues.append(f"存在 {len(bad_attributes)} 条属性格式异常")

    print("\n== 未采集详情的商品 ==")
    missing_details = conn.execute(
        f"select product_name, product_type, detail_url from {table} "
        "where description is null limit 20"
    ).fetchall()
    print("展示前 20 条:")
    print_rows(missing_details)

    missing_detail_count = scalar(
        conn,
        f"select count(*) from {table} where description is null",
    )
    print("未采集详情总数:", missing_detail_count)

    print("\n== 详情字段需人工确认 ==")
    partial_details = conn.execute(
        f"select product_name, category_path, attributes from {table} "
        "where description is not null "
        "and (category_path is null or attributes is null) limit 20"
    ).fetchall()
    print_rows(partial_details)
    if partial_details:
        print("说明：可能是该商品本身没有属性，需人工确认，不计入异常")

    print("\n== 时间范围 ==")
    print(
        "crawled_at min / max:",
        conn.execute(
            f"select min(crawled_at), max(crawled_at) from {table}"
        ).fetchone(),
    )

    variant_stats = None
    if variants_table and table_exists(conn, variants_table):
        variant_stats = check_variants(
            conn, args.table, variants_table, issues
        )
    else:
        print("\n== 变体表 ==")
        if variants_table:
            print("变体表不存在，跳过变体检查：", variants_table)
        else:
            print("无法从商品表名推导变体表名，跳过变体检查")

    if price_history_table and table_exists(conn, price_history_table):
        check_price_history(
            conn, args.table, variants_table, price_history_table, issues
        )
    else:
        print("\n== 价格历史表 ==")
        if price_history_table:
            print("价格历史表不存在，跳过检查：", price_history_table)
        else:
            print("无法从商品表名推导价格历史表名，跳过检查")

    print("\n== 预期现象 ==")
    variable_null_stock = scalar(
        conn,
        f"select count(*) from {table} "
        "where product_type = 'variable' and stock_quantity is null",
    )
    simple_not_detail = scalar(
        conn,
        f"select count(*) from {table} "
        "where product_type = 'simple' and description is null",
    )
    simple_detail_null_stock = scalar(
        conn,
        f"select count(*) from {table} "
        "where product_type = 'simple' "
        "and description is not null and stock_quantity is null",
    )
    print("variable 商品 stock_quantity 为 NULL:", variable_null_stock)
    if variant_stats and variant_stats["total"]:
        print("  原因：库存数量在变体表中；父商品本身没有统一库存数量")
    else:
        print("  原因：变体表为空或尚未采集变体")
    print("simple 商品尚未采集详情:", simple_not_detail)
    if simple_not_detail:
        print("  原因：全量详情尚未跑完")
    print("simple 商品已采详情但库存为空:", simple_detail_null_stock)
    if simple_detail_null_stock:
        issues.append(
            f"存在 {simple_detail_null_stock} 条 simple 商品详情已采集但库存为空"
        )

    if variant_stats:
        print("变体 attributes 为空字典:", variant_stats["empty_attributes"])
        print("  说明：部分可变商品可能没有规格属性，需人工确认")
        print("变体 weight 为空:", variant_stats["weight_null"])
        print("变体 dimensions 为空对象:", variant_stats["dimensions_empty"])
        print(
            "父商品 Out of stock 但变体有货:",
            variant_stats["parent_out_variant_in"],
        )
        print("  说明：父级列表状态与变体状态可能不一致，属站点数据现象")

    print("\n== 需要关注 ==")
    if issues:
        for issue in issues:
            print("-", issue)
    else:
        print("未发现明显异常")

    conn.close()


if __name__ == "__main__":
    main()
