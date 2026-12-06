# Define your item pipelines here
#
# Don't forget to add your pipeline to the ITEM_PIPELINES setting
# See: https://docs.scrapy.org/en/latest/topics/item-pipeline.html


# useful for handling different item types with a single interface
import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from itemadapter import ItemAdapter

from scrapy_lab.items import ProductItem, ProductVariantItem


class ScrapyLabPipeline:
    """默认空 Pipeline，保留 Scrapy 新建项目模板。"""

    def process_item(self, item, spider):
        """默认空处理，原样返回 Item。"""
        return item


class ProductsSQLitePipeline:
    """将 ProductItem 写入 scrapingcourse_products 商品表。"""
    ENTITY = "products"

    def __init__(self, db_path):
        """初始化数据库路径和连接占位。"""
        self.db_path = db_path
        self.conn = None
        self.table = None

    @classmethod
    def from_crawler(cls, crawler):
        """从 Scrapy 配置读取 SQLite 数据库路径。"""
        return cls(crawler.settings.get("SQLITE_DB_PATH", "data/scrapy_lab.db"))

    def open_spider(self, spider):
        """创建数据库连接、表和索引，并提交初始化。"""
        self.table = self._table_name(spider.name)
        db_file = Path(self.db_path)
        db_file.parent.mkdir(parents=True, exist_ok=True)

        self.conn = sqlite3.connect(db_file)
        self.conn.execute(
            f'''
            CREATE TABLE IF NOT EXISTS "{self.table}" (
                detail_url     TEXT NOT NULL PRIMARY KEY,
                product_name   TEXT NOT NULL,
                price          REAL,
                currency       TEXT,
                sku            TEXT,
                sku_status     TEXT,
                product_type   TEXT,
                description    TEXT,
                category_path  TEXT,
                attributes     TEXT,
                stock_quantity INTEGER,
                crawled_at     TEXT NOT NULL
            )
            '''
        )
        self.conn.execute(
            f'''
            CREATE INDEX IF NOT EXISTS "idx_{self.table}_sku"
            ON "{self.table}" (sku)
            '''
        )
        self.conn.commit()
        spider.logger.info("SQLite 已连接：%s（表：%s）", db_file, self.table)

    def process_item(self, item, spider):
        """将 ProductItem 清洗后 upsert 到商品表。"""
        if not isinstance(item, ProductItem):
            return item

        adapter = ItemAdapter(item)
        detail_url = adapter.get("detail_url")
        if not detail_url:
            spider.logger.warning("缺少 detail_url，跳过入库")
            return item

        attributes = adapter.get("attributes")
        if isinstance(attributes, (dict, list)):
            attributes = json.dumps(attributes, ensure_ascii=False)

        values = (
            detail_url,
            adapter.get("product_name") or "",
            adapter.get("price"),
            adapter.get("currency"),
            adapter.get("sku"),
            adapter.get("sku_status"),
            adapter.get("product_type"),
            adapter.get("description"),
            adapter.get("category_path"),
            attributes,
            adapter.get("stock_quantity"),
            datetime.now(timezone.utc).isoformat(),
        )

        try:
            # detail_url 是唯一键；重复运行执行 upsert
            self.conn.execute(
                f'''
                INSERT INTO "{self.table}" (
                    detail_url,
                    product_name,
                    price,
                    currency,
                    sku,
                    sku_status,
                    product_type,
                    description,
                    category_path,
                    attributes,
                    stock_quantity,
                    crawled_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(detail_url) DO UPDATE SET
                    product_name   = excluded.product_name,
                    price          = excluded.price,
                    currency       = excluded.currency,
                    sku            = excluded.sku,
                    sku_status     = excluded.sku_status,
                    product_type   = excluded.product_type,
                    description    = COALESCE(excluded.description, description),
                    category_path  = COALESCE(excluded.category_path, category_path),
                    attributes     = COALESCE(excluded.attributes, attributes),
                    stock_quantity = COALESCE(excluded.stock_quantity, stock_quantity),
                    crawled_at     = excluded.crawled_at
                ''',
                values,
            )
            self.conn.commit()
        except sqlite3.Error:
            self.conn.rollback()
            raise

        return item

    def close_spider(self, spider):
        """提交事务并关闭数据库连接。"""
        if self.conn is not None:
            self.conn.commit()
            self.conn.close()

    def _table_name(self, spider_name):
        """根据 spider.name 生成平台表名并校验合法性。"""
        prefix = re.sub(r"[^0-9A-Za-z_]", "_", spider_name)
        if not re.fullmatch(r"[A-Za-z_][0-9A-Za-z_]*", prefix):
            raise ValueError(f"非法表名前缀：{spider_name!r}")
        return f"{prefix}_{self.ENTITY}"


