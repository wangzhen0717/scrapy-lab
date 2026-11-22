# Define here the models for your scraped items
#
# See documentation in:
# https://docs.scrapy.org/en/latest/topics/items.html

import scrapy


class IthomeItem(scrapy.Item):
    url = scrapy.Field()
    title = scrapy.Field()
    publish_time = scrapy.Field()
    source = scrapy.Field()
    author = scrapy.Field()
    content = scrapy.Field()
    images = scrapy.Field()
    videos = scrapy.Field()
    article_value = scrapy.Field()
    rating_count = scrapy.Field()


class ProductItem(scrapy.Item):
    product_name = scrapy.Field()
    price = scrapy.Field()
    currency = scrapy.Field()
    sku = scrapy.Field()
    sku_status = scrapy.Field()
    product_type = scrapy.Field()
    detail_url = scrapy.Field()
    description = scrapy.Field()
    category_path = scrapy.Field()
    attributes = scrapy.Field()
    stock_quantity = scrapy.Field()


class ProductVariantItem(scrapy.Item):
    product_url = scrapy.Field()
    variation_id = scrapy.Field()
    variant_sku = scrapy.Field()
    price = scrapy.Field()
    regular_price = scrapy.Field()
    currency = scrapy.Field()
    is_in_stock = scrapy.Field()
    stock_quantity = scrapy.Field()
    min_qty = scrapy.Field()
    max_qty = scrapy.Field()
    attributes = scrapy.Field()
    weight = scrapy.Field()
    dimensions = scrapy.Field()
    image = scrapy.Field()
    crawled_at = scrapy.Field()
