"""Thread-safe Server-Sent Events (SSE) broker for real-time multi-device sync."""

from __future__ import annotations

import json
import queue
import threading
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from .security import utc_now_iso


@dataclass
class Subscriber:
    client_id: int
    user_id: int
    role: str
    captain_id: int | None
    q: queue.Queue = field(default_factory=lambda: queue.Queue(maxsize=256))


class EventBroker:
    def __init__(self, history_limit: int = 500) -> None:
        self._lock = threading.Lock()
        self._seq = 0
        self._next_client_id = 1
        self._subscribers: dict[int, Subscriber] = {}
        self._history: deque[dict[str, Any]] = deque(maxlen=history_limit)

    def subscribe(self, user_id: int, role: str, captain_id: int | None = None, last_event_id: int | None = None) -> Subscriber:
        with self._lock:
            cid = self._next_client_id
            self._next_client_id += 1
            sub = Subscriber(client_id=cid, user_id=user_id, role=role, captain_id=captain_id)
            self._subscribers[cid] = sub

            if last_event_id is not None:
                for ev in self._history:
                    if ev["id"] > last_event_id and self._matches(sub, ev["target"]):
                        self._enqueue_nowait(sub, ev["frame"])
            return sub

    def unsubscribe(self, client_id: int) -> None:
        with self._lock:
            self._subscribers.pop(client_id, None)

    def publish(
        self,
        event_name: str,
        data: dict[str, Any],
        *,
        broadcast_all: bool = False,
        user_ids: list[int] | None = None,
        roles: list[str] | None = None,
        captain_ids: list[int] | None = None,
    ) -> int:
        with self._lock:
            self._seq += 1
            ev_id = self._seq
            payload = {
                "id": ev_id,
                "event": event_name,
                "data": data,
                "timestamp": utc_now_iso(),
            }
            frame = f"id: {ev_id}\nevent: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
            target = {
                "broadcast_all": broadcast_all,
                "user_ids": set(user_ids or []),
                "roles": set(roles or []),
                "captain_ids": set(captain_ids or []),
            }
            self._history.append({"id": ev_id, "target": target, "frame": frame})

            for sub in list(self._subscribers.values()):
                if self._matches(sub, target):
                    self._enqueue_nowait(sub, frame)
            return ev_id

    @staticmethod
    def _matches(sub: Subscriber, target: dict[str, Any]) -> bool:
        if target["broadcast_all"]:
            return True
        if sub.role in ("admin", "dispatcher"):
            return True
        if sub.role in target["roles"]:
            return True
        if sub.user_id in target["user_ids"]:
            return True
        if sub.captain_id is not None and sub.captain_id in target["captain_ids"]:
            return True
        return False

    @staticmethod
    def _enqueue_nowait(sub: Subscriber, frame: str) -> None:
        try:
            sub.q.put_nowait(frame)
        except queue.Full:
            try:
                sub.q.get_nowait()
                sub.q.put_nowait(frame)
            except Exception:
                pass


BROKER = EventBroker()
