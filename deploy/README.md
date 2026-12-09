# 服务器部署脚本模板

本目录存放服务器侧通用脚本模板，不包含真实 IP、密码、Token 或实际 crontab。

## 脚本说明

| 文件 | 用途 |
| --- | --- |
| `run_ithome.sh` | IT之家每日采集、检查、JSONL 备份，保留 10 天 |
| `backup_db.sh` | SQLite 备份，默认保留最近 5 份 |
| `run_scrapingcourse_manual.sh` | 电商手动全量、检查、SQLite 备份 |
| `logrotate.conf` | 日志轮转示例 |
| `crontab.example` | cron 示例 |

脚本会自动识别自己位于项目根目录还是 `deploy/` 目录。部署时把 `.sh` 文件复制到项目根目录即可。

## 设置镜像

脚本不写死镜像 tag，运行前必须传入 `IMAGE`：

```bash
IMAGE=scrapy-lab:YYYYMMDD /opt/<project>/run_ithome.sh
```

使用 cron 时，把 `IMAGE` 写在 crontab 顶部：

```cron
IMAGE=scrapy-lab:YYYYMMDD
10 0 * * * /opt/<project>/run_ithome.sh
```

## 部署示例

```bash
sudo mkdir -p /opt/<project>/{data,backups,logs}

sudo cp deploy/*.sh /opt/<project>/
sudo chmod +x /opt/<project>/*.sh

sudo cp deploy/logrotate.conf /etc/logrotate.d/<project>
```

然后按实际目录替换 `logrotate.conf` 中的 `<project>`。

## 手动验证

```bash
IMAGE=scrapy-lab:YYYYMMDD /opt/<project>/run_ithome.sh
tail -f /opt/<project>/logs/ithome_*.log
```

电商全量：

```bash
IMAGE=scrapy-lab:YYYYMMDD /opt/<project>/run_scrapingcourse_manual.sh
```

## 检查与备份行为

- IT之家：采集成功后，用镜像内 `scripts/check_ithome.py` 检查，默认最少 50 条。
- IT之家备份：`/opt/<project>/backups/ithome/ithome_<日期>.jsonl.gz`，保留 10 天。
- 电商：检查 SQLite 后调用 `backup_db.sh`，备份到 `/opt/<project>/backups/`，保留 5 份。

## 注意

- 脚本不会提交真实服务器信息。
- 不要提交 `data/`、`backups/`、日志、Token 或私钥。
- 使用 `logrotate -d` 先检查配置，再正式启用。
