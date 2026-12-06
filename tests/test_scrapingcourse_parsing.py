"""ScrapingCourse 列表页和详情页解析测试。"""

import html
import json

import pytest
from scrapy.http import Request

from scrapy_lab.items import ProductItem, ProductVariantItem
from scrapy_lab.spiders.scrapingcourse_spider import ScrapingCourseSpider

LIST_URL = "https://www.scrapingcourse.com/ecommerce/"
DETAIL_URL = "https://www.scrapingcourse.com/ecommerce/product/abominable-hoodie/"


def make_product(product_type, detail_url=DETAIL_URL, **overrides):
    data = {
        "product_name": "Abominable Hoodie",
        "price": 69.0,
        "currency": "USD",
        "sku": "MH09",
        "sku_status": "Out of stock",
        "product_type": product_type,
        "detail_url": detail_url,
    }
    data.update(overrides)
    return ProductItem(**data)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("$69.00", 69.0),
        ("$1,299.00", 1299.0),
        ("£51.77", 51.77),
        ("", None),
        ("N/A", None),
    ],
)
def test_parse_price(raw, expected):
    assert ScrapingCourseSpider._parse_price(raw) == expected


def test_parse_currency_and_status():
    spider = ScrapingCourseSpider()
    assert spider._parse_currency("$69.00") == "USD"
    assert spider._parse_currency("€10.00") == "EUR"
    assert spider._parse_currency("£10.00") == "GBP"
    assert spider._parse_currency("¥10.00") == "CNY"
    assert spider._parse_currency("unknown") == "USD"

    assert ScrapingCourseSpider._parse_sku_status(["outofstock"]) == "Out of stock"
    assert ScrapingCourseSpider._parse_sku_status(["instock"]) == "In stock"
    assert ScrapingCourseSpider._parse_sku_status(["outofstock", "instock"]) == "Out of stock"
    assert ScrapingCourseSpider._parse_sku_status([]) == "Unknown"


def test_parse_product_type():
    assert (
        ScrapingCourseSpider._parse_product_type(["product-type-variable"])
        == "variable"
    )
    assert (
        ScrapingCourseSpider._parse_product_type(["product-type-simple"])
        == "simple"
    )
    assert ScrapingCourseSpider._parse_product_type([]) == "unknown"


def test_normalize_variant_attributes():
    assert (
        ScrapingCourseSpider._normalize_attribute_key("attribute_size") == "Size"
    )
    assert ScrapingCourseSpider._normalize_attribute_key("pa_color") == "Color"
    assert ScrapingCourseSpider._normalize_variant_attributes(
        {"attribute_size": "L", "attribute_color": "Blue"}
    ) == {"Size": "L", "Color": "Blue"}
    assert ScrapingCourseSpider._normalize_variant_attributes(None) == {}


@pytest.mark.parametrize(
    "raw, expected",
    [
        ('<p class="stock in-stock">100 in stock</p>', 100),
        ("25 in stock", 25),
        ("Out of stock", None),
        (None, None),
    ],
)
def test_parse_variant_stock_quantity(raw, expected):
    assert ScrapingCourseSpider._parse_variant_stock_quantity(raw) == expected


def test_converters():
    assert ScrapingCourseSpider._to_float("69") == 69.0
    assert ScrapingCourseSpider._to_float("") is None
    assert ScrapingCourseSpider._to_float("bad") is None
    assert ScrapingCourseSpider._to_int("5") == 5
    assert ScrapingCourseSpider._to_int("bad") is None
    assert ScrapingCourseSpider._to_bool(True) is True
    assert ScrapingCourseSpider._to_bool(False) is False
    assert ScrapingCourseSpider._to_bool(None) is None


