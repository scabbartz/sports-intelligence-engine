"""
In-memory pub/sub hub for live capture-session events.

Used to fan out two kinds of messages to WebSocket subscribers:

- Operator dashboard sockets subscribe on ``session_id`` and receive
  ``{"type": "frame", ...}`` / ``{"type": "status", ...}`` /
  ``{"type": "calibration_progress", ...}`` broadcasts from every camera
  in that session.
- A camera's own capture socket subscribes on its ``camera_id`` and
  receives ``{"type": "status", "value": ...}`` pushes triggered by
  operator actions (e.g. starting calibration or recording).

Single-process only — no Redis pub/sub needed since the backend runs as
one uvicorn worker.
"""
import logging
from typing import Any
from uuid import UUID

from fastapi import WebSocket

logger = logging.getLogger(__name__)

_subscribers: dict[UUID, set[WebSocket]] = {}


def subscribe(key: UUID, websocket: WebSocket) -> None:
    _subscribers.setdefault(key, set()).add(websocket)


def unsubscribe(key: UUID, websocket: WebSocket) -> None:
    subs = _subscribers.get(key)
    if subs is None:
        return
    subs.discard(websocket)
    if not subs:
        _subscribers.pop(key, None)


async def broadcast(key: UUID, message: dict[str, Any]) -> None:
    """Send `message` as JSON to every subscriber of `key`, dropping dead sockets."""
    subs = _subscribers.get(key)
    if not subs:
        return
    dead: set[WebSocket] = set()
    for ws in list(subs):
        try:
            await ws.send_json(message)
        except Exception:
            dead.add(ws)
    for ws in dead:
        subs.discard(ws)
    if not subs:
        _subscribers.pop(key, None)
