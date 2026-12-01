import asyncio
from random import uniform

from bald_spider.exceptions import NotConfigured
from bald_spider.utils.log import get_logger


class DownloadDelay:
    def __init__(self, settings, log_level) -> None:
        self.delay = settings.getfloat("DOWNLOAD_DELAY")
        if not self.delay:
            raise NotConfigured
        if self.delay < 0:
            raise NotConfigured(f"DOWNLOAD_DELAY must not be negative, got {self.delay!r}")
        self.randomness = settings.getbool("RANDOMNESS")
        # 只在启用随机波动时解析范围：固定延迟不需要 RANDOM_RANGE，缺少或写错也不应禁用中间件。
        if self.randomness:
            if "RANDEOM_RANGE" in settings:
                # 兼容旧拼写；显式设置时优先。
                values = settings.getlist("RANDEOM_RANGE")
            else:
                values = settings.getlist("RANDOM_RANGE")
            try:
                # 配置可能来自逗号分隔的字符串，getlist 得到的是字符串，需要转成浮点数。
                self.floor, self.upper = (float(value) for value in values)
            except (TypeError, ValueError) as exc:
                raise NotConfigured(f"RANDOM_RANGE must contain two numbers, got {values!r}") from exc
            if self.floor < 0 or self.upper < 0:
                raise NotConfigured(f"RANDOM_RANGE must not be negative, got {values!r}")
        self.logger = get_logger(self.__class__.__name__, log_level)

    @classmethod
    def create_instance(cls, crawler):
        o = cls(settings=crawler.settings, log_level=crawler.settings.get("LOG_LEVEL"))
        return o

    async def process_request(self, _request, _spider):
        if self.randomness:
            await asyncio.sleep(uniform(self.delay * self.floor, self.delay * self.upper))
        else:
            await asyncio.sleep(self.delay)
