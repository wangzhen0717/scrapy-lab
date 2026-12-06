# ScrapingCourse 电商练习爬虫
# 列表页 + 分页采集，演示商品名称、价格、SKU、库存状态与详情链接提取

import html
import json
import re

import scrapy

from scrapy_lab.items import ProductItem, ProductVariantItem


class ScrapingCourseSpider(scrapy.Spider):
    """ScrapingCourse 电商练习爬虫，采集列表、详情和变体。"""
    name = "scrapingcourse"
    allowed_domains = ["scrapingcourse.com"]
    start_urls = ["https://www.scrapingcourse.com/ecommerce/"]

    custom_settings = {
        "DOWNLOAD_TIMEOUT": 20,
        "RETRY_TIMES": 5,
        "ITEM_PIPELINES": {
            "scrapy_lab.pipelines.ProductsSQLitePipeline": 300,
            "scrapy_lab.pipelines.VariantsSQLitePipeline": 301,
            "scrapy_lab.pipelines.PriceHistorySQLitePipeline": 302,
        },
    }

    headers = {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "¥": "CNY"}

    def __init__(self, max_pages=None, detail=None, detail_limit=None, *args, **kwargs):
        """读取 max_pages、detail、detail_limit 并初始化统计计数器。"""
        super().__init__(*args, **kwargs)
        self.max_pages = int(max_pages) if max_pages else 0
        self.detail = int(detail) if detail else 0
        self.detail_limit = int(detail_limit) if detail_limit else 0
        self.seen_urls: set[str] = set()
        self.item_count = 0
        self.duplicate_count = 0
        self.detail_requested = 0
        self.detail_success = 0
        self.detail_failed = 0
        self.variant_count = 0
        self.samples = []

    async def start(self):
        """Scrapy 2.19 的异步入口，转调 start_requests。"""
        for request in self.start_requests():
            yield request

    def start_requests(self):
        """从列表页起始 URL 发起第一个请求。"""
        for url in self.start_urls:
            yield scrapy.Request(
                url=url, callback=self.parse, headers=self.headers, dont_filter=True
            )

    def parse(self, response):
        """解析商品列表页，生成 ProductItem，并按需发起详情请求。"""
        page_no = response.meta.get("page_no", 1)
        products = response.css("ul#product-list > li.product")

        # 该站点偶发返回空的 200 响应，Scrapy 默认不会重试，这里手动补一次保护
        if not products:
            retry = response.meta.get("empty_retry", 0)
            if retry < 2:
                self.logger.warning(
                    "列表页为空，重试第 %d 次：%s", retry + 1, response.url
                )
                yield response.request.replace(
                    dont_filter=True,
                    meta={**response.meta, "empty_retry": retry + 1},
                )
            else:
                self.logger.warning("列表页多次为空，跳过：%s", response.url)
            return

        for product in products:
            classes = product.attrib.get("class", "").split()
            href = product.css(
                "a.woocommerce-LoopProduct-link::attr(href)"
            ).get() or product.css("a::attr(href)").get()
            if not href:
                continue
            detail_url = response.urljoin(href)

            if detail_url in self.seen_urls:
                self.duplicate_count += 1
                continue
            self.seen_urls.add(detail_url)

            price_raw = product.xpath(
                'normalize-space(.//span[contains(@class, "price")])'
            ).get(default="")

            item = ProductItem(
                product_name=product.css(
                    "h2.woocommerce-loop-product__title::text"
                ).get(default="").strip(),
                price=self._parse_price(price_raw),
                currency=self._parse_currency(price_raw),
                sku=product.xpath(
                    './/a[@data-product_sku]/@data-product_sku'
                ).get(default="").strip(),
                sku_status=self._parse_sku_status(classes),
                product_type=self._parse_product_type(classes),
                detail_url=detail_url,
            )

            self.item_count += 1
            if len(self.samples) < 5:
                self.samples.append(item)
                self._print_sample(item, len(self.samples))

            if self.detail and (
                not self.detail_limit or self.detail_requested < self.detail_limit
            ):
                self.detail_requested += 1
                yield scrapy.Request(
                    url=detail_url,
                    callback=self.parse_detail,
                    errback=self.parse_detail_error,
                    meta={"item": item},
                    headers=self.headers,
                )
                continue

            yield item

        next_page = response.css("a.next.page-numbers::attr(href)").get()
        if next_page and (not self.max_pages or page_no < self.max_pages):
            yield response.follow(
                next_page,
                callback=self.parse,
                headers=self.headers,
                meta={"page_no": page_no + 1},
            )

    def parse_detail(self, response):
        """解析详情页，补充详情字段，并按需生成变体 Item。"""
        item = response.meta["item"]

        if not response.css(
            "h1.product_title, #tab-description, table.woocommerce-product-attributes"
        ):
            retry = response.meta.get("detail_empty_retry", 0)
            if retry < 1:
                self.logger.warning("详情页为空，重试：%s", response.url)
                yield response.request.replace(
                    dont_filter=True,
                    meta={**response.meta, "detail_empty_retry": retry + 1},
                )
                return
            self.logger.warning("详情页多次为空，保留基础数据：%s", response.url)
            self.detail_failed += 1
            yield item
            return

        item["description"] = self._parse_description(response)
        item["category_path"] = self._parse_category_path(response)
        item["attributes"] = self._parse_attributes(response)
        item["stock_quantity"] = self._parse_stock_quantity(response)
        self.detail_success += 1
        yield item

        if item.get("product_type") == "variable":
            for variant in self._parse_variants(response, item):
                self.variant_count += 1
                yield variant

    def parse_detail_error(self, failure):
        """详情请求失败时保留基础商品数据。"""
        item = failure.request.meta.get("item")
        self.detail_failed += 1
        self.logger.warning("详情页请求失败：%s", failure.request.url)
        if item is not None:
            yield item

    @staticmethod
    def _parse_description(response):
        """提取详情页完整描述，缺失时回退到短描述。"""
        parts = response.css("#tab-description p::text").getall()
        if not parts:
            parts = response.css(
                ".woocommerce-product-details__short-description p::text"
            ).getall()
        text = " ".join(" ".join(parts).split())
        return text or None

    @staticmethod
    def _parse_category_path(response):
        """从 BreadcrumbList 或 posted_in 提取类目路径。"""
        for raw in response.css('script[type="application/ld+json"]::text').getall():
            try:
                data = json.loads(raw)
            except (TypeError, ValueError):
                continue

            if isinstance(data, dict):
                nodes = data.get("@graph", [data])
            elif isinstance(data, list):
                nodes = data
            else:
                continue
            if isinstance(nodes, dict):
                nodes = [nodes]

            for node in nodes:
                if not isinstance(node, dict) or node.get("@type") != "BreadcrumbList":
                    continue
                names = []
                for element in node.get("itemListElement", []):
                    if not isinstance(element, dict):
                        continue
                    item = element.get("item")
                    if isinstance(item, dict):
                        name = item.get("name")
                    elif isinstance(item, str):
                        name = item
                    else:
                        name = element.get("name")
                    if not name:
                        continue
                    name = ScrapingCourseSpider._clean_category_name(name)
                    if "|" in name:
                        name = name.split("|", 1)[0].strip()
                        if name:
                            names.append(name)
                        break
                    names.append(name)
                if names:
                    title = response.css(
                        "h1.product_title::text"
                    ).get(default="").strip()
                    if title and names[-1] == title:
                        names = names[:-1]
                    if names:
                        return " > ".join(names)

        category = response.css(".posted_in a::text").get()
        if not category:
            return None
        category = ScrapingCourseSpider._clean_category_name(category)
        return category.split("|", 1)[0].strip() or None

    @staticmethod
    def _clean_category_name(value):
        """多次 HTML 反转义并去除首尾空白。"""
        name = value
        for _ in range(3):
            decoded = html.unescape(name)
            if decoded == name:
                break
            name = decoded
        return name.strip()

    @staticmethod
    def _parse_attributes(response):
        """解析商品属性表，值为可选值数组。"""
        attributes = {}
        for row in response.css("table.woocommerce-product-attributes tr"):
            label = row.css("th::text").get(default="").strip()
            if not label:
                continue
            values = row.css("td ::text").getall()
            value = " ".join(" ".join(values).split())
            if value:
                attributes[label] = [
                    part.strip() for part in value.split(",") if part.strip()
                ]
        return attributes or None

    @staticmethod
    def _parse_stock_quantity(response):
        """从库存文本中解析简单商品库存数量。"""
        text = " ".join(response.css("p.stock ::text").getall())
        match = re.search(r"(\d+)\s+in stock", text, re.I)
        return int(match.group(1)) if match else None

    def _parse_variants(self, response, item):
        """解析 data-product_variations，过滤不可见或未激活变体。"""
        raw = response.xpath(
            '//form[contains(@class, "variations_form")]/@data-product_variations'
        ).get()
        if not raw:
            self.logger.warning("未找到变体 JSON：%s", response.url)
            return

        try:
            variations = json.loads(html.unescape(raw))
        except (TypeError, ValueError) as exc:
            self.logger.warning("变体 JSON 解析失败：%s（%s）", response.url, exc)
            return
        if not isinstance(variations, list):
            self.logger.warning("变体 JSON 不是列表：%s", response.url)
            return

        for variation in variations:
            if not isinstance(variation, dict):
                continue
            if not variation.get("variation_is_active", True):
                continue
            if not variation.get("variation_is_visible", True):
                continue

            variation_id = variation.get("variation_id")
            if variation_id is None:
                self.logger.warning("变体缺少 variation_id：%s", response.url)
                continue

            sku = variation.get("sku")
            variant_sku = (
                sku.strip() if isinstance(sku, str) and sku.strip() else None
            )

            image = variation.get("image")
            if isinstance(image, dict):
                image = image.get("src")
            elif not isinstance(image, str):
                image = None

            weight = variation.get("weight")
            weight = str(weight) if weight not in (None, "") else None

            yield ProductVariantItem(
                product_url=item["detail_url"],
                variation_id=str(variation_id),
                variant_sku=variant_sku,
                price=self._to_float(variation.get("display_price")),
                regular_price=self._to_float(
                    variation.get("display_regular_price")
                ),
                currency=item.get("currency") or "USD",
                is_in_stock=self._to_bool(variation.get("is_in_stock")),
                stock_quantity=self._parse_variant_stock_quantity(
                    variation.get("availability_html")
                ),
                min_qty=self._to_int(variation.get("min_qty")),
                max_qty=self._to_int(variation.get("max_qty")),
                attributes=self._normalize_variant_attributes(
                    variation.get("attributes")
                ),
                weight=weight,
                dimensions=variation.get("dimensions") or None,
                image=image,
            )

    @staticmethod
    def _normalize_variant_attributes(attributes):
        """规范化变体属性 key，值为具体规格字符串。"""
        if not isinstance(attributes, dict):
            return {}
        normalized = {}
        for key, value in attributes.items():
            name = ScrapingCourseSpider._normalize_attribute_key(key)
            if name:
                normalized[name] = value
        return normalized

    @staticmethod
    def _normalize_attribute_key(key):
        """去掉 attribute_ 或 pa_ 前缀并转成可读标题。"""
        key = key.removeprefix("attribute_")
        key = key.removeprefix("pa_")
        return key.replace("_", " ").replace("-", " ").strip().title()

    @staticmethod
    def _parse_variant_stock_quantity(value):
        """从 availability_html 解析变体库存数量。"""
        text = re.sub(r"<[^>]+>", " ", html.unescape(value or ""))
        match = re.search(r"(\d+)\s+in stock", text, re.I)
        return int(match.group(1)) if match else None

    @staticmethod
    def _to_float(value):
        """把值安全转换为 float，失败返回 None。"""
        if value in (None, ""):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _to_int(value):
        """把值安全转换为 int，失败返回 None。"""
        if value in (None, ""):
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _to_bool(value):
        """把值转换为 bool，None 保持 None。"""
        if value is None:
            return None
        return bool(value)

    @staticmethod
    def _parse_price(value):
        """从价格文本中提取第一个数字并转换为 float。"""
        match = re.search(r"[\d,]+(?:\.\d+)?", value)
        if not match:
            return None
        return float(match.group(0).replace(",", ""))

    def _parse_currency(self, value):
        """根据货币符号推断币种，默认 USD。"""
        for symbol, code in self.CURRENCY_SYMBOLS.items():
            if symbol in value:
                return code
        return "USD"

    @staticmethod
    def _parse_sku_status(classes):
        """根据 class 判断商品库存状态。"""
        if "outofstock" in classes:
            return "Out of stock"
        if "instock" in classes:
            return "In stock"
        return "Unknown"

    @staticmethod
    def _parse_product_type(classes):
        """根据 class 判断 simple 或 variable。"""
        for css_class in classes:
            if css_class.startswith("product-type-"):
                return css_class.removeprefix("product-type-")
        return "unknown"

    @staticmethod
    def _print_sample(item, index):
        """打印一条列表页样本，便于人工观察。"""
        price = f"{item['price']:.2f}" if item["price"] is not None else "N/A"
        print(
            f"[样本 {index}] 商品：{item['product_name']} | "
            f"价格：{price} {item['currency']} | "
            f"SKU：{item['sku']} | "
            f"状态：{item['sku_status']} | "
            f"类型：{item['product_type']} | "
            f"链接：{item['detail_url']}"
        )

    def closed(self, reason):
        """爬虫结束时打印抓取、去重、详情和变体统计。"""
        print(
            f"\n[scrapingcourse] 抓取商品：{self.item_count}，"
            f"去重跳过：{self.duplicate_count}，样本展示：{len(self.samples)}，"
            f"详情请求：{self.detail_requested}，"
            f"成功：{self.detail_success}，失败：{self.detail_failed}，"
            f"变体：{self.variant_count}"
        )