class VariantsSQLitePipeline:
    """将 ProductVariantItem 写入 scrapingcourse_variants 变体表。"""
    ENTITY = "variants"

    def __init__(self, db_path):
        """初始化数据库路径和连接占位。"""
        self.db_path = db_path
        self.conn = None
        self.table = None

    @classmethod
    def from_crawler(cls, crawler):
        """从 Scrapy 配置读取 SQLite 数据库路径。"""
        return cls(crawler.settings.get("SQLITE_DB_PATH", "data/scrapy_lab.db"))

    def open_spider(self, spider):
        """创建数据库连接、表和索引，并提交初始化。"""
        self.table = self._table_name(spider.name)
        db_file = Path(self.db_path)
        db_file.parent.mkdir(parents=True, exist_ok=True)

        self.conn = sqlite3.connect(db_file)
        self.conn.execute(
            f'''
            CREATE TABLE IF NOT EXISTS "{self.table}" (
                product_url    TEXT NOT NULL,
                variation_id   TEXT NOT NULL,
                variant_sku    TEXT,
                price          REAL,
                regular_price  REAL,
                currency       TEXT,
                is_in_stock    INTEGER,
                stock_quantity INTEGER,
                min_qty        INTEGER,
                max_qty        INTEGER,
                attributes     TEXT,
                weight         TEXT,
                dimensions     TEXT,
                image          TEXT,
                crawled_at     TEXT NOT NULL,
                PRIMARY KEY (product_url, variation_id)
            )
            '''
        )
        self.conn.execute(
            f'''
            CREATE INDEX IF NOT EXISTS "idx_{self.table}_sku"
            ON "{self.table}" (variant_sku)
            '''
        )
        self.conn.commit()
        spider.logger.info("SQLite 已连接：%s（表：%s）", db_file, self.table)

    def process_item(self, item, spider):
        """将 ProductVariantItem 清洗后 upsert 到变体表。"""
        if not isinstance(item, ProductVariantItem):
            return item

        adapter = ItemAdapter(item)
        product_url = adapter.get("product_url")
        variation_id = adapter.get("variation_id")
        if not product_url or not variation_id:
            spider.logger.warning("缺少 product_url 或 variation_id，跳过变体入库")
            return item

        is_in_stock = adapter.get("is_in_stock")
        if is_in_stock is not None:
            is_in_stock = int(bool(is_in_stock))

        values = (
            product_url,
            str(variation_id),
            adapter.get("variant_sku"),
            adapter.get("price"),
            adapter.get("regular_price"),
            adapter.get("currency"),
            is_in_stock,
            adapter.get("stock_quantity"),
            adapter.get("min_qty"),
            adapter.get("max_qty"),
            self._json_or_none(adapter.get("attributes")),
            adapter.get("weight"),
            self._json_or_none(adapter.get("dimensions")),
            adapter.get("image"),
            datetime.now(timezone.utc).isoformat(),
        )

        try:
            # (product_url, variation_id) 唯一；重复运行只更新
            self.conn.execute(
                f'''
                INSERT INTO "{self.table}" (
                    product_url,
                    variation_id,
                    variant_sku,
                    price,
                    regular_price,
                    currency,
                    is_in_stock,
                    stock_quantity,
                    min_qty,
                    max_qty,
                    attributes,
                    weight,
                    dimensions,
                    image,
                    crawled_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(product_url, variation_id) DO UPDATE SET
                    variant_sku    = excluded.variant_sku,
                    price          = excluded.price,
                    regular_price  = excluded.regular_price,
                    currency       = excluded.currency,
                    is_in_stock    = excluded.is_in_stock,
                    stock_quantity = excluded.stock_quantity,
                    min_qty        = excluded.min_qty,
                    max_qty        = excluded.max_qty,
                    attributes     = excluded.attributes,
                    weight         = excluded.weight,
                    dimensions     = excluded.dimensions,
                    image          = excluded.image,
                    crawled_at     = excluded.crawled_at
                ''',
                values,
            )
            self.conn.commit()
        except sqlite3.Error:
            self.conn.rollback()
            raise

        return item

    def close_spider(self, spider):
        """提交事务并关闭数据库连接。"""
        if self.conn is not None:
            self.conn.commit()
            self.conn.close()

    def _table_name(self, spider_name):
        """根据 spider.name 生成平台表名并校验合法性。"""
        prefix = re.sub(r"[^0-9A-Za-z_]", "_", spider_name)
        if not re.fullmatch(r"[A-Za-z_][0-9A-Za-z_]*", prefix):
            raise ValueError(f"非法表名前缀：{spider_name!r}")
        return f"{prefix}_{self.ENTITY}"

    @staticmethod
    def _json_or_none(value):
        """将 dict/list 序列化为 JSON 字符串，其他值原样返回。"""
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        return value


