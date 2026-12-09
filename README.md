# Scrapy Lab

基于 [Scrapy](https://scrapy.org/) 的个人数据采集练习项目，包含新闻资讯和电商两个模块：

- **新闻资讯**：按日采集 IT之家新闻，输出 JSON Lines。
- **电商**：采集 ScrapingCourse 商品、详情与变体，写入 SQLite，并记录价格/库存历史。

项目定位是个人练习，重点在数据建模、幂等入库、失败重试、数据质量和运维闭环，而不是生产级电商风控对抗。

## 功能亮点

- IT之家按日新闻采集，支持日期筛选、详情页、评分和广告/购物链接过滤。
- ScrapingCourse 商品列表、分页、详情页和变体采集。
- SQLite 商品表、变体表、价格/库存历史表。
- 幂等 upsert，支持重复运行。
- 空响应重试、超时重试和 AutoThrottle 节流。
- IT之家 JSONL 数据质量检查脚本。
- 商品/变体/价格历史数据质量检查脚本。
- SQLite 备份脚本，支持完整性检查和保留策略。
- Docker 镜像构建优化：国内 apt/PyPI 镜像、仅 wheel、固定时区。

## 技术栈

| 组件 | 说明 |
| --- | --- |
| Python | 容器内 `python:3.12-slim`；本地开发 3.10+ |
| Scrapy | `scrapy==2.19.0` |
| 数据存储 | IT之家 JSON Lines；ScrapingCourse SQLite |
| 数据库 | `data/scrapy_lab.db` |
| 部署 | Docker（支持 ithome / scrapingcourse） |
| 调度 | 宿主机 cron / systemd timer（容器内不安装 cron） |

## 项目结构

```text
scrapy-lab/
├── Dockerfile
├── .dockerignore
├── .gitignore
├── requirements.txt
├── requirements-dev.txt
├── pytest.ini
├── scrapy.cfg
├── README.md
├── TODO.md
├── .github/workflows/ci.yml
├── docs/
│   ├── news_spiders.md
│   └── ecommerce_spiders.md
├── tests/
│   ├── conftest.py
│   ├── fixtures/
│   ├── test_ithome_parsing.py
│   ├── test_price_history.py
│   ├── test_scrapingcourse_parsing.py
│   └── test_scrapingcourse_pipelines.py
├── scripts/
│   ├── check_ithome.py
│   ├── check_scrapingcourse.py
│   └── backup_db.py
├── deploy/
│   ├── run_ithome.sh
│   ├── backup_db.sh
│   ├── run_scrapingcourse_manual.sh
│   ├── logrotate.conf
│   ├── crontab.example
│   └── README.md
├── data/                       # 采集结果、SQLite、备份（不纳入版本控制）
└── scrapy_lab/
    ├── settings.py
    ├── items.py
    ├── pipelines.py
    ├── middlewares.py
    ├── utils/
    └── spiders/
        ├── ithome_spider.py
        └── scrapingcourse_spider.py
```

## 快速开始

> 以下命令以 Linux / WSL 环境为准。

### 1. 本地环境

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 运行新闻采集

```bash
# 采集指定日期
scrapy crawl ithome -a date=2026-11-10

# 默认采集当天
scrapy crawl ithome

# 限制详情页条数
scrapy crawl ithome -a date=2026-11-10 -a limit=10
```

输出：

```text
data/ithome_<YYYY-MM-DD>.jsonl
```

### 3. 运行电商采集

```bash
# 列表页 + 分页
scrapy crawl scrapingcourse -a max_pages=1

# 详情页小样本
scrapy crawl scrapingcourse -a max_pages=1 -a detail=1 -a detail_limit=7

# 全量详情 + 变体
scrapy crawl scrapingcourse -a detail=1
```

输出写入：

```text
data/scrapy_lab.db
```

### 4. Docker

镜像入口是通用的 `scrapy crawl`，默认 spider 为 ithome：

```dockerfile
ENTRYPOINT ["scrapy", "crawl"]
CMD ["ithome"]
```

构建：

```bash
docker build --progress=plain -t scrapy-lab:latest .
```

运行：

```bash
# 默认运行 ithome
docker run --rm \
  -v "$(pwd)/data:/app/data" \
  --user "$(id -u):$(id -g)" \
  scrapy-lab:latest

# 指定日期运行 ithome
docker run --rm \
  -v "$(pwd)/data:/app/data" \
  --user "$(id -u):$(id -g)" \
  scrapy-lab:latest ithome -a date=2026-11-10

# 运行电商爬虫
docker run --rm \
  -v "$(pwd)/data:/app/data" \
  --user "$(id -u):$(id -g)" \
  scrapy-lab:latest scrapingcourse -a max_pages=1 -a detail=1 -a detail_limit=7
```

注意：旧写法 `scrapy-lab:latest -a date=...` 需要改成 `scrapy-lab:latest ithome -a date=...`。

时区验证：

```bash
docker run --rm --entrypoint python scrapy-lab:latest \
  -c "from datetime import datetime; print(datetime.now())"
```

## 数据存储概览

### IT之家

- 格式：JSON Lines
- 路径：`data/ithome_<YYYY-MM-DD>.jsonl`
- 字段：`url`、`title`、`publish_time`、`source`、`author`、`content`、`images`、`videos`、`article_value`、`rating_count`

### ScrapingCourse

SQLite 数据库：`data/scrapy_lab.db`

| 表 | 用途 |
| --- | --- |
| `scrapingcourse_products` | 商品主数据 |
| `scrapingcourse_variants` | 多规格变体 |
| `scrapingcourse_price_history` | 价格/库存变化历史 |

详细字段见 [docs/ecommerce_spiders.md](docs/ecommerce_spiders.md)。

## 数据质量与备份

### 数据质量检查

```bash
# IT之家：检查按日 JSONL
.venv/bin/python scripts/check_ithome.py --date 2026-12-06

# 电商：检查 SQLite 商品、变体和价格历史
.venv/bin/python scripts/check_scrapingcourse.py
```

IT之家检查脚本会检查文件是否存在、是否为空、JSON 是否合法、条数是否低于阈值，以及 URL、标题、正文等关键字段。电商检查脚本会输出“需要关注”和“需人工确认”两类信息。

### 数据库备份

```bash
.venv/bin/python scripts/backup_db.py
.venv/bin/python scripts/backup_db.py --label before_full_variants
.venv/bin/python scripts/backup_db.py --keep 3
```

默认备份到：

```text
data/backups/
```

备份脚本使用 SQLite backup API，并执行 `integrity_check`。

## 测试与 CI

安装测试依赖：

```bash
pip install -r requirements-dev.txt
```

运行测试：

```bash
python -m pytest
```

测试覆盖商品/变体解析、Pipeline 幂等、价格历史和 IT之家基础解析，全部离线运行，不访问真实站点。

CI 配置：

```text
.github/workflows/ci.yml
```

在 push / PR 到 `main` 时自动执行：

- 安装依赖
- `compileall`
- `pytest`

在 push 到 `main` 或手动触发时，额外执行：

- `docker build`
- 镜像内 `scrapy list`
- 入口帮助检查
- 时区检查

## 文档导航

- [新闻资讯模块](docs/news_spiders.md)
- [电商模块](docs/ecommerce_spiders.md)
- [服务器部署脚本模板](deploy/README.md)
- [后续演进路线](TODO.md)

## 已知限制

- ScrapingCourse 是练习站，不是真实运营电商站，不能真实下单。
- 没有变体生命周期/软删除。
- 价格历史暂无告警、可视化和自动清理。
- 暂无评论表、店铺表。
- IT之家已配置宿主机 cron；暂无监控告警。

## 合规与免责声明

本项目仅用于学习与研究。请遵守目标网站的 `robots.txt`、服务条款及相关法律法规，合理控制抓取频率，不得将采集数据用于商业用途或侵犯他人权益。
