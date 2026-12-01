"""内置下载器的真实 HTTP 路径测试：对本机临时 HTTP 服务器发起请求，不访问外网。"""

import asyncio
import json
import ssl
import time
import warnings
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
import pytest

from bald_spider import Request
from bald_spider.core.downloader.aiohttp_downloder import AioDownloader
from bald_spider.core.downloader.httpx_downloader import HTTPXDownloader
from bald_spider.crawler import Crawler
from bald_spider.items import Field
from bald_spider.items.items import Item
from bald_spider.settings.settings_manager import SettingsManager
from bald_spider.spider import Spider
from bald_spider.subscriber import Subscriber

DOWNLOADERS = [AioDownloader, HTTPXDownloader]


@asynccontextmanager
async def _http_server(delay=0.0):
    """/echo 回显请求；/slow 延迟 delay 秒后回显；/redirect 302 到 /echo。"""

    handlers = set()

    async def handle(reader, writer):
        handlers.add(asyncio.current_task())
        try:
            head = await reader.readuntil(b"\r\n\r\n")
            request_line, *header_lines = head.decode("latin-1").split("\r\n")
            method, path, _ = request_line.split(" ", 2)
            headers = {}
            for line in header_lines:
                if ":" in line:
                    key, value = line.split(":", 1)
                    headers[key.strip().lower()] = value.strip()
            body = await reader.readexactly(int(headers.get("content-length", 0)))
            if path == "/redirect":
                status, extra, payload = "302 Found", "Location: /echo\r\n", b""
            else:
                if path == "/slow":
                    await asyncio.sleep(delay)
                payload = json.dumps(
                    {"method": method, "path": path, "body": body.decode(), "headers": headers}
                ).encode()
                status, extra = "200 OK", "Content-Type: application/json\r\n"
            writer.write(
                f"HTTP/1.1 {status}\r\n{extra}Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n".encode()
                + payload
            )
            await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            handlers.discard(asyncio.current_task())
            writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.close()
        # 仍在 /slow 里等待的连接直接取消，避免 Python 3.12+ 的 wait_closed 等到它们自然结束。
        for handler in list(handlers):
            handler.cancel()
        await server.wait_closed()


def _make_downloader(downloader_cls, **overrides):
    settings = SettingsManager({"LOG_LEVEL": "CRITICAL", "MIDDLEWARES": [], **overrides})
    crawler = SimpleNamespace(
        settings=settings,
        stats=SimpleNamespace(inc_value=lambda *args, **kwargs: None),
        subscriber=Subscriber(),
        spider=None,
        engine=SimpleNamespace(downloader=None),
    )
    downloader = downloader_cls(crawler)
    crawler.engine.downloader = downloader
    return downloader


async def _download(downloader_cls, path, *, settings=None, delay=0.0, **request_kwargs):
    async with _http_server(delay) as base_url:
        downloader = _make_downloader(downloader_cls, **(settings or {}))
        downloader.open()
        try:
            return await downloader.download(Request(base_url + path, **request_kwargs))
        finally:
            await downloader.close()


@pytest.mark.parametrize("downloader_cls", DOWNLOADERS)
@pytest.mark.parametrize("use_session", [True, False])
def test_get_returns_status_and_body(downloader_cls, use_session):
    response = asyncio.run(_download(downloader_cls, "/echo", settings={"USE_SESSION": use_session}))

    assert response.status_code == 200
    assert response.json()["method"] == "GET"
    assert response.json()["path"] == "/echo"


@pytest.mark.parametrize("downloader_cls", DOWNLOADERS)
def test_post_sends_string_body(downloader_cls):
    response = asyncio.run(_download(downloader_cls, "/echo", method="POST", body='{"q": 1}'))

    assert response.json()["method"] == "POST"
    assert response.json()["body"] == '{"q": 1}'


@pytest.mark.parametrize("downloader_cls", DOWNLOADERS)
def test_post_form_encodes_mapping_body(downloader_cls):
    response = asyncio.run(_download(downloader_cls, "/echo", method="POST", body={"a": "1"}))

    assert response.json()["body"] == "a=1"
    assert response.json()["headers"]["content-type"].startswith("application/x-www-form-urlencoded")


