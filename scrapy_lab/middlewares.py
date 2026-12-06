"""Scrapy 下载中间件。

当前只包含随机 User-Agent 中间件，用于降低被目标站点识别的概率。
"""

import random


# 可选的浏览器 User-Agent 列表，由中间件随机选择
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.1 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
]


class RandomUserAgentMiddleware:
    """为每个请求随机设置 User-Agent。"""

    def __init__(self, user_agents=None):
        """初始化 User-Agent 列表；未传入时使用默认列表。"""
        self.user_agents = user_agents or USER_AGENTS

    @classmethod
    def from_crawler(cls, crawler):
        """从 Scrapy 配置读取 USER_AGENT_LIST，未配置时使用默认列表。"""
        user_agents = crawler.settings.getlist("USER_AGENT_LIST") or USER_AGENTS
        return cls(user_agents=user_agents)

    def process_request(self, request, spider):
        """在请求发出前随机写入一个 User-Agent。"""
        request.headers["User-Agent"] = random.choice(self.user_agents)
