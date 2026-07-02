import uuid
from collections import defaultdict

from fastapi import WebSocket


class ConnectionManager:
    """Tracks WebSocket connections per show_id, broadcasts seat-state diffs to all viewers of that show."""

    def __init__(self):
        self.active: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect(self, show_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active[show_id].add(websocket)

    def disconnect(self, show_id: str, websocket: WebSocket) -> None:
        self.active[show_id].discard(websocket)
        if not self.active[show_id]:
            del self.active[show_id]

    async def broadcast(self, show_id: str, message: dict) -> None:
        dead = []
        for ws in self.active.get(show_id, set()):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(show_id, ws)


manager = ConnectionManager()


async def broadcast_seat_update(show_id: uuid.UUID, seat_id: uuid.UUID, status: str) -> None:
    await manager.broadcast(str(show_id), {
        "type": "seat_update",
        "seat_id": str(seat_id),
        "status": status,
    })