@pytest.mark.parametrize("downloader_cls", DOWNLOADERS)
def test_redirect_reports_final_url(downloader_cls):
    response = asyncio.run(_download(downloader_cls, "/redirect"))

    assert response.status_code == 200
    assert response.url.endswith("/echo")


@pytest.mark.parametrize("downloader_cls", DOWNLOADERS)
def test_request_emits_no_deprecation_warning(downloader_cls):
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        response = asyncio.run(_download(downloader_cls, "/echo", settings={"VERIFY_SSL": False}))

    assert response.status_code == 200


@pytest.mark.parametrize("downloader_cls", DOWNLOADERS)
def test_environment_proxy_is_ignored_by_default(downloader_cls, monkeypatch):
    # 与 aiohttp 下载器保持一致：除非显式设置 Request(proxy=...)，否则不读取环境代理变量。
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")

    response = asyncio.run(_download(downloader_cls, "/echo"))

    assert response.status_code == 200


@pytest.mark.parametrize("downloader_cls", DOWNLOADERS)
def test_request_cookie_dict_is_sent(downloader_cls):
    response = asyncio.run(_download(downloader_cls, "/echo", cookie={"session": "abc"}))

    assert response.json()["headers"]["cookie"] == "session=abc"


@pytest.mark.parametrize("downloader_cls", DOWNLOADERS)
def test_cookie_dict_merges_with_existing_cookie_header(downloader_cls):
    response = asyncio.run(_download(downloader_cls, "/echo", cookie={"a": "1"}, headers={"Cookie": "b=2"}))

    assert response.json()["headers"]["cookie"] == "a=1; b=2"


def test_httpx_cookie_dict_does_not_mutate_request_headers():
    async def scenario():
        async with _http_server() as base_url:
            downloader = _make_downloader(HTTPXDownloader)
            downloader.open()
            request = Request(base_url + "/echo", cookie={"session": "abc"})
            try:
                for _ in range(2):
                    await downloader.download(request)
            finally:
                await downloader.close()
            return request.headers

    assert asyncio.run(scenario()) == {}


@pytest.mark.parametrize("downloader_cls", DOWNLOADERS)
def test_fractional_timeout_allows_fast_response(downloader_cls):
    response = asyncio.run(_download(downloader_cls, "/echo", settings={"REQUEST_TIMEOUT": 0.5}))

    assert response.status_code == 200


@pytest.mark.parametrize("downloader_cls", DOWNLOADERS)
def test_fractional_timeout_aborts_slow_response(downloader_cls):
    async def scenario():
        async with _http_server(delay=2.0) as base_url:
            downloader = _make_downloader(downloader_cls, REQUEST_TIMEOUT=0.3)
            downloader.open()
            started = time.perf_counter()
            try:
                with pytest.raises((asyncio.TimeoutError, httpx.TimeoutException)):
                    await downloader.download(Request(base_url + "/slow"))
                return time.perf_counter() - started
            finally:
                await downloader.close()

    assert asyncio.run(scenario()) < 1.5


def test_httpx_one_off_clients_do_not_rebuild_ssl_context(monkeypatch):
    built = []
    real_create_default_context = ssl.create_default_context

    def counting_create_default_context(*args, **kwargs):
        built.append(1)
        return real_create_default_context(*args, **kwargs)

    monkeypatch.setattr(ssl, "create_default_context", counting_create_default_context)

    async def scenario():
        async with _http_server() as base_url:
            downloader = _make_downloader(HTTPXDownloader, USE_SESSION=False, VERIFY_SSL=True)
            downloader.open()
            built_at_open = len(built)
            try:
                for _ in range(3):
                    await downloader.download(Request(base_url + "/echo"))
            finally:
                await downloader.close()
            return len(built) - built_at_open

    assert asyncio.run(scenario()) == 0


class _PageItem(Item):
    path = Field()


