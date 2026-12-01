import ssl
from typing import cast

import httpx

from bald_spider import Response
from bald_spider.core.downloader import DownloaderBase


class HTTPXDownloader(DownloaderBase):
    def __init__(self, crawler):
        super().__init__(crawler)
        self._client: httpx.AsyncClient | None = None
        self._timeout: httpx.Timeout | None = None
        self._verify_ssl: bool = True
        self._ssl_context: ssl.SSLContext | None = None
        self._use_session: bool = False

    def open(self):
        super().open()
        request_timeout = self.crawler.settings.getfloat("REQUEST_TIMEOUT")
        self._timeout = httpx.Timeout(timeout=request_timeout)
        self._verify_ssl = self.crawler.settings.getbool("VERIFY_SSL")
        # SSLContext 只构建一次并在所有 client 间共享：加载 CA 证书约需 10ms 且是同步操作，
        # 一次性 client（USE_SESSION=False 或 per-request 代理）若各自构建会阻塞事件循环。
        self._ssl_context = httpx.create_ssl_context(verify=self._verify_ssl)
        self._use_session = self.crawler.settings.getbool("USE_SESSION")
        if self._use_session:
            self._client = self._new_client()

    def _new_client(self, proxy=None) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=self._timeout,
            proxy=proxy,
            # _ssl_context 在 open() 中构建；_new_client 只在 open() 之后被调用。
            verify=cast(ssl.SSLContext, self._ssl_context),
            follow_redirects=True,
            # 连接池默认上限 100 会静默截断更高的 CONCURRENCY；None 表示不限制（默认值 0 会等于零连接）。
            limits=httpx.Limits(max_connections=None),
            # 与 aiohttp 下载器一致：只使用显式的 Request(proxy=...)，不隐式读取环境代理变量。
            trust_env=False,
        )

    @staticmethod
    def _body_kwargs(body) -> dict:
        # httpx 用 content 传原始 str/bytes，用 data 传表单映射；空 body 不传。
        if not body:
            return {}
        if isinstance(body, (str, bytes)):
            return {"content": body}
        return {"data": body}

    @staticmethod
    def _request_headers(request) -> dict:
        # httpx 的 per-request cookies 参数已弃用，且与显式 Cookie 头同时出现时会丢掉 cookie 字典。
        # 这里在副本上合并为 Cookie 头：不改动 Request（重试会复用同一对象），也不写入 client 的 cookie jar。
        headers = dict(request.headers)
        if request.cookie:
            # 与 aiohttp 下载器保持一致：cookie 字典在前，显式 Cookie 头里的内容追加在后。
            pairs = [f"{name}={value}" for name, value in request.cookie.items()]
            for key in list(headers):
                if key.lower() == "cookie":
                    existing = headers.pop(key)
                    if existing:
                        pairs.append(existing)
                    break
            headers["Cookie"] = "; ".join(pairs)
        return headers

    async def _request(self, client, request):
        self.logger.debug(f"request downloading: {request.url}, method: {request.method}")
        response = await client.request(
            method=request.method,
            url=request.url,
            headers=self._request_headers(request),
            **self._body_kwargs(request.body),
        )
        body = await response.aread()
        return response, body

    async def download(self, request) -> Response | None:
        try:
            if self._client is not None and request.proxy is None:
                response, body = await self._request(self._client, request)
            else:
                # 指定了 per-request 代理时无法复用共享 client，退化为一次性 client。
                async with self._new_client(proxy=request.proxy) as client:
                    response, body = await self._request(client, request)
        except Exception as e:
            self.logger.error(f"Error during request: {e}")
            raise e

        return self.structure_response(request, response, body)

    async def close(self):
        """关闭复用的 client，释放连接。"""
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    @staticmethod
    def structure_response(request, response, body):
        # 使用下载器返回的最终 URL，确保重定向后的相对链接解析正确。
        return Response(
            url=str(response.url),
            headers=dict(response.headers),
            body=body,
            request=request,
            status_code=response.status_code,
        )
