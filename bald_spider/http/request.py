from collections.abc import Callable


class Request:
    def __init__(
        self,
        url: str,
        *,
        headers: dict | None = None,
        callback: Callable | None = None,
        priority: int = 0,
        method: str = "GET",
        cookie: dict | None = None,
        proxy: str | None = None,
        body="",
        encoding="utf-8",
        meta: dict | None = None,
        dont_filter: bool = False,
    ):
        self.url = url
        self.headers = headers if headers else {}
        self.callback = callback
        self.priority = priority
        self.method = method
        self.cookie = cookie
        self.proxy = proxy
        self.body = body
        self.encoding = encoding
        self._meta = meta if meta is not None else {}
        # 跳过去重（重试、需要重复抓取的请求）。
        self.dont_filter = dont_filter

    def __str__(self):
        return f" {self.url} {self.method}"

    def __lt__(self, other):
        # 与调度队列一致：priority 数值越大越先处理，供用户对 Request 列表手动排序时使用。
        return self.priority > other.priority

    @property
    def meta(self):
        return self._meta
