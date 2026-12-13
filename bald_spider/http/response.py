import json
from email.message import Message
from urllib.parse import urljoin as _urljoin

import ujson
from parsel import Selector

from bald_spider import Request
from bald_spider.exceptions import DecodeError


class Response:
    def __init__(
        self,
        url: str,
        *,
        request: Request,
        headers: dict,
        body: bytes = b"",
        status_code: int = 200,
    ):
        self.url = url
        self.request = request
        self.headers = headers
        self.body = body
        self.status_code = status_code
        self.encoding = request.encoding
        self._text_cache = None
        self._selector = None

    @property
    def text(self):
        if self._text_cache is not None:
            return self._text_cache
        try:
            self._text_cache = self.body.decode(self.encoding)
        except LookupError as exc:
            raise DecodeError(f"unknown encoding {self.encoding!r}: {exc}") from exc
        except UnicodeDecodeError as exc:
            # 按参数解析 Content-Type，避免误读 x-charset 或其他参数引号内的文本。
            message = Message()
            for header, value in self.headers.items():
                if header.lower() == "content-type":
                    message["Content-Type"] = value or ""
                    break
            charset = message.get_param("charset")
            encoding = charset.strip("'") if isinstance(charset, str) else None
            if not encoding:
                # 不把响应体拼进消息：二进制响应可达数 MB，会原样进入日志与 traceback。
                raise DecodeError(
                    f"can not decode response body ({len(self.body)} bytes) of {self.url} with {self.encoding}"
                ) from exc
            self.encoding = encoding
            try:
                self._text_cache = self.body.decode(self.encoding)
            except UnicodeDecodeError as exc:
                raise UnicodeDecodeError(exc.encoding, exc.object, exc.start, exc.end, f"{self.request}") from exc
            except LookupError as exc:
                raise DecodeError(f"unknown encoding {self.encoding!r}: {exc}") from exc
        return self._text_cache

    def xpath(self, xpath_sting):
        if self._selector is None:
            self._selector = Selector(self.text)
        return self._selector.xpath(xpath_sting)

    def json(self):
        try:
            return ujson.loads(self.text)
        except ValueError as exc:
            # ujson 的 JSONDecodeError 不是 json.JSONDecodeError 的子类，统一转换为标准异常并带上 URL。
            raise json.JSONDecodeError(f"invalid JSON in {self.url}: {exc}", self.text, 0) from exc

    def urljoin(self, url):
        return _urljoin(self.url, url)

    def __str__(self):
        return f"<Response {self.status_code} {self.url}>"

    @property
    def meta(self):
        return self.request.meta
