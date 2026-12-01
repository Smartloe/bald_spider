from asyncio import PriorityQueue
from heapq import heappop, heappush
from itertools import count


class SpoderPriorityQueue(PriorityQueue):
    """priority 数值越大越先出队；同优先级按入队顺序出队，避免旧请求被新请求长期压住。"""

    def _init(self, maxsize):
        super()._init(maxsize)
        self._sequence = count()

    def _put(self, item):
        heappush(self._queue, (-item.priority, next(self._sequence), item))

    def _get(self):
        return heappop(self._queue)[-1]
