"""Fan-out of JSON messages to WebSocket clients. Use from the event loop only."""
from __future__ import annotations

import asyncio
from typing import Any

LIVE_BACKLOG = 3   # a slow client skips live frames; coach and toast are never dropped


class Hub:
    def __init__(self) -> None:
        self.clients: set[asyncio.Queue] = set()

    def join(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self.clients.add(q)
        return q

    def leave(self, q: asyncio.Queue) -> None:
        self.clients.discard(q)

    def publish(self, message: dict[str, Any]) -> None:
        for q in self.clients:
            if message.get("type") != "live" or q.qsize() < LIVE_BACKLOG:
                q.put_nowait(message)

    def toast(self, level: str, message: str) -> None:
        self.publish({"type": "toast", "level": level, "message": message})
