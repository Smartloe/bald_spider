from aiohttp import BaseConnector, ClientResponse, ClientSession, ClientTimeout, TCPConnector, TraceConfig

from bald_spider import Response
from bald_spider.core.downloader import DownloaderBase
from bald_spider.exceptions import RequestMethodError


class AioDownloader(DownloaderBase):

    def __init__(self, crawler):
        super().__init__(crawler)
        self.session: ClientSession | None = None
        self.connector: BaseConnector | None = None
        self._verify_ssl: bool = True
        self._timeout: ClientTimeout | None = None
        self._use_session: bool | None = None
        self.tace_config: TraceConfig = TraceConfig()
        self.request_method = {"get": self._get, "post": self._post}

    def open(self):
        super().open()
        request_timeout = self.crawler.settings.getfloat("REQUEST_TIMEOUT")
        self._timeout = ClientTimeout(total=request_timeout)
        self._verify_ssl = self.crawler.settings.getbool("VERIFY_SSL")
        self._use_session = self.crawler.settings.getbool("USE_SESSION")
        self.tace_config = TraceConfig()
        self.tace_config.on_request_start.append(self.request_start)
        if self._use_session:
            self.connector = TCPConnector(ssl=self._verify_ssl, limit=self._pool_limit())
            self.session = ClientSession(
                connector=self.connector, timeout=self._timeout, trace_configs=[self.tace_config]
            )

    def _pool_limit(self) -> int:
        # 连接池默认上限 100，高于 CONCURRENCY 时会静默截断并发；0 表示不限制。
        concurrency = self.crawler.settings.getint("CONCURRENCY")
        return concurrency if concurrency > 0 else 0

    async def download(self, request) -> Response | None:
        try:
            if self._use_session and self.session:
                response = await self.send_request(self.session, request)
            else:
                connector = TCPConnector(ssl=self._verify_ssl, limit=self._pool_limit())
                async with ClientSession(
                    connector=connector, timeout=self._timeout, trace_configs=[self.tace_config]
                ) as session:
                    response = await self.send_request(session, request)
                    body = await self._read_body(response)
                    return self.structure_response(request, response, body)
            body = await self._read_body(response)
        except Exception as e:
            self.logger.error(f"Error during request: {e}")
            raise e

        return self.structure_response(request, response, body)

    @staticmethod
    async def _read_body(response: ClientResponse) -> bytes:
        # 读到一半失败（超时/取消）时释放连接：否则 ClientResponse 未 close，
        # 连接槽会一直留在池里，累积超时最终耗尽连接池让后续请求永久挂起。
        try:
            return await response.content.read()
        except BaseException:
            response.close()
            raise

    @staticmethod
    def structure_response(request, response, body):
        # 使用下载器返回的最终 URL，确保重定向后的相对链接解析正确。
        return Response(
            url=str(response.url),
            headers=dict(response.headers),
            body=body,
            request=request,
            status_code=response.status,
        )

    async def send_request(self, session, request) -> ClientResponse:
        try:
            sender = self.request_method[request.method.lower()]
        except KeyError:
            raise RequestMethodError(f"{request.method.lower()} is not supported.") from None
        return await sender(session, request)

    @staticmethod
    async def _get(session, request) -> ClientResponse:
        response = await session.get(
            request.url,
            headers=request.headers,
            cookies=request.cookie,
            proxy=request.proxy,
        )
        return response

    @staticmethod
    async def _post(session, request) -> ClientResponse:
        response = await session.post(
            request.url,
            data=request.body,
            headers=request.headers,
            cookies=request.cookie,
            proxy=request.proxy,
        )
        return response

    async def request_start(self, session, trace_config_ctx, params):
        self.logger.debug(f"request downloading: {params.url}, method: {params.method}")

    async def close(self):
        """关闭 downloader，清理资源"""
        if self.connector:
            await self.connector.close()
        if self.session:
            await self.session.close()
