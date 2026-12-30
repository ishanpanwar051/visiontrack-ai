"""Thread-safe WebSocket pub/sub manager for live camera telemetry and alerts."""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WebSocketManager:
    def __init__(self) -> None:
        self._channels: dict[str, set[WebSocket]] = defaultdict(set)
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(self, channel: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._channels[channel].add(websocket)

    def disconnect(self, channel: str, websocket: WebSocket) -> None:
        conns = self._channels.get(channel)
        if conns:
            conns.discard(websocket)
            if not conns:
                self._channels.pop(channel, None)

    async def broadcast(self, channel: str, payload: dict[str, Any]) -> None:
        conns = list(self._channels.get(channel, ()))
        if not conns:
            return
        dead: list[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(channel, ws)

    def publish_threadsafe(self, channel: str, payload: dict[str, Any]) -> None:
        """Schedule a JSON broadcast from worker threads without blocking."""
        if self._loop is None or self._loop.is_closed():
            return
        if not self._channels.get(channel):
            return
        try:
            asyncio.run_coroutine_threadsafe(self.broadcast(channel, payload), self._loop)
        except Exception as exc:
            logger.debug("WS publish skipped for %s: %s", channel, exc)


ws_manager = WebSocketManager()
