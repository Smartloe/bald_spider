from collections import defaultdict
from collections.abc import Callable
from pprint import pformat
from types import MethodType
from typing import Any

from bald_spider.event import ignore_request, response_received
from bald_spider.exceptions import (
    IgnoreRequest,
    InvalidOutputError,
    MiddlewareInitError,
    NotConfigured,
)
from bald_spider.http.request import Request
from bald_spider.http.response import Response
from bald_spider.middleware import BaseMiddleware
from bald_spider.utils.log import get_logger
from bald_spider.utils.project import common_call, load_class


class MiddlewareManager:
    def __init__(self, crawler) -> None:
        self.crawler = crawler
        self.logger = get_logger(self.__class__.__name__, crawler.settings.get("LOG_LEVEL"))
        self.middlewares: list[Any] = []
        self.methods: dict[str, list[MethodType]] = defaultdict(list)
        middlewares = self.crawler.settings.getlist("MIDDLEWARES")
        self._add_middlewares(middlewares)
        self._add_methods()
        self.download_method: Callable = crawler.engine.downloader.download
        self._stats = crawler.stats

    async def _process_request(self, request: Request):
        for method in self.methods["process_request"]:
            # result = method(request, self.crawler.spider)
            result = await common_call(method, request, self.crawler.spider)
            if result is None:
                continue
            if isinstance(result, (Request, Response)):
                return result
            raise InvalidOutputError(
                f"middleware {method.__qualname__} must return Request, Response or None,got {type(result).__name__}"
            )
        return await self.download_method(request)

    async def _process_response(self, request: Request, response: Response):
        for method in reversed(self.methods["process_response"]):
            try:
                response = await common_call(method, request, response, self.crawler.spider)
            except IgnoreRequest as exc:
                await self.crawler.subscriber.notify(ignore_request, exc, request, self.crawler.spider)
                return None
            else:
                if isinstance(response, Request):
                    return response
                if isinstance(response, Response):
                    continue
                raise InvalidOutputError(
                    f"middleware {method.__qualname__} must return Request or Response,got {type(response).__name__}"
                )
        return response

    async def _process_exception(self, request: Request, exception: Exception):
        for method in reversed(self.methods["process_exception"]):
            response = await common_call(method, request, exception, self.crawler.spider)
            if response is None:
                continue
            if isinstance(response, (Request, Response)):
                return response
            if response is True:
                # 仅 True 表示“异常已处理”；False 视为未处理，继续交给后续中间件。
                break
            if response is False:
                continue
            raise InvalidOutputError(
                f"middleware {method.__qualname__} must return Request, Response, True, False or None,"
                f"got {type(response).__name__}"
            )
        else:
            raise exception

    async def download(self, request: Request) -> Response | None:
        try:
            response = await self._process_request(request)
        except Exception as exc:
            if isinstance(exc, IgnoreRequest):
                await self.crawler.subscriber.notify(ignore_request, exc, request, self.crawler.spider)
            else:
                self._stats.inc_value(f"download_error/{exc.__class__.__name__}")
            try:
                response = await self._process_exception(request, exc)
            except IgnoreRequest as ignored:
                # 异常中间件也可决定忽略请求，原请求已通知过时不重复计数。
                if not isinstance(exc, IgnoreRequest):
                    await self.crawler.subscriber.notify(ignore_request, ignored, request, self.crawler.spider)
                return None
        else:
            # 只有真正拿到 Response 才算一次响应；process_request 返回 Request 属于短路/重新入队。
            if isinstance(response, Response):
                await self.crawler.subscriber.notify(response_received, response, self.crawler.spider)
                self.crawler.stats.inc_value("response_received_count")
        if isinstance(response, Response):
            response = await self._process_response(request, response)
        if isinstance(response, Request):
            # 经 Processor 转交，避免持并发许可的任务阻塞在有界调度队列上。
            await self.crawler.engine.requeue_request(response)
            return None
        return response

    def _add_methods(self):
        for middleware in self.middlewares:
            if hasattr(middleware, "process_request") and self._validate_method("process_request", middleware):
                self.methods["process_request"].append(middleware.process_request)
            if hasattr(middleware, "process_response") and self._validate_method("process_response", middleware):
                self.methods["process_response"].append(middleware.process_response)
            if hasattr(middleware, "process_exception") and self._validate_method("process_exception", middleware):
                self.methods["process_exception"].append(middleware.process_exception)

    def _add_middlewares(self, middlewares):
        enabled_middlewares = [m for m in middlewares if self._validate_middleware(m)]
        if enabled_middlewares:
            self.logger.info(f"enabled middlewares: \n {pformat(enabled_middlewares)}")

    def _validate_middleware(self, middleware):
        middleware_cls = load_class(middleware)
        if not hasattr(middleware_cls, "create_instance"):
            raise MiddlewareInitError(
                "Middleware init failed, must inherit from `BaseMiddleware` or `create_instance` method."
            )
        try:
            instance = middleware_cls.create_instance(self.crawler)
            self.middlewares.append(instance)
            return True
        except NotConfigured:
            return False

    @classmethod
    def create_instance(cls, *args, **kwargs):
        return cls(*args, **kwargs)

    @staticmethod
    def _validate_method(method_name, middleware) -> bool:
        method = getattr(type(middleware), method_name)

        base_method = getattr(BaseMiddleware, method_name)

        return method != base_method
