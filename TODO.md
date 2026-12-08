# TODO / 演进路线

当前项目定位为个人练习项目，采用“由浅入深、先稳定后扩展”的策略。

结构分三层：

- **项目级**：多个站点共用的能力
- **站点级**：单个站点自己的优化
- **长期方向**：规模化后再评估的方向

---

## 项目级

### 已完成

- [x] 数据质量检查脚本 `scripts/check_scrapingcourse.py`
- [x] IT之家数据质量检查脚本 `scripts/check_ithome.py`
- [x] SQLite 备份脚本 `scripts/backup_db.py`
- [x] 商品/变体/价格历史检查
- [x] README / docs / TODO 文档整理
- [x] 本地学习笔记 `LEARNING.local.md`（不提交）
- [x] pytest 测试体系（解析、Pipeline、价格历史、IT之家基础）
- [x] GitHub Actions 最小 CI（compileall + pytest）
- [x] Docker 多爬虫入口改造
  - [x] 从固定 ithome 改为通用入口
  - [x] 支持 scrapingcourse
- [x] Docker build CI（docker build + scrapy list + 时区检查，已验证）

### 待办

- [ ] Scrapy 2.19 弃用警告迁移（升级 Scrapy 前必须完成）
  - [ ] Pipeline / Middleware 去掉必填 `spider` 参数，改为保存 crawler 并使用 `crawler.spider`
  - [ ] IT之家 `FEED_URI` / `FEED_FORMAT` 迁移到 `FEEDS`
  - [ ] 验证 JSONL 输出路径、Pipeline 行为和测试结果不变
- [ ] 价格历史保留与清理策略
- [ ] 价格历史异常变化告警
- [ ] 扩展测试
  - [ ] backup / check 脚本测试
  - [ ] 覆盖率报告
  - [ ] 更多 IT之家详情测试
- [x] 定时任务工程化
  - [x] cron / systemd timer
  - [x] flock 防并发
  - [x] 日志与失败重试
- [ ] 监控与告警
  - [ ] 任务成功/失败
  - [ ] 采集条数
  - [ ] 磁盘与数据库大小
- [ ] 备份自动化
  - [ ] 定时备份
  - [ ] 保留策略
  - [ ] 备份恢复演练
- [ ] 价格变化报表
- [ ] 项目运行手册沉淀

---

## 站点级

### IT之家

#### 已完成

- [x] 按日页面采集
- [x] 日期过滤
- [x] 排除 lapin 购物链接
- [x] 详情页
- [x] 评分采集
- [x] JSONL 输出
- [x] Docker 运行

#### 待办

- [ ] JSONL schema 版本标记
- [x] 采集结果校验（文件存在、行数大于 0）
- [ ] 跨次运行去重策略
- [x] IT之家定时任务
- [x] 数据质量脚本（新闻侧）
- [ ] 是否迁入 SQLite 的评估

---

### ScrapingCourse

#### 已完成

- [x] 列表页解析
- [x] 分页
- [x] URL 去重
- [x] 详情页
- [x] 商品表 `scrapingcourse_products`
- [x] 变体表 `scrapingcourse_variants`
- [x] 价格/库存历史表 `scrapingcourse_price_history`
- [x] 幂等 upsert
- [x] 详情字段 COALESCE 防覆盖
- [x] 商品/变体数据质量检查
- [x] 价格历史检查
- [x] 手动全量采集验证

#### 待办

- [ ] 变体生命周期 / 软删除
- [ ] 价格历史保留与清理
- [ ] 价格变化告警
- [ ] 价格历史可视化
- [ ] 评论表（站点有数据时）
- [ ] 店铺表（站点有数据时）
- [x] Docker 支持
- [ ] 定时采集
- [ ] Redis 缓存最新状态（仅多实例时评估）
- [ ] SCD / CDC 进阶方案（仅规模化时评估）

---

## 长期方向

- [ ] RabbitMQ 任务解耦
- [ ] Redis 缓存/去重/锁
- [ ] Kafka 大规模数据流
- [ ] Parquet / DuckDB 分析层
- [ ] Airflow / Prefect / Dagster 调度
- [ ] 云服务器部署与运维
- [ ] Prometheus / Grafana 或轻量监控
- [ ] 多站点配置化
- [ ] 代理池与限速策略
- [ ] 多架构镜像与漏洞扫描

---

## 原则

- 先保证采集稳定和数据可用，再考虑消息队列和分布式。
- 不以“技术栈数量”为目标，以实际业务体量为准。
- 每引入一个组件，都要说明它解决的问题、失败后的降级方式和运维成本。
- 练习站数据有限，不为了凑字段而添加无意义数据。
