"""core/safety.py
Global Double-Esc kill-switch (<= 400ms) and Australia/Brisbane (UTC+10) time helpers.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime
from typing import Callable
from zoneinfo import ZoneInfo

from pynput import keyboard

from core.dashboard_events import DashboardEventBus

BRISBANE_TZ = ZoneInfo("Australia/Brisbane")


def brisbane_now() -> datetime:
    return datetime.now(BRISBANE_TZ)


class GlobalKillSwitch:
    """Monitors global keyboard input for two Esc presses within 400ms."""

    def __init__(
        self,
        event_bus: DashboardEventBus,
        on_kill: Callable[[], None],
        window_ms: int = 400,
    ) -> None:
        self._bus = event_bus
        self._on_kill = on_kill
        self._window_s = window_ms / 1000.0
        self._last_esc_ts: float | None = None
        self._listener: keyboard.Listener | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def start(self, loop: asyncio.AbstractEventLoop | None = None) -> None:
        self._loop = loop
        if self._listener is not None:
            return
        self._listener = keyboard.Listener(on_press=self._handle_key_press)
        self._listener.daemon = True
        self._listener.start()

    def stop(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None

    def _handle_key_press(self, key: keyboard.Key | keyboard.KeyCode | None) -> None:
        if key != keyboard.Key.esc:
            return
        now = time.monotonic()
        if self._last_esc_ts is not None and (now - self._last_esc_ts) <= self._window_s:
            self._last_esc_ts = None
            self._trigger_kill()
        else:
            self._last_esc_ts = now

    def _trigger_kill(self) -> None:
        self._bus.emit(
            event_type="kill_switch_triggered",
            state="IDLE",
            action="double_esc",
            interrupted=True,
            message="Global Double-Esc kill-switch activated within 400ms.",
        )
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._on_kill)
        else:
            self._on_kill()
