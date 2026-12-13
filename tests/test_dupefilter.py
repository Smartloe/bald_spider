import asyncio
from types import SimpleNamespace

from bald_spider import Request, Response
from bald_spider.core.downloader import DownloaderBase
from bald_spider.core.dupefilter import MemoryDupeFilter
from bald_spider.crawler import Crawler
from bald_spider.middleware.retry import Retry
from bald_spider.settings.settings_manager import SettingsManager
from bald_spider.spider import Spider


def _response(request, status_code=200):
    return Response(request.url, request=request, headers={}, body=b"", status_code=status_code)


def _settings(**values):
    return SettingsManager(
        {
            "LOG_LEVEL": "CRITICAL",
            "STATS_DUMP": False,
            "INTERVAL": 100,
            "DOWNLOADER": _CountingDownloader,
            **values,
        }
    )


class _CountingDownloader(DownloaderBase):
    calls = []

    async def download(self, request):
        type(self).calls.append(request)
        return _response(request)


class _DuplicateSpider(Spider):
    start_urls = ["http://example.invalid/", "http://example.invalid/"]

    async def parse(self, response):
        return None


class _RetryParseSpider(Spider):
    start_urls = ["http://example.invalid/"]

    async def parse(self, response):
        return None


class _FlakyDownloader(DownloaderBase):
    calls = 0

    async def download(self, request):
        type(self).calls += 1
        status_code = 500 if type(self).calls == 1 else 200
        return _response(request, status_code=status_code)


def test_memory_dupefilter_fingerprints_method_url_and_body():
    crawler = SimpleNamespace(settings=SettingsManager({"LOG_LEVEL": "CRITICAL"}))
    dupefilter = MemoryDupeFilter(crawler)

    assert dupefilter.request_seen(Request("http://example.invalid/")) is False
    assert dupefilter.request_seen(Request("http://example.invalid/")) is True
    # 不同方法 / 不同请求体不是同一个请求。
    assert dupefilter.request_seen(Request("http://example.invalid/", method="POST")) is False
    assert dupefilter.request_seen(Request("http://example.invalid/", method="POST", body="a=1")) is False
    assert dupefilter.request_seen(Request("http://example.invalid/", method="POST")) is True
    # 字节与字符串请求体等价。
    assert dupefilter.request_fingerprint(Request("http://example.invalid/", body="a=1")) == (
        dupefilter.request_fingerprint(Request("http://example.invalid/", body=b"a=1"))
    )


def test_repeated_request_is_filtered_by_default():
    _CountingDownloader.calls = []
    crawler = Crawler(_DuplicateSpider, _settings())

    asyncio.run(asyncio.wait_for(crawler.crawl(), timeout=5))

    assert len(_CountingDownloader.calls) == 1
    assert crawler.stats.get_value("response_received_count") == 1
    assert crawler.stats.get_value("dupefilter/filtered") == 1


def test_dupefilter_can_be_disabled():
    _CountingDownloader.calls = []
    crawler = Crawler(_DuplicateSpider, _settings(DUPEFILTER_ENABLED=False))

    asyncio.run(asyncio.wait_for(crawler.crawl(), timeout=5))

    assert len(_CountingDownloader.calls) == 2
    assert crawler.stats.get_value("dupefilter/filtered") is None


class _DontFilterSpider(Spider):
    start_urls = ["http://example.invalid/"]

    async def parse(self, response):
        if not response.meta.get("again"):
            yield Request(response.url, callback=self.parse, meta={"again": True}, dont_filter=True)


def test_dont_filter_request_bypasses_dupefilter():
    _CountingDownloader.calls = []
    crawler = Crawler(_DontFilterSpider, _settings())

    asyncio.run(asyncio.wait_for(crawler.crawl(), timeout=5))

    assert len(_CountingDownloader.calls) == 2
    assert crawler.stats.get_value("response_received_count") == 2
    assert crawler.stats.get_value("dupefilter/filtered") is None


def test_retry_request_is_not_filtered_by_dupefilter():
    _FlakyDownloader.calls = 0
    settings = SettingsManager(
        {
            "LOG_LEVEL": "CRITICAL",
            "STATS_DUMP": False,
            "INTERVAL": 100,
            "DOWNLOADER": _FlakyDownloader,
            "MIDDLEWARES": [Retry],
            "RETRY_HTTP_CODES": [500],
            "MAX_RETRY_TIMES": 1,
            "CONCURRENCY": 1,
        }
    )
    crawler = Crawler(_RetryParseSpider, settings)

    asyncio.run(asyncio.wait_for(crawler.crawl(), timeout=5))

    assert _FlakyDownloader.calls == 2
    assert crawler.stats.get_value("retry_count") == 1
    assert crawler.stats.get_value("dupefilter/filtered") is None
