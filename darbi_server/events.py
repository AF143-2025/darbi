"""Thread-safe Server-Sent Events (SSE) broker for real-time multi-device sync."""

from __future__ import annotations

import json
import queue
import secrets
import threading
import time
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
                "event": event_name,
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
        if sub.role == "admin":
            return True
        # Dispatchers receive operational events plus anything explicitly
        # addressed to their role/user -- not private wallet/chat/KYC data.
        if sub.role == "dispatcher" and target.get("event") in (
            "trip.created", "trip.updated", "trip.cancelled", "trip.no_driver",
            "captain.status", "captain.location", "surge.updated", "pricing.updated",
        ):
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


class SseTicketManager:
    """Short-lived single-use SSE tickets so clients avoid placing long-lived Bearer tokens in URLs."""

    def __init__(self, ttl_seconds: float = 45.0) -> None:
        self._lock = threading.Lock()
        self._ttl = ttl_seconds
        self._tickets: dict[str, tuple[int, str, int | None, float]] = {}

    def issue(self, user_id: int, role: str, captain_id: int | None = None) -> tuple[str, int]:
        now = time.monotonic()
        ticket = "tik_" + secrets.token_urlsafe(24)
        exp = now + self._ttl
        with self._lock:
            self._prune_locked(now)
            self._tickets[ticket] = (user_id, role, captain_id, exp)
        return ticket, int(self._ttl)

    def consume(self, raw_ticket: str | None) -> tuple[int, str, int | None] | None:
        if not raw_ticket:
            return None
        now = time.monotonic()
        with self._lock:
            self._prune_locked(now)
            entry = self._tickets.pop(raw_ticket.strip(), None)
            if not entry:
                return None
            user_id, role, cap_id, exp = entry
            if now > exp:
                return None
            return user_id, role, cap_id

    def _prune_locked(self, now: float) -> None:
        expired = [k for k, (_, _, _, exp) in self._tickets.items() if now > exp]
        for k in expired:
            self._tickets.pop(k, None)


BROKER = EventBroker()
TICKET_MANAGER = SseTicketManager()
