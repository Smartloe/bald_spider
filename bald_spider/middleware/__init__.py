from bald_spider.http.request import Request
from bald_spider.http.response import Response


class BaseMiddleware:
    def process_request(self, request, spider) -> Request | Response | None:
        pass

    def process_response(self, request, response, spider) -> Request | Response | None:
        pass

    def process_exception(self, request, exception, spider) -> Request | Response | None:
        pass

    @classmethod
    def create_instance(cls, crawler):
        return cls()
