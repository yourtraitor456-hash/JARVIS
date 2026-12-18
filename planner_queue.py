"""core/planner_queue.py
Separates safe reversible prep actions from mutating UI actions.
- Eager partial-transcript trigger ONLY for open_app / focus_window.
- All mutating actions execute strictly sequentially via asyncio.Queue.
"""

from __future__ import annotations

import asyncio
import re
from typing import Awaitable, Callable

from core.dashboard_events import DashboardEventBus

SAFE_PREP_ACTIONS = frozenset({"open_app", "focus_window"})


class PlannerQueue:
    def __init__(
        self,
        event_bus: DashboardEventBus,
        prep_handler: Callable[[str, dict], Awaitable[None]] | None = None,
    ) -> None:
        self._bus = event_bus
        self._prep_handler = prep_handler
        self._mutating_q: asyncio.Queue[dict] = asyncio.Queue()
        self._last_prep_key: str = ""

    async def maybe_dispatch_eager_prep(self, partial_text: str) -> bool:
        """Inspect partial transcript for safe reversible prep cues ONLY."""
        lowered = partial_text.lower()
        if "gmail" in lowered or "edge" in lowered:
            prep_key = "open_app:msedge"
            if prep_key == self._last_prep_key:
                return False
            self._last_prep_key = prep_key
            if self._prep_handler:
                await self._prep_handler("open_app", {"app": "msedge"})
            self._bus.emit(
                event_type="eager_prep",
                state="IDLE",
                action="open_app",
                message="Safe reversible prep dispatched while audio streams.",
            )
            return True

        match = re.search(r"focus\s+([a-z0-9 _-]{2,30})", lowered)
        if match:
            target = match.group(1).strip()
            prep_key = f"focus_window:{target}"
            if prep_key == self._last_prep_key:
                return False
            self._last_prep_key = prep_key
            if self._prep_handler:
                await self._prep_handler("focus_window", {"title": target})
            self._bus.emit(
                event_type="eager_prep",
                state="IDLE",
                action="focus_window",
                message=f"Focused safe target window: {target}",
            )
            return True

        return False

    async def enqueue_mutating_action(self, call: dict) -> None:
        """Queue mutating actions sequentially so UI inputs never collide."""
        await self._mutating_q.put(call)
        self._bus.emit(
            event_type="action_queued",
            state="IDLE",
            action=call.get("name", "mutating_action"),
            message=f"Queued action (depth={self._mutating_q.qsize()}).",
        )

    async def next_action(self) -> dict:
        return await self._mutating_q.get()

    def clear_pending(self) -> int:
        cleared = 0
        while not self._mutating_q.empty():
            try:
                self._mutating_q.get_nowait()
                self._mutating_q.task_done()
                cleared += 1
            except asyncio.QueueEmpty:
                break
        self._last_prep_key = ""
        return cleared
