"""IT之家列表页、详情页和评分解析测试。"""

from scrapy.http import Request

from scrapy_lab.items import IthomeItem
from scrapy_lab.spiders.ithome_spider import IthomeSpider

LIST_URL = "https://www.ithome.com/list/2026-11-10.html"
DETAIL_URL = "https://www.ithome.com/1/000/001.htm"


def test_parse_list_filters_date_lapin_and_duplicates(load_fixture, make_response):
    response = make_response(load_fixture("ithome_list.html"), LIST_URL)
    spider = IthomeSpider(date="2026-11-10", limit=10)

    results = list(spider.parse(response))
    requests = [item for item in results if isinstance(item, Request)]

    assert len(requests) == 1
    assert requests[0].url == DETAIL_URL
    assert requests[0].callback == spider.parse_detail
    assert spider.list_count == 1
    assert spider.detail_count == 1


def test_parse_list_respects_limit(load_fixture, make_response):
    response = make_response(load_fixture("ithome_list.html"), LIST_URL)
    spider = IthomeSpider(date="2026-11-10", limit=0)

    results = list(spider.parse(response))
    requests = [item for item in results if isinstance(item, Request)]

    assert len(requests) == 1


def test_parse_detail_extracts_fields_and_media(load_fixture, make_response):
    response = make_response(
        load_fixture("ithome_detail.html"),
        DETAIL_URL,
        meta={"list_url": DETAIL_URL},
    )
    spider = IthomeSpider(date="2026-11-10")

    results = list(spider.parse_detail(response))
    requests = [item for item in results if isinstance(item, Request)]

    assert len(requests) == 1
    assert requests[0].url == "https://dyn.ithome.com/grade/12345"

    item = requests[0].meta["item"]
    assert item["url"] == DETAIL_URL
    assert item["title"] == "Test News Title"
    assert item["publish_time"] == "2026-11-10 10:00:00"
    assert item["source"] == "Example Source"
    assert item["author"] == "Alice"
    assert item["content"] == "First paragraph.\nSecond paragraph with link."
    assert item["images"] == ["https://www.ithome.com/img/a.jpg"]
    assert item["videos"] == ["https://player.example/video"]
    assert item["article_value"] is None
    assert item["rating_count"] is None


def test_parse_grade(make_response):
    response = make_response(
        """
        <html><body>
          <script>
            var gradestr = '<span class="ss">4.5</span><span class="m">123 人评分</span>';
          </script>
        </body></html>
        """,
        "https://dyn.ithome.com/grade/12345",
    )
    item = {
        "url": DETAIL_URL,
        "title": "Test News Title",
        "publish_time": "2026-11-10 10:00:00",
        "source": "Example Source",
        "author": "Alice",
        "content": "content",
        "images": [],
        "videos": [],
        "article_value": None,
        "rating_count": None,
    }
    response.meta["item"] = item

    spider = IthomeSpider(date="2026-11-10")
    results = list(spider.parse_grade(response))

    assert len(results) == 1
    assert isinstance(results[0], IthomeItem)
    assert results[0]["article_value"] == 4.5
    assert results[0]["rating_count"] == 123
