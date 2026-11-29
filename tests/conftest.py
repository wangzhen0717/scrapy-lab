import logging
from pathlib import Path

import pytest
from scrapy.http import HtmlResponse, Request

FIXTURES_DIR = Path(__file__).parent / "fixtures"


class FakeSpider:
    name = "scrapingcourse"
    logger = logging.getLogger("tests")


@pytest.fixture
def fake_spider():
    return FakeSpider()


@pytest.fixture
def load_fixture():
    def _load(name):
        return (FIXTURES_DIR / name).read_text(encoding="utf-8")

    return _load


@pytest.fixture
def make_response():
    def _make(html, url="https://example.com/", meta=None):
        request = Request(url, meta=meta or {})
        return HtmlResponse(
            url=url,
            body=html.encode("utf-8"),
            encoding="utf-8",
            request=request,
        )

    return _make
