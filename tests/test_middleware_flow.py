import asyncio
from types import SimpleNamespace

from bald_spider.exceptions import IgnoreRequest
from bald_spider.http.request import Request
from bald_spider.middleware import BaseMiddleware
from bald_spider.middleware.middleware_manager import MiddlewareManager
from bald_spider.middleware.request_ignore import RequestIngore
from bald_spider.settings.settings_manager import SettingsManager
from bald_spider.stats_collector import StatsCollector
from bald_spider.subscriber import Subscriber


class _IgnoreTimeout(BaseMiddleware):
    async def process_exception(self, request, exception, spider):
        if isinstance(exception, TimeoutError):
            raise IgnoreRequest("timeout")


def test_ignore_in_process_exception_notifies_once_instead_of_raising():
    async def download(request):
        raise TimeoutError

    crawler = SimpleNamespace(
        spider=object(),
        settings=SettingsManager({"MIDDLEWARES": [RequestIngore, _IgnoreTimeout], "LOG_LEVEL": "CRITICAL"}),
        subscriber=Subscriber(),
        engine=SimpleNamespace(downloader=SimpleNamespace(download=download)),
    )
    crawler.stats = StatsCollector(crawler)
    manager = MiddlewareManager(crawler)

    assert asyncio.run(manager.download(Request("https://example.invalid/"))) is None
    assert crawler.stats.get_value("download_error/TimeoutError") == 1
    assert crawler.stats.get_value("request_ignore_count") == 1
    assert crawler.stats.get_value("request_ignore_count/timeout") == 1
