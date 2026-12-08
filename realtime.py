import asyncio
from collections import defaultdict
from typing import Any


class RealtimeBroker:
    """
    Broker ligero en memoria basado en asyncio.Queue para difundir
    confirmaciones de pago por Server-Sent Events (SSE) en tiempo real.
    """

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    def subscribe(self, order_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=16)
        self._subscribers[order_id].add(queue)
        return queue

    def unsubscribe(self, order_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        subscribers = self._subscribers.get(order_id)
        if not subscribers:
            return
        subscribers.discard(queue)
        if not subscribers:
            self._subscribers.pop(order_id, None)

    async def publish(self, order_id: str, event: dict[str, Any]) -> None:
        subscribers = list(self._subscribers.get(order_id, set()))
        for queue in subscribers:
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            await queue.put(event)


broker = RealtimeBroker()
