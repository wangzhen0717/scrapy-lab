"""Scrapy Item 定义。

Item 用于描述爬虫输出的数据结构，类似轻量级数据模型。
字段本身不限制类型，实际类型由 Spider 和 Pipeline 约定。
"""

import scrapy


class IthomeItem(scrapy.Item):
    """IT之家新闻条目。"""

    url = scrapy.Field()            # 新闻详情页链接
    title = scrapy.Field()          # 新闻标题
    publish_time = scrapy.Field()   # 发布时间
    source = scrapy.Field()         # 来源媒体
    author = scrapy.Field()         # 作者
    content = scrapy.Field()        # 正文纯文本
    images = scrapy.Field()         # 正文图片 URL 列表
    videos = scrapy.Field()         # 正文视频 URL 列表
    article_value = scrapy.Field()  # 文章评分
    rating_count = scrapy.Field()   # 评分人数


class ProductItem(scrapy.Item):
    """ScrapingCourse 商品主数据。"""

    product_name = scrapy.Field()    # 商品名称
    price = scrapy.Field()           # 规范化后的价格
    currency = scrapy.Field()        # 币种，例如 USD
    sku = scrapy.Field()             # 父商品 SKU
    sku_status = scrapy.Field()      # 列表页库存状态
    product_type = scrapy.Field()    # simple / variable
    detail_url = scrapy.Field()      # 详情页 URL，作为商品唯一键
    description = scrapy.Field()     # 详情页描述纯文本
    category_path = scrapy.Field()   # 面包屑类目路径
    attributes = scrapy.Field()      # 可选属性，值为数组
    stock_quantity = scrapy.Field()  # 简单商品库存数量；可变商品为 NULL


class ProductVariantItem(scrapy.Item):
    """ScrapingCourse 商品变体。"""

    product_url = scrapy.Field()    # 父商品详情页 URL
    variation_id = scrapy.Field()   # 变体 ID
    variant_sku = scrapy.Field()    # 变体 SKU
    price = scrapy.Field()          # 变体当前价格
    regular_price = scrapy.Field()  # 变体原价
    currency = scrapy.Field()       # 币种
    is_in_stock = scrapy.Field()    # 是否有货
    stock_quantity = scrapy.Field() # 变体库存数量
    min_qty = scrapy.Field()        # 最小购买数量
    max_qty = scrapy.Field()        # 最大购买数量
    attributes = scrapy.Field()     # 具体规格，值为字符串
    weight = scrapy.Field()         # 原始重量
    dimensions = scrapy.Field()     # 原始尺寸
    image = scrapy.Field()          # 变体图片 URL
    crawled_at = scrapy.Field()     # 入库时间，由 Pipeline 写入