class PriceHistorySQLitePipeline:
    """记录商品/变体价格与库存变化。

    设计说明：
    - 简单商品记录商品级历史，可变商品只记录变体级历史。
    - 只记录变化，不记录每次全量快照。
    - state_hash 存在 SQLite 历史表中，不引入 Redis。
    - 简单商品必须已采集详情才记录，避免列表页库存为空时产生假变化。
    """

    ENTITY = "price_history"

    def __init__(self, db_path):
        """初始化数据库路径和连接占位。"""
        self.db_path = db_path
        self.conn = None
        self.table = None

    @classmethod
    def from_crawler(cls, crawler):
        """从 Scrapy 配置读取 SQLite 数据库路径。"""
        return cls(crawler.settings.get("SQLITE_DB_PATH", "data/scrapy_lab.db"))

    def open_spider(self, spider):
        """创建数据库连接、表和索引，并提交初始化。"""
        self.table = self._table_name(spider.name)
        db_file = Path(self.db_path)
        db_file.parent.mkdir(parents=True, exist_ok=True)

        self.conn = sqlite3.connect(db_file)
        self.conn.execute(
            f'''
            CREATE TABLE IF NOT EXISTS "{self.table}" (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                product_url    TEXT NOT NULL,
                variation_id   TEXT,
                sku            TEXT,
                price          REAL,
                regular_price  REAL,
                currency       TEXT,
                is_in_stock    INTEGER,
                stock_quantity INTEGER,
                state_hash     TEXT NOT NULL,
                recorded_at    TEXT NOT NULL
            )
            '''
        )
        # 用 id 取最新一条，避免同一秒多条记录时按时间排序不稳定
        self.conn.execute(
            f'''
            CREATE INDEX IF NOT EXISTS "idx_{self.table}_product"
            ON "{self.table}" (product_url, id)
            '''
        )
        self.conn.execute(
            f'''
            CREATE INDEX IF NOT EXISTS "idx_{self.table}_variant"
            ON "{self.table}" (product_url, variation_id, id)
            '''
        )
        self.conn.commit()
        spider.logger.info("SQLite 已连接：%s（表：%s）", db_file, self.table)

    def process_item(self, item, spider):
        """按商品/变体状态变化写入价格历史；无变化则跳过。"""
        adapter = ItemAdapter(item)

        if isinstance(item, ProductItem):
            # 可变商品的父级价格/库存较粗，历史只记录变体级
            if adapter.get("product_type") != "simple":
                return item
            # 没有详情时 stock_quantity 可能为空，避免写入半成品历史
            if not adapter.get("description"):
                return item

            product_url = adapter.get("detail_url")
            variation_id = None
            sku = adapter.get("sku")
            price = adapter.get("price")
            regular_price = None
            currency = adapter.get("currency")
            is_in_stock = self._stock_from_status(adapter.get("sku_status"))
            stock_quantity = adapter.get("stock_quantity")
        elif isinstance(item, ProductVariantItem):
            product_url = adapter.get("product_url")
            variation_id = adapter.get("variation_id")
            if not product_url or not variation_id:
                return item

            sku = adapter.get("variant_sku")
            price = adapter.get("price")
            regular_price = adapter.get("regular_price")
            currency = adapter.get("currency")
            is_in_stock = adapter.get("is_in_stock")
            if is_in_stock is not None:
                is_in_stock = int(bool(is_in_stock))
            stock_quantity = adapter.get("stock_quantity")
        else:
            return item

        if not product_url:
            return item

        state_hash = self._state_hash(
            price, regular_price, currency, is_in_stock, stock_quantity
        )
        if self._latest_hash(product_url, variation_id) == state_hash:
            return item

        values = (
            product_url,
            str(variation_id) if variation_id is not None else None,
            sku,
            price,
            regular_price,
            currency,
            is_in_stock,
            stock_quantity,
            state_hash,
            datetime.now(timezone.utc).isoformat(),
        )

        try:
            # 只在状态变化时追加历史，避免重复快照
            self.conn.execute(
                f'''
                INSERT INTO "{self.table}" (
                    product_url,
                    variation_id,
                    sku,
                    price,
                    regular_price,
                    currency,
                    is_in_stock,
                    stock_quantity,
                    state_hash,
                    recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                values,
            )
            self.conn.commit()
        except sqlite3.Error:
            self.conn.rollback()
            raise

        return item

    def close_spider(self, spider):
        """提交事务并关闭数据库连接。"""
        if self.conn is not None:
            self.conn.commit()
            self.conn.close()

    def _latest_hash(self, product_url, variation_id):
        """查询该商品或变体最近一条价格历史的 state_hash。"""
        if variation_id is None:
            row = self.conn.execute(
                f'select state_hash from "{self.table}" '
                "where product_url = ? and variation_id is null "
                "order by id desc limit 1",
                (product_url,),
            ).fetchone()
        else:
            row = self.conn.execute(
                f'select state_hash from "{self.table}" '
                "where product_url = ? and variation_id = ? "
                "order by id desc limit 1",
                (product_url, str(variation_id)),
            ).fetchone()
        return row[0] if row else None

    @staticmethod
    def _state_hash(price, regular_price, currency, is_in_stock, stock_quantity):
        """根据价格、币种和库存状态计算稳定的状态指纹。"""
        payload = json.dumps(
            {
                "price": price,
                "regular_price": regular_price,
                "currency": currency,
                "is_in_stock": is_in_stock,
                "stock_quantity": stock_quantity,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @staticmethod
    def _stock_from_status(status):
        """把库存状态文本转换成 1、0 或 None。"""
        if status == "In stock":
            return 1
        if status == "Out of stock":
            return 0
        return None

    def _table_name(self, spider_name):
        """根据 spider.name 生成平台表名并校验合法性。"""
        prefix = re.sub(r"[^0-9A-Za-z_]", "_", spider_name)
        if not re.fullmatch(r"[A-Za-z_][0-9A-Za-z_]*", prefix):
            raise ValueError(f"非法表名前缀：{spider_name!r}")
        return f"{prefix}_{self.ENTITY}"
