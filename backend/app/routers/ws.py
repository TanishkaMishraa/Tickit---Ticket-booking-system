from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.ws_manager import manager

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/shows/{show_id}")
async def seat_map_ws(websocket: WebSocket, show_id: str):
    await manager.connect(show_id, websocket)
    try:
        while True:
            # Client doesn't need to send anything; this just keeps the
            # connection open and detects disconnects.
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(show_id, websocket)