@pytest.mark.parametrize("downloader_cls", DOWNLOADERS)
def test_full_crawl_against_local_server(downloader_cls):
    paths = []

    async def scenario():
        async with _http_server() as base_url:

            class LocalSpider(Spider):
                start_urls = [f"{base_url}/echo?page={page}" for page in range(3)]

                def parse(self, response):
                    paths.append(response.json()["path"])
                    item = _PageItem()
                    item["path"] = response.json()["path"]
                    yield item

            settings = SettingsManager(
                {
                    "DOWNLOADER": downloader_cls,
                    "LOG_LEVEL": "CRITICAL",
                    "INTERVAL": 0,
                    "STATS_DUMP": False,
                    "REQUEST_TIMEOUT": 5,
                }
            )
            crawler = Crawler(LocalSpider, settings)
            await asyncio.wait_for(crawler.crawl(), timeout=10)
            return crawler.stats

    stats = asyncio.run(scenario())

    assert sorted(paths) == ["/echo?page=0", "/echo?page=1", "/echo?page=2"]
    assert stats.get_value("item_successful_count") == 3
    assert stats.get_value("response_received_count") == 3
    assert stats.get_value("reason") == "finished"


@pytest.mark.parametrize("downloader_cls", DOWNLOADERS)
def test_timed_out_body_read_releases_connection(downloader_cls):
    # 单请求超时后连接必须归还池，否则多次超时会把连接池耗尽并让后续请求永久挂起。
    async def scenario():
        async with _stalled_body_server() as base_url:
            downloader = _make_downloader(downloader_cls, REQUEST_TIMEOUT=0.2, USE_SESSION=True)
            downloader.open()
            try:
                for _ in range(3):
                    with pytest.raises((asyncio.TimeoutError, httpx.TimeoutException)):
                        await downloader.download(Request(base_url + "/"))
                pool = _shared_pool(downloader_cls, downloader)
                return pool is None or pool.acquired == 0
            finally:
                await downloader.close()

    assert asyncio.run(scenario()) is True


@asynccontextmanager
async def _stalled_body_server():
    """/ 先发出完整响应头，再久久不发送剩余 body。"""

    async def handle(reader, writer):
        try:
            await reader.readuntil(b"\r\n\r\n")
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\nConnection: keep-alive\r\n\r\n1")
            await writer.drain()
            await asyncio.sleep(5)
        except (asyncio.IncompleteReadError, ConnectionError, asyncio.CancelledError):
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    try:
        yield f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    finally:
        server.close()
        await server.wait_closed()


def _shared_pool(downloader_cls, downloader):
    """返回 aiohttp 连接池的占用数视图；httpx 走 httpcore 连接池。"""
    if downloader_cls is AioDownloader:
        session = downloader.session
        connector = session.connector if session is not None else None
        if connector is None:
            return None

        class _Pool:
            @property
            def acquired(self):
                return len(getattr(connector, "_acquired", ()))

        return _Pool()
    client = downloader._client
    if client is None:
        return None

    class _Pool:
        @property
        def acquired(self):
            pool = client._transport._pool
            return sum(1 for c in pool.connections if c.has_expired() is False and c.is_available() is False)

    return _Pool()


async def _peak_concurrency(downloader_cls, concurrency):
    tracker = {"active": 0, "peak": 0}

    async def handle(reader, writer):
        tracker["active"] += 1
        tracker["peak"] = max(tracker["peak"], tracker["active"])
        try:
            await reader.readuntil(b"\r\n\r\n")
            await asyncio.sleep(0.2)
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
            await writer.drain()
        finally:
            tracker["active"] -= 1
            writer.close()

    # 系统 listen backlog 上限为 128，显式放大避免测试本身被操作系统截断。
    server = await asyncio.start_server(handle, "127.0.0.1", 0, backlog=2048)
    port = server.sockets[0].getsockname()[1]
    downloader = _make_downloader(downloader_cls, CONCURRENCY=concurrency, USE_SESSION=True)
    downloader.open()
    try:
        await asyncio.gather(
            *(downloader.download(Request(f"http://127.0.0.1:{port}/{i}")) for i in range(concurrency))
        )
    finally:
        await downloader.close()
        server.close()
        await server.wait_closed()
    return tracker["peak"]


@pytest.mark.parametrize("downloader_cls", DOWNLOADERS)
def test_connection_pool_does_not_cap_configured_concurrency(downloader_cls):
    # 默认连接池上限是 100，CONCURRENCY 高于它时并发会被静默截断。
    assert asyncio.run(_peak_concurrency(downloader_cls, 120)) >= 120
