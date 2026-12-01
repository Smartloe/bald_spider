"""ResponseCodeStats 中间件行为测试。"""

import logging
from types import SimpleNamespace

from bald_spider.middleware.response_code import ResponseCodeStats
from bald_spider.settings.settings_manager import SettingsManager
from bald_spider.stats_collector import StatsCollector


def _make_crawler(log_level=None):
    values = {} if log_level is None else {"LOG_LEVEL": log_level}
    settings = SettingsManager(values)
    crawler = SimpleNamespace(settings=settings)
    crawler.stats = StatsCollector(crawler)
    return crawler


def test_create_instance_reads_log_level_from_settings():
    crawler = _make_crawler("DEBUG")

    stats = ResponseCodeStats.create_instance(crawler)

    assert isinstance(stats, ResponseCodeStats)
    assert stats.logger.level == logging.DEBUG
    assert stats.stats is crawler.stats


def test_create_instance_defaults_to_info_log_level():
    crawler = SimpleNamespace(settings=SettingsManager(), stats=object())

    stats = ResponseCodeStats.create_instance(crawler)

    assert stats.logger.level == logging.INFO


def test_process_response_increments_status_code_counter_and_returns_response():
    crawler = _make_crawler()
    middleware = ResponseCodeStats.create_instance(crawler)
    request = object()
    response = SimpleNamespace(status_code=200, url="http://example.com/ok")
    spider = object()

    result = middleware.process_response(request, response, spider)

    assert result is response
    assert crawler.stats.get_value("stats_code/count200") == 1

    middleware.process_response(request, response, spider)

    assert crawler.stats.get_value("stats_code/count200") == 2


def test_process_response_tracks_each_status_code_separately():
    crawler = _make_crawler()
    middleware = ResponseCodeStats.create_instance(crawler)

    for status_code in (200, 200, 404):
        response = SimpleNamespace(status_code=status_code, url="http://example.com/")
        middleware.process_response(object(), response, object())

    assert crawler.stats.get_value("stats_code/count200") == 2
    assert crawler.stats.get_value("stats_code/count404") == 1
