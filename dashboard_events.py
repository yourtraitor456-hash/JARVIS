"""core/dashboard_events.py
Structured JSON event publisher for the existing D:\JARVIS dashboard.
Follows the subscriber bus pattern from Jeomon/Windows-Use without spawning a new UI.
"""

from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Awaitable, Callable, Iterable
from zoneinfo import ZoneInfo

BRISBANE_TZ = ZoneInfo("Australia/Brisbane")


@dataclass(frozen=True, slots=True)
class DashboardEvent:
    event_type: str
    timestamp_brisbane: str
    state: str
    action: str
    cursor_x: int
    cursor_y: int
    interrupted: bool
    message: str

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


EventHook = Callable[[DashboardEvent], None | Awaitable[None]]


def now_brisbane_iso() -> str:
    """Return ISO-8601 timestamp locked to Australia/Brisbane (UTC+10)."""
    return datetime.now(BRISBANE_TZ).isoformat(timespec="milliseconds")


class DashboardEventBus:
    """Lightweight event emitter fanning out to stdout and subscribed callbacks."""

    def __init__(self, emit_stdout: bool = True) -> None:
        self._emit_stdout = emit_stdout
        self._subscribers: list[EventHook] = []
        self._cursor_x = 0
        self._cursor_y = 0

    def subscribe(self, hook: EventHook) -> None:
        if hook not in self._subscribers:
            self._subscribers.append(hook)

    def unsubscribe(self, hook: EventHook) -> None:
        if hook in self._subscribers:
            self._subscribers.remove(hook)

    def set_cursor_coords(self, x: int, y: int) -> None:
        self._cursor_x = int(x)
        self._cursor_y = int(y)

    def emit(
        self,
        *,
        event_type: str,
        state: str,
        action: str = "",
        cursor_x: int | None = None,
        cursor_y: int | None = None,
        interrupted: bool = False,
        message: str = "",
    ) -> DashboardEvent:
        if cursor_x is not None:
            self._cursor_x = int(cursor_x)
        if cursor_y is not None:
            self._cursor_y = int(cursor_y)

        event = DashboardEvent(
            event_type=event_type,
            timestamp_brisbane=now_brisbane_iso(),
            state=state,
            action=action,
            cursor_x=self._cursor_x,
            cursor_y=self._cursor_y,
            interrupted=interrupted,
            message=message,
        )

        if self._emit_stdout:
            print(event.to_json(), file=sys.stdout, flush=True)

        self._dispatch_subscribers(event)
        return event

    def _dispatch_subscribers(self, event: DashboardEvent) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        for hook in list(self._subscribers):
            result = hook(event)
            if asyncio.iscoroutine(result) and loop is not None:
                loop.create_task(result)

    def emit_batch(self, events: Iterable[DashboardEvent]) -> None:
        for ev in events:
            if self._emit_stdout:
                print(ev.to_json(), file=sys.stdout, flush=True)
            self._dispatch_subscribers(ev)
