"""
重试中间件:
1、状态码不对：408，429，500，502等
2、哪些请求不需要重试:200-300,403,404
3、请求期间报错的,我们需要手机这些错误,当捕获到这些异常的时候,就需要去进行重新请求.
"""

import builtins
from asyncio.exceptions import TimeoutError

from aiohttp import ClientConnectionError, ClientConnectorError, ClientResponseError
from aiohttp.client_exceptions import ClientConnectorSSLError, ClientPayloadError
from httpx import (
    ConnectError,
    ConnectTimeout,
    PoolTimeout,
    ReadError,
    ReadTimeout,
    RemoteProtocolError,
    WriteTimeout,
)

from bald_spider.stats_collector import StatsCollector
from bald_spider.utils.log import get_logger
from bald_spider.utils.project import load_class

_retry_exceptions = [
    ClientConnectionError,
    ClientConnectorSSLError,
    ClientResponseError,
    RemoteProtocolError,
    ReadError,
    ConnectError,
    TimeoutError,
    ClientPayloadError,
    ReadTimeout,
    ClientConnectorError,
    ConnectTimeout,
    WriteTimeout,
    PoolTimeout,
]


def _resolve_exceptions(entries) -> list:
    """把配置里的异常解析为类：支持异常类，也支持 "模块.名称" 与常见内置异常名。

    直接把字符串塞进 isinstance 会抛 TypeError，导致整条中间件链在异常路径上崩溃。
    """
    resolved = []
    for entry in entries:
        if isinstance(entry, type) and issubclass(entry, BaseException):
            resolved.append(entry)
            continue
        exception_cls = None
        if isinstance(entry, str):
            if "." in entry:
                try:
                    exception_cls = load_class(entry)
                except Exception:
                    exception_cls = None
            else:
                candidate = getattr(builtins, entry, None)
                exception_cls = candidate if isinstance(candidate, type) else None
        if isinstance(exception_cls, type) and issubclass(exception_cls, BaseException):
            resolved.append(exception_cls)
    return resolved


def _resolve_status_codes(entries) -> set:
    """把配置里的状态码统一成 int：字符串配置（如 "500,503"）经 getlist 后是字符串，直接比较会永不命中。"""
    codes = set()
    for entry in entries:
        try:
            codes.add(int(entry))
        except (TypeError, ValueError):
            continue
    return codes


class Retry:
    def __init__(
        self,
        *,
        retry_http_codes: list,
        ignore_http_codes: list,
        max_retry_times: int,
        retry_exceptions: list,
        stats: StatsCollector,
        log_level=None,
    ):
        self.retry_http_codes = _resolve_status_codes(retry_http_codes)
        self.ignore_http_codes = _resolve_status_codes(ignore_http_codes)
        self.max_retry_times = max_retry_times
        self.retry_exceptions = tuple(_resolve_exceptions(retry_exceptions) + list(_retry_exceptions))
        self.stats = stats
        self.logger = get_logger(self.__class__.__name__, log_level)

    @classmethod
    def create_instance(cls, crawler):
        o = cls(
            retry_http_codes=crawler.settings.getlist("RETRY_HTTP_CODES"),
            ignore_http_codes=crawler.settings.getlist("IGNORE_HTTP_CODES"),
            max_retry_times=crawler.settings.getint("MAX_RETRY_TIMES"),
            retry_exceptions=crawler.settings.getlist("RETRY_EXCEPTIONS"),
            stats=crawler.stats,
            log_level=crawler.settings.get("LOG_LEVEL"),
        )
        return o

    def process_response(self, request, response, spider):
        if request.meta.get("dont_retry", False):
            return response
        if response.status_code in self.ignore_http_codes:
            return response
        if response.status_code in self.retry_http_codes:
            reason = f"response code: {response.status_code}"
            return self._retry(request, reason, spider) or response
        return response

    def process_exception(self, request, exception, spider):
        if isinstance(exception, self.retry_exceptions) and not request.meta.get("dont_retry", False):
            return self._retry(request, type(exception).__name__, spider)

    def _retry(self, request, reason, spider):
        # 重试复用原请求对象，必须绕过去重，否则会被当作重复请求过滤。
        # 重新发起请求的优先级该怎么定
        retry_times = request.meta.get("retry_times", 0)
        if retry_times < self.max_retry_times:
            retry_times += 1
            request.dont_filter = True
            self.logger.info(f"{spider} {request} {reason} retry {retry_times} time ...")
            request.meta["retry_times"] = retry_times
            self.stats.inc_value("retry_count")
            return request
        else:
            self.logger.warning(f"{spider} {request} {reason} retry max {self.max_retry_times} times, give up.")
            return None
