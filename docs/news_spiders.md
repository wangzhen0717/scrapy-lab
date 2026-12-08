# 新闻资讯类爬虫

当前包含 IT之家（ITHome）新闻采集模块。

## IT之家

### 数据源

使用按日页面：

```text
https://www.ithome.com/list/YYYY-MM-DD.html
```

不使用首页的 5 个新闻页，因为首页只覆盖最近一段时间，无法保证当天全量。

站点在凌晨 01:00–05:59 基本没有新闻发布，因此按日页面可以覆盖当天的完整列表。

### 使用方式

```bash
# 采集指定日期
scrapy crawl ithome -a date=2026-11-10

# 默认采集当天
scrapy crawl ithome

# 限制进入详情页的条数，便于调试
scrapy crawl ithome -a date=2026-11-10 -a limit=10

# Docker
docker run --rm \
  -v "$(pwd)/data:/app/data" \
  --user "$(id -u):$(id -g)" \
  scrapy-lab:latest ithome -a date=2026-11-10
```

### 输出

```text
data/ithome_<YYYY-MM-DD>.jsonl
```

同一天重复运行会覆盖为最新完整快照。

### 字段

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `url` | string | 新闻链接 |
| `title` | string | 标题 |
| `publish_time` | string | 发布时间 |
| `source` | string | 来源媒体 |
| `author` | string | 作者 |
| `content` | string | 正文纯文本 |
| `images` | array | 正文图片 URL 列表 |
| `videos` | array | 正文视频 URL 列表 |
| `article_value` | number \| null | 文章评分 |
| `rating_count` | number \| null | 评分人数 |

### 采集流程

```text
按日页面
  ↓
解析列表商品/新闻条目
  ↓
按目标日期过滤
  ↓
排除 lapin.ithome.com 购物链接
  ↓
按详情 URL 去重
  ↓
请求详情页
  ↓
请求评分接口
  ↓
写入 JSONL
```

### 配置

关键配置在 `scrapy_lab/spiders/ithome_spider.py` 的 `custom_settings`：

- `FEED_URI`：`data/ithome_%(date)s.jsonl`
- `FEED_FORMAT`：`jsonlines`
- `FEED_EXPORT_ENCODING`：`utf-8`
- `FEED_URI_PARAMS`：注入 `date`

### 数据完整性

- 已结束日期：页面覆盖当天从首条到末条的完整列表。
- 当天：页面会实时更新为“截至目前”的完整快照。
- 跨日推广条目会按发布时间过滤。
- 购物链接会被排除，只保留新闻正文。

### 数据质量检查

```bash
python3 scripts/check_ithome.py --date 2026-12-06
```

检查内容：

- JSONL 文件是否存在
- 文件是否为空
- 是否是合法 JSON
- 条数是否低于阈值
- URL 是否重复
- `url` / `title` / `publish_time` / `content` 是否为空

### 已知限制

- IT之家仍使用 JSONL，尚未迁入 SQLite。
- IT之家已配置宿主机 cron，每天采集前一天数据。
- 暂无失败告警。

### FAQ

**为什么不用首页 5 页？**

首页 5 页是最近新闻的滚动窗口，容量有限，不能保证当天全部新闻。

**为什么凌晨数据少？**

站点在凌晨基本没有发布，按日页面就是当天从首条到末条的记录。

**为什么输出 JSONL？**

新闻按天形成快照，JSONL 简单、可追加、便于归档。电商模块需要查询和更新，所以使用 SQLite。
