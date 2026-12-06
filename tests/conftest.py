"""pytest 共享 fixture 和测试辅助函数。"""

import logging
from pathlib import Path

import pytest
from scrapy.http import HtmlResponse, Request

FIXTURES_DIR = Path(__file__).parent / "fixtures"


class FakeSpider:
    """测试用最小 Spider，只提供 name 和 logger。"""

    name = "scrapingcourse"
    logger = logging.getLogger("tests")


@pytest.fixture
def fake_spider():
    """返回一个假的 Spider 实例，供 Pipeline 测试使用。"""
    return FakeSpider()


@pytest.fixture
def load_fixture():
    """返回读取 tests/fixtures 下 HTML 文件的函数。"""

    def _load(name):
        return (FIXTURES_DIR / name).read_text(encoding="utf-8")

    return _load


@pytest.fixture
def make_response():
    """返回构造 Scrapy HtmlResponse 的函数，避免测试访问网络。"""

    def _make(html, url="https://example.com/", meta=None):
        request = Request(url, meta=meta or {})
        return HtmlResponse(
            url=url,
            body=html.encode("utf-8"),
            encoding="utf-8",
            request=request,
        )

    return _make
