"""商品和变体 SQLite Pipeline 测试。"""

import json
import sqlite3

from scrapy_lab.items import ProductItem, ProductVariantItem
from scrapy_lab.pipelines import (
    ProductsSQLitePipeline,
    VariantsSQLitePipeline,
)

PRODUCT_URL = "https://www.scrapingcourse.com/ecommerce/product/abominable-hoodie/"


def product_item(**overrides):
    data = {
        "product_name": "Abominable Hoodie",
        "price": 69.0,
        "currency": "USD",
        "sku": "MH09",
        "sku_status": "Out of stock",
        "product_type": "variable",
        "detail_url": PRODUCT_URL,
        "description": "Warm hoodie.",
        "category_path": "Home > Clothing",
        "attributes": {"Size": ["L"]},
        "stock_quantity": None,
    }
    data.update(overrides)
    return ProductItem(**data)


def variant_item(**overrides):
    data = {
        "product_url": PRODUCT_URL,
        "variation_id": "101",
        "variant_sku": "MH09-L-Blue",
        "price": 69.0,
        "regular_price": 79.0,
        "currency": "USD",
        "is_in_stock": True,
        "stock_quantity": 100,
        "min_qty": 1,
        "max_qty": 5,
        "attributes": {"Size": "L", "Color": "Blue"},
        "weight": "0.5",
        "dimensions": {"length": "10", "width": "5", "height": "2"},
        "image": "https://img.example/1.jpg",
    }
    data.update(overrides)
    return ProductVariantItem(**data)


def test_products_pipeline_upsert_and_coalesce(tmp_path, fake_spider):
    pipeline = ProductsSQLitePipeline(str(tmp_path / "test.db"))
    pipeline.open_spider(fake_spider)

    pipeline.process_item(product_item(), fake_spider)

    # 模拟后续只跑列表：详情字段为 None，不应覆盖已有详情
    pipeline.process_item(
        product_item(
            price=59.0,
            description=None,
            category_path=None,
            attributes=None,
            stock_quantity=None,
        ),
        fake_spider,
    )
    pipeline.close_spider(fake_spider)

    conn = sqlite3.connect(tmp_path / "test.db")
    rows = conn.execute(
        "select product_name, price, description, category_path, attributes, stock_quantity "
        "from scrapingcourse_products"
    ).fetchall()

    assert len(rows) == 1
    name, price, description, category_path, attributes, stock_quantity = rows[0]
    assert name == "Abominable Hoodie"
    assert price == 59.0
    assert description == "Warm hoodie."
    assert category_path == "Home > Clothing"
    assert json.loads(attributes) == {"Size": ["L"]}
    assert stock_quantity is None
    conn.close()


def test_products_pipeline_ignores_variant_item(tmp_path, fake_spider):
    pipeline = ProductsSQLitePipeline(str(tmp_path / "test.db"))
    pipeline.open_spider(fake_spider)
    pipeline.process_item(variant_item(), fake_spider)
    pipeline.close_spider(fake_spider)

    conn = sqlite3.connect(tmp_path / "test.db")
    count = conn.execute("select count(*) from scrapingcourse_products").fetchone()[0]
    assert count == 0
    conn.close()


def test_variants_pipeline_upsert(tmp_path, fake_spider):
    pipeline = VariantsSQLitePipeline(str(tmp_path / "test.db"))
    pipeline.open_spider(fake_spider)

    pipeline.process_item(variant_item(), fake_spider)
    pipeline.process_item(variant_item(price=59.0), fake_spider)
    pipeline.close_spider(fake_spider)

    conn = sqlite3.connect(tmp_path / "test.db")
    rows = conn.execute(
        "select variation_id, variant_sku, price, regular_price, is_in_stock, "
        "stock_quantity, min_qty, max_qty, attributes, weight, dimensions, image "
        "from scrapingcourse_variants"
    ).fetchall()

    assert len(rows) == 1
    (
        variation_id,
        variant_sku,
        price,
        regular_price,
        is_in_stock,
        stock_quantity,
        min_qty,
        max_qty,
        attributes,
        weight,
        dimensions,
        image,
    ) = rows[0]
    assert variation_id == "101"
    assert variant_sku == "MH09-L-Blue"
    assert price == 59.0
    assert regular_price == 79.0
    assert is_in_stock == 1
    assert stock_quantity == 100
    assert min_qty == 1
    assert max_qty == 5
    assert json.loads(attributes) == {"Size": "L", "Color": "Blue"}
    assert weight == "0.5"
    assert json.loads(dimensions) == {
        "length": "10",
        "width": "5",
        "height": "2",
    }
    assert image == "https://img.example/1.jpg"
    conn.close()


def test_variants_pipeline_ignores_product_item(tmp_path, fake_spider):
    pipeline = VariantsSQLitePipeline(str(tmp_path / "test.db"))
    pipeline.open_spider(fake_spider)
    pipeline.process_item(product_item(), fake_spider)
    pipeline.close_spider(fake_spider)

    conn = sqlite3.connect(tmp_path / "test.db")
    count = conn.execute("select count(*) from scrapingcourse_variants").fetchone()[0]
    assert count == 0
    conn.close()
