import asyncio
import time

from bald_spider.crawler import CrawlerProcess
from bald_spider.utils import system as _  # noqa: F401  副作用导入：应用平台相关事件循环策略
from bald_spider.utils.project import get_settings
from tests.baidu_spider.spiders.baidu import BaiduSpider


async def run():
    settings = get_settings("settings")
    process = CrawlerProcess(settings)
    await process.crawl(BaiduSpider)
    await process.start()


s = time.time()
asyncio.run(run())
print(time.time() - s)
