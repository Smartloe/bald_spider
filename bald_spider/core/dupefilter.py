import hashlib

from bald_spider.utils.log import get_logger


class MemoryDupeFilter:
    """进程内请求去重：按 method + url + body 生成指纹。

    单事件循环下 set 操作是原子的，无需额外加锁；指纹只用于去重，
    不是安全哈希，因此显式声明 usedforsecurity=False。
    """

    def __init__(self, crawler) -> None:
        self.crawler = crawler
        self.fingerprints: set[str] = set()
        self.logger = get_logger(self.__class__.__name__, crawler.settings.get("LOG_LEVEL"))

    @classmethod
    def create_instance(cls, crawler):
        return cls(crawler)

    def open(self) -> None:
        pass

    def close(self) -> None:
        self.fingerprints.clear()

    def request_fingerprint(self, request) -> str:
        body = request.body
        if isinstance(body, str):
            body = body.encode("utf-8")
        elif not isinstance(body, (bytes, bytearray)):
            body = str(body).encode("utf-8")
        raw = b"\0".join((request.method.encode("utf-8"), request.url.encode("utf-8"), bytes(body)))
        return hashlib.sha1(raw, usedforsecurity=False).hexdigest()

    def request_seen(self, request) -> bool:
        fingerprint = self.request_fingerprint(request)
        if fingerprint in self.fingerprints:
            return True
        self.fingerprints.add(fingerprint)
        return False