def test_parse_list_page(load_fixture, make_response):
    response = make_response(load_fixture("scrapingcourse_list.html"), LIST_URL)
    spider = ScrapingCourseSpider(max_pages=1)

    results = list(spider.parse(response))
    products = [item for item in results if isinstance(item, ProductItem)]

    assert len(products) == 2
    assert not [item for item in results if isinstance(item, Request)]
    assert spider.item_count == 2
    assert spider.duplicate_count == 0
    assert len(spider.samples) == 2

    first, second = products
    assert first["product_name"] == "Abominable Hoodie"
    assert first["price"] == 69.0
    assert first["currency"] == "USD"
    assert first["sku"] == "MH09"
    assert first["sku_status"] == "Out of stock"
    assert first["product_type"] == "variable"
    assert first["detail_url"].endswith("/abominable-hoodie/")

    assert second["product_name"] == "Affirm Water Bottle"
    assert second["price"] == 7.0
    assert second["sku"] == "24-UG06"
    assert second["sku_status"] == "In stock"
    assert second["product_type"] == "simple"


def test_parse_list_page_follows_next_page(load_fixture, make_response):
    response = make_response(load_fixture("scrapingcourse_list.html"), LIST_URL)
    spider = ScrapingCourseSpider(max_pages=0)

    results = list(spider.parse(response))
    requests = [item for item in results if isinstance(item, Request)]

    assert len(requests) == 1
    assert requests[0].url.endswith("/ecommerce/page/2/")


def test_parse_list_page_retries_empty_response(make_response):
    response = make_response("<html></html>", LIST_URL)
    spider = ScrapingCourseSpider(max_pages=1)

    results = list(spider.parse(response))
    requests = [item for item in results if isinstance(item, Request)]

    assert len(requests) == 1
    assert requests[0].meta["empty_retry"] == 1
    assert requests[0].dont_filter is True


def test_parse_simple_detail(make_response):
    detail_html = """
    <html><body>
      <h1 class="product_title entry-title">Affirm Water Bottle</h1>
      <div id="tab-description">
        <p>Stay hydrated with ease.</p>
        <p>Reusable bottle.</p>
      </div>
      <table class="woocommerce-product-attributes">
        <tr><th>Activity</th><td>Yoga, Gym</td></tr>
        <tr><th>Material</th><td>Plastic</td></tr>
      </table>
      <p class="stock in-stock">100 in stock</p>
      <span class="posted_in">
        Category: <a href="/category/fitness/">Fitness Equipment</a>
      </span>
    </body></html>
    """
    item = make_product(
        "simple",
        detail_url="https://www.scrapingcourse.com/ecommerce/product/affirm-water-bottle/",
    )
    response = make_response(detail_html, item["detail_url"], meta={"item": item})
    spider = ScrapingCourseSpider(detail=1, detail_limit=1)

    results = list(spider.parse_detail(response))

    assert len(results) == 1
    result = results[0]
    assert isinstance(result, ProductItem)
    assert result["description"] == "Stay hydrated with ease. Reusable bottle."
    assert result["category_path"] == "Fitness Equipment"
    assert result["attributes"] == {
        "Activity": ["Yoga", "Gym"],
        "Material": ["Plastic"],
    }
    assert result["stock_quantity"] == 100
    assert spider.detail_success == 1
    assert spider.variant_count == 0


