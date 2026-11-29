# 电商类爬虫

当前包含 ScrapingCourse Ecommerce 商品与变体采集模块。

## ScrapingCourse

### 站点说明

ScrapingCourse Ecommerce 是用于学习爬虫的练习站，不是真实运营的电商网站：

- 不能真实下单购买
- 数据结构模仿 WooCommerce
- 价格和库存相对稳定
- 没有真实促销、支付和物流流程
- 反爬很弱

它适合练习列表页、分页、详情页、变体 JSON、SKU、库存和数据库建模，但不适合练习真实电商风控。

### 使用方式

```bash
# 列表页 + 分页
scrapy crawl scrapingcourse -a max_pages=1

# 详情页小样本
scrapy crawl scrapingcourse -a max_pages=1 -a detail=1 -a detail_limit=7

# 全量详情 + 变体
scrapy crawl scrapingcourse -a detail=1

# Docker
docker run --rm \
  -v "$(pwd)/data:/app/data" \
  --user "$(id -u):$(id -g)" \
  scrapy-lab:latest scrapingcourse -a max_pages=1 -a detail=1 -a detail_limit=7
```

参数：

| 参数 | 说明 |
| --- | --- |
| `max_pages` | 最多抓多少列表页，0 表示全部 |
| `detail` | 1 表示开启详情页 |
| `detail_limit` | 最多请求多少个详情页，0 表示不限 |

### 数据存储

数据库：

```text
data/scrapy_lab.db
```

表：

| 表 | 用途 |
| --- | --- |
| `scrapingcourse_products` | 商品主数据 |
| `scrapingcourse_variants` | 多规格变体 |
| `scrapingcourse_price_history` | 价格/库存变化历史 |

### 商品字段

| 字段 | 说明 |
| --- | --- |
| `detail_url` | 详情页 URL，主键 |
| `product_name` | 商品名称 |
| `price` | 父商品价格 |
| `currency` | 币种 |
| `sku` | 父商品 SKU |
| `sku_status` | 列表页库存状态 |
| `product_type` | `simple` / `variable` |
| `description` | 描述纯文本 |
| `category_path` | 面包屑类目路径 |
| `attributes` | 可选属性，值为数组 |
| `stock_quantity` | 简单商品库存数量 |
| `crawled_at` | 入库时间 |

### 变体字段

| 字段 | 说明 |
| --- | --- |
| `product_url` | 父商品 URL |
| `variation_id` | 变体 ID |
| `variant_sku` | 变体 SKU |
| `price` | 变体价格 |
| `regular_price` | 变体原价 |
| `currency` | 币种 |
| `is_in_stock` | 是否有货 |
| `stock_quantity` | 库存数量 |
| `min_qty` | 最少购买数量 |
| `max_qty` | 最多购买数量 |
| `attributes` | 具体规格，值为字符串 |
| `weight` | 原始重量 |
| `dimensions` | 原始尺寸 |
| `image` | 变体图片 |
| `crawled_at` | 入库时间 |

主键：

```text
(product_url, variation_id)
```

### 价格历史字段

| 字段 | 说明 |
| --- | --- |
| `id` | 自增 ID |
| `product_url` | 父商品 URL |
| `variation_id` | 变体 ID；简单商品为 NULL |
| `sku` | 父 SKU 或变体 SKU |
| `price` | 当时价格 |
| `regular_price` | 当时原价 |
| `currency` | 币种 |
| `is_in_stock` | 当时是否有货 |
| `stock_quantity` | 当时库存数量 |
| `state_hash` | 状态指纹 |
| `recorded_at` | 记录时间 |

规则：

- 简单商品记录商品级历史。
- 可变商品只记录变体级历史。
- 只记录变化，不记录每次全量快照。
- `state_hash` 存在 SQLite 中，不引入 Redis。

### 采集流程

```text
列表页
  ↓
分页
  ↓
商品基础字段
  ↓
详情页（可选）
  ↓
描述 / 类目 / 属性 / 库存
  ↓
变体 JSON
  ↓
ProductsSQLitePipeline
VariantsSQLitePipeline
PriceHistorySQLitePipeline
  ↓
SQLite
```

### 关键设计

- **为什么用 SQLite**：需要查询、更新、幂等和关联，JSONL 不适合。
- **为什么商品和变体分表**：父商品和具体 SKU 是不同粒度。
- **为什么 `attributes` 商品用数组、变体用字符串**：商品是可选值集合，变体是具体组合。
- **为什么详情字段用 `COALESCE`**：只跑列表时不能把已有详情覆盖成 NULL。
- **为什么只记录 active/visible 变体**：避免把不可售变体当作正常商品。
- **为什么 `weight` / `dimensions` 保留原始值**：站点单位不明确，先不做换算。
- **为什么价格历史只记变化**：避免历史表按全量反复膨胀。

### 数据质量检查

```bash
.venv/bin/python scripts/check_scrapingcourse.py
```

检查：

- 商品数量、类型、库存状态、价格
- 重复 URL / SKU
- 类目和属性格式
- 变体数量、孤儿变体、空字段
- 价格历史连续性、孤儿历史、与当前状态一致性

### 当前全量结果

以 2026-11-22 全量运行为例：

- 商品：188
- 变体：1809
- 变体覆盖父商品：144
- 价格历史：1853
  - 商品级：44
  - 变体级：1809

### 已知正常现象

- 可变商品父级 `stock_quantity` 为 NULL，因为库存数量在变体中。
- 父商品 `Out of stock` 但变体有货，属于列表父级状态与变体状态不一致。
- `Erika Running Short` 的 15 个变体属性为空字典，是站点本身没有规格属性。
- 所有变体 `weight` 为空、`dimensions` 为空对象，是站点数据。
- 价格历史当前没有重复连续状态，也没有与当前状态不一致。

### 备份

```bash
.venv/bin/python scripts/backup_db.py --label after_full_run
```

默认备份到 `data/backups/`，使用 SQLite backup API 并执行完整性检查。

### 已知限制

- 没有变体生命周期/软删除。
- 价格历史没有告警、可视化和自动清理。
- 没有评论表、店铺表。
- 当前站点是练习站，不能真实下单。
- 暂无定时任务和监控告警。

### FAQ

**为什么父商品 `stock_quantity` 是 NULL？**

父商品没有统一库存数量，库存数量在变体上。

**为什么父商品 Out of stock，但变体有货？**

列表页父级状态和变体状态可能不一致，变体数据更精确。

**`data-product_sku` 在哪里？**

在列表页商品卡片的按钮上，是 HTML 属性。浏览器普通 `Ctrl+F` 搜不到属性，需要在 DevTools 或源码里看。

**为什么不用 Redis 存状态指纹？**

当前是单进程、SQLite 足够；Redis 只适合以后多实例或分布式场景。

**为什么没有评论和店铺数据？**

当前练习站没有这类数据，暂不为了凑字段而添加。
