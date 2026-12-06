"""价格/库存历史 Pipeline 的变化检测测试。"""

import sqlite3

from scrapy_lab.items import ProductItem, ProductVariantItem
from scrapy_lab.pipelines import PriceHistorySQLitePipeline

SIMPLE_URL = "https://www.scrapingcourse.com/ecommerce/product/affirm-water-bottle/"
VARIANT_URL = "https://www.scrapingcourse.com/ecommerce/product/abominable-hoodie/"


def simple_item(**overrides):
    data = {
        "product_name": "Affirm Water Bottle",
        "price": 7.0,
        "currency": "USD",
        "sku": "24-UG06",
        "sku_status": "In stock",
        "product_type": "simple",
        "detail_url": SIMPLE_URL,
        "description": "Reusable bottle.",
        "category_path": "Home > Gear",
        "attributes": {},
        "stock_quantity": 100,
    }
    data.update(overrides)
    return ProductItem(**data)


def variant_item(**overrides):
    data = {
        "product_url": VARIANT_URL,
        "variation_id": "101",
        "variant_sku": "MH09-L-Blue",
        "price": 10.0,
        "regular_price": 12.0,
        "currency": "USD",
        "is_in_stock": True,
        "stock_quantity": 100,
        "min_qty": 1,
        "max_qty": 5,
        "attributes": {"Size": "L", "Color": "Blue"},
        "weight": None,
        "dimensions": {"length": "", "width": "", "height": ""},
        "image": None,
    }
    data.update(overrides)
    return ProductVariantItem(**data)


def test_simple_product_history_only_when_changed(tmp_path, fake_spider):
    db = tmp_path / "test.db"
    pipeline = PriceHistorySQLitePipeline(str(db))
    pipeline.open_spider(fake_spider)

    pipeline.process_item(simple_item(), fake_spider)
    pipeline.process_item(simple_item(), fake_spider)
    pipeline.process_item(simple_item(price=6.0), fake_spider)

    # 可变商品父级不应写商品级历史
    pipeline.process_item(
        simple_item(product_type="variable", detail_url=VARIANT_URL),
        fake_spider,
    )
    # 未采集详情的简单商品不应写入半成品历史
    pipeline.process_item(
        simple_item(detail_url=SIMPLE_URL + "no-detail/", description=None),
        fake_spider,
    )
    pipeline.close_spider(fake_spider)

    conn = sqlite3.connect(db)
    rows = conn.execute(
        "select variation_id, sku, price, is_in_stock, stock_quantity "
        "from scrapingcourse_price_history order by id"
    ).fetchall()

    assert rows == [
        (None, "24-UG06", 7.0, 1, 100),
        (None, "24-UG06", 6.0, 1, 100),
    ]
    conn.close()


def test_variant_history_only_when_changed(tmp_path, fake_spider):
    db = tmp_path / "test.db"
    pipeline = PriceHistorySQLitePipeline(str(db))
    pipeline.open_spider(fake_spider)

    pipeline.process_item(variant_item(), fake_spider)
    pipeline.process_item(variant_item(), fake_spider)
    pipeline.process_item(variant_item(price=8.0, stock_quantity=80), fake_spider)
    pipeline.close_spider(fake_spider)

    conn = sqlite3.connect(db)
    rows = conn.execute(
        "select product_url, variation_id, sku, price, regular_price, "
        "is_in_stock, stock_quantity, state_hash "
        "from scrapingcourse_price_history order by id"
    ).fetchall()

    assert len(rows) == 2
    assert rows[0][0:7] == (
        VARIANT_URL,
        "101",
        "MH09-L-Blue",
        10.0,
        12.0,
        1,
        100,
    )
    assert rows[1][0:7] == (
        VARIANT_URL,
        "101",
        "MH09-L-Blue",
        8.0,
        12.0,
        1,
        80,
    )
    assert all(len(row[7]) == 64 for row in rows)
    conn.close()


def test_state_hash_is_deterministic():
    first = PriceHistorySQLitePipeline._state_hash(10.0, 12.0, "USD", 1, 100)
    second = PriceHistorySQLitePipeline._state_hash(10.0, 12.0, "USD", 1, 100)
    changed = PriceHistorySQLitePipeline._state_hash(8.0, 12.0, "USD", 1, 100)

    assert first == second
    assert first != changed
    assert len(first) == 64
