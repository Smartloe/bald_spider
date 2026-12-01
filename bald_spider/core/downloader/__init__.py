from abc import ABC, ABCMeta, abstractmethod
from contextlib import asynccontextmanager
from typing import Final, Self, cast

from bald_spider import Request
from bald_spider.http.response import Response
from bald_spider.middleware.middleware_manager import MiddlewareManager
from bald_spider.utils.log import get_logger


class DwonloaderMeta(ABCMeta):

    def __subclasscheck__(self, subclass) -> bool:
        requied_methods = ("download", "fetch", "create_instance", "close", "idle")
        is_subclass = all(
            hasattr(subclass, method) and callable(getattr(subclass, method, None)) for method in requied_methods
        )
        return is_subclass


class DownloaderBase(ABC, metaclass=DwonloaderMeta):
    def __init__(self, crawler) -> None:
        self.crawler = crawler
        self._active = ActiveRequestManger()
        self.middleware: MiddlewareManager | None = None
        self.logger = get_logger(self.__class__.__name__, crawler.settings.get("LOG_LEVEL"))

    @classmethod
    def create_instance(cls, *args, **kwargs) -> Self:
        return cls(*args, **kwargs)

    def open(self) -> None:
        self.logger.info(
            f"{self.crawler.spider} <downloader class: {type(self).__name__}>"
            f" <concurrency: {self.crawler.settings.getint('CONCURRENCY')}>"
        )
        self.middleware = MiddlewareManager.create_instance(self.crawler)

    async def fetch(self, request) -> Response | None:
        # middleware 在 open() 中初始化，fetch 只会在 open 之后被调用。
        middleware = cast(MiddlewareManager, self.middleware)
        async with self._active(request):
            response = await middleware.download(request)
            return response

    @abstractmethod
    async def download(self, request: Request) -> Response | None:
        pass

    def idle(self) -> bool:
        return len(self) == 0

    def __len__(self) -> int:
        return len(self._active)

    async def close(self) -> None:
        pass


class ActiveRequestManger:
    def __init__(self):
        # 以请求对象为键计数：同一个 Request 并发/重复进入时不会误删。
        self._active: Final[dict] = {}

    def add(self, request):
        self._active[request] = self._active.get(request, 0) + 1

    def remove(self, request):
        count = self._active.get(request, 0) - 1
        if count > 0:
            self._active[request] = count
        else:
            self._active.pop(request, None)

    @asynccontextmanager
    async def __call__(self, request):
        try:
            yield self.add(request)
        finally:
            self.remove(request)

    def __len__(self):
        return len(self._active)