def test_parse_variable_detail_yields_active_variants(make_response):
    variations = [
        {
            "variation_id": 101,
            "sku": "MH09-L-Blue",
            "display_price": 69,
            "display_regular_price": 79,
            "is_in_stock": True,
            "min_qty": 1,
            "max_qty": 5,
            "attributes": {"attribute_size": "L", "attribute_color": "Blue"},
            "weight": "0.5",
            "dimensions": {"length": "10", "width": "5", "height": "2"},
            "image": {"src": "https://img.example/1.jpg"},
            "availability_html": '<p class="stock in-stock">100 in stock</p>',
            "variation_is_active": True,
            "variation_is_visible": True,
        },
        {
            "variation_id": 102,
            "sku": "MH09-M-Red",
            "display_price": 69,
            "display_regular_price": 69,
            "is_in_stock": True,
            "attributes": {"attribute_size": "M", "attribute_color": "Red"},
            "variation_is_active": False,
            "variation_is_visible": True,
        },
        {
            "variation_id": 103,
            "sku": "MH09-S-Green",
            "display_price": 69,
            "display_regular_price": 69,
            "is_in_stock": True,
            "attributes": {"attribute_size": "S", "attribute_color": "Green"},
            "variation_is_active": True,
            "variation_is_visible": False,
        },
    ]
    variations_attr = html.escape(json.dumps(variations), quote=True)
    detail_html = f"""
    <html><body>
      <h1 class="product_title entry-title">Abominable Hoodie</h1>
      <div id="tab-description"><p>Warm hoodie.</p></div>
      <table class="woocommerce-product-attributes">
        <tr><th>Size</th><td>XS, S, M, L</td></tr>
        <tr><th>Color</th><td>Blue, Green, Red</td></tr>
      </table>
      <form class="variations_form cart"
            data-product_variations="{variations_attr}"></form>
    </body></html>
    """
    item = make_product("variable")
    response = make_response(detail_html, DETAIL_URL, meta={"item": item})
    spider = ScrapingCourseSpider(detail=1, detail_limit=1)

    results = list(spider.parse_detail(response))
    variants = [result for result in results if isinstance(result, ProductVariantItem)]

    assert len(results) == 2
    assert len(variants) == 1
    assert spider.detail_success == 1
    assert spider.variant_count == 1

    variant = variants[0]
    assert variant["product_url"] == DETAIL_URL
    assert variant["variation_id"] == "101"
    assert variant["variant_sku"] == "MH09-L-Blue"
    assert variant["price"] == 69.0
    assert variant["regular_price"] == 79.0
    assert variant["currency"] == "USD"
    assert variant["is_in_stock"] is True
    assert variant["stock_quantity"] == 100
    assert variant["min_qty"] == 1
    assert variant["max_qty"] == 5
    assert variant["attributes"] == {"Size": "L", "Color": "Blue"}
    assert variant["weight"] == "0.5"
    assert variant["dimensions"] == {
        "length": "10",
        "width": "5",
        "height": "2",
    }
    assert variant["image"] == "https://img.example/1.jpg"


def test_parse_category_path_from_breadcrumb(make_response):
    data = {
        "@context": "https://schema.org/",
        "@graph": [
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"item": {"name": "Home"}},
                    {"item": {"name": "Clothing"}},
                    {"item": {"name": "Hoodies &amp;amp; Sweatshirts"}},
                    {"item": {"name": "Abominable Hoodie"}},
                ],
            }
        ],
    }
    detail_html = f"""
    <html><body>
      <h1 class="product_title entry-title">Abominable Hoodie</h1>
      <script type="application/ld+json">{json.dumps(data)}</script>
    </body></html>
    """
    response = make_response(detail_html, DETAIL_URL)

    assert (
        ScrapingCourseSpider._parse_category_path(response)
        == "Home > Clothing > Hoodies & Sweatshirts"
    )


def test_parse_category_path_uses_primary_path_for_pipe(make_response):
    data = {
        "@context": "https://schema.org/",
        "@graph": [
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"item": {"name": "Home"}},
                    {"item": {"name": "Clothing"}},
                    {"item": {"name": "Jackets|Clothing"}},
                    {"item": {"name": "Promotions"}},
                ],
            }
        ],
    }
    detail_html = f"""
    <html><body>
      <h1 class="product_title entry-title">Adrienne Trek Jacket</h1>
      <script type="application/ld+json">{json.dumps(data)}</script>
    </body></html>
    """
    response = make_response(detail_html, DETAIL_URL)

    assert (
        ScrapingCourseSpider._parse_category_path(response)
        == "Home > Clothing > Jackets"
    )
