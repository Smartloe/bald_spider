from logging import INFO, Formatter, StreamHandler, getLogger

LOG_FORMAT = " %(asctime)s [%(name)s] %(levelname)s: %(message)s"


class _BaldSpiderStreamHandler(StreamHandler):
    """带框架标记的 StreamHandler，便于只管理本框架添加的 handler。"""

    _bald_spider_handler = True


class LoggerManager:

    @classmethod
    def get_logger(cls, name: str = "default", log_level=None, log_format=LOG_FORMAT):
        # 同名 logger 在进程内是同一个对象，因此每次调用都重新应用级别与格式，
        # 不按 (name, level) 缓存：缓存会让再次以旧级别获取时拿到被后来者改过级别的 logger。
        _logger = getLogger(name)
        level = log_level or INFO

        # 只管理本框架添加的 handler，保留用户或其他库已安装的 handler。
        handler = next((h for h in _logger.handlers if getattr(h, "_bald_spider_handler", False)), None)
        if handler is None:
            handler = _BaldSpiderStreamHandler()
            _logger.addHandler(handler)
        handler.setFormatter(Formatter(log_format))
        handler.setLevel(level)
        _logger.setLevel(level)
        return _logger


get_logger = LoggerManager.get_logger
