import logging
import threading
import uuid
from collections import defaultdict
from typing import Any

from fastapi import WebSocket


logger = logging.getLogger(__name__)


class ConnectWSManager:
    """In-memory WebSocket connection hub keyed by user_id."""

    def __init__(self) -> None:
        self._connections: dict[uuid.UUID, set[WebSocket]] = defaultdict(set)
        self._lock = threading.Lock()

    async def connect(self, user_id: uuid.UUID, websocket: WebSocket) -> None:
        await websocket.accept()
        with self._lock:
            self._connections[user_id].add(websocket)

    async def disconnect(self, user_id: uuid.UUID, websocket: WebSocket) -> None:
        with self._lock:
            sockets = self._connections.get(user_id)
            if sockets is not None:
                sockets.discard(websocket)
                if not sockets:
                    self._connections.pop(user_id, None)

    async def send_to_user(self, user_id: uuid.UUID, payload: dict[str, Any]) -> None:
        with self._lock:
            targets = list(self._connections.get(user_id, ()))
        if not targets:
            return
        stale: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)
        if stale:
            with self._lock:
                sockets = self._connections.get(user_id)
                if sockets is not None:
                    for ws in stale:
                        sockets.discard(ws)
                    if not sockets:
                        self._connections.pop(user_id, None)

    async def broadcast_to_users(
        self, user_ids: list[uuid.UUID], payload: dict[str, Any]
    ) -> None:
        unique_ids = list(dict.fromkeys(user_ids))
        for user_id in unique_ids:
            try:
                await self.send_to_user(user_id, payload)
            except Exception:
                logger.debug("Connect WS send skipped for user=%s", user_id)


connect_ws_manager = ConnectWSManager()
