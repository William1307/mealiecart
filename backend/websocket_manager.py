"""WebSocket fan-out for live pipeline logs.

A single ``ConnectionManager`` instance is shared across the app. The pipeline
calls ``broadcast`` after each step; every connected client receives the JSON
log line. Dead sockets are pruned on send.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._clients.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._clients.discard(websocket)

    async def broadcast(self, message: dict) -> None:
        """Send ``message`` (a dict) as JSON to every connected client.

        Clients that error on send are removed. Never raises to the caller —
        a logging fan-out must not break the pipeline.
        """
        async with self._lock:
            clients = list(self._clients)
        dead: list[WebSocket] = []
        for client in clients:
            try:
                await client.send_json(message)
            except Exception:
                dead.append(client)
        if dead:
            async with self._lock:
                for client in dead:
                    self._clients.discard(client)

    async def broadcast_log(self, level: str, message: str) -> dict:
        """Convenience: build a timestamped log line, broadcast it, and return it."""
        line = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": level,
            "message": message,
        }
        await self.broadcast(line)
        return line


# Shared singleton.
manager = ConnectionManager()
