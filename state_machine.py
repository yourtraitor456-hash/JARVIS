"""core/state_machine.py
Strict single-shot Finite State Machine for D:\JARVIS.
Prevents repeated "sir done" TTS spam and runs screen scanning ON DEMAND only.
"""

from __future__ import annotations

import asyncio
from enum import Enum
from typing import Callable

from core.dashboard_events import DashboardEventBus


class JarvisState(str, Enum):
    IDLE = "IDLE"
    EXECUTING = "EXECUTING"
    DONE = "DONE"


class JarvisStateMachine:
    def __init__(
        self,
        event_bus: DashboardEventBus,
        on_scan_start: Callable[[], None] | None = None,
        on_scan_stop: Callable[[], None] | None = None,
        silence_timeout_s: float = 30.0,
    ) -> None:
        self._bus = event_bus
        self._on_scan_start = on_scan_start
        self._on_scan_stop = on_scan_stop
        self._silence_timeout_s = silence_timeout_s

        self.state: JarvisState = JarvisState.IDLE
        self.spoken_done: bool = False
        self.screen_scanning: bool = False
        self._active_task_name: str = ""
        self._silence_timer: asyncio.Task[None] | None = None

    def on_user_speech_detected(self) -> None:
        """Start on-demand screen scanning when user speaks and reset 30s idle timer."""
        self._start_scanning()
        self._reset_silence_timer()

    def begin_execution(self, task_name: str) -> bool:
        if self.state == JarvisState.EXECUTING:
            return False
        self.state = JarvisState.EXECUTING
        self.spoken_done = False
        self._active_task_name = task_name
        self._start_scanning()
        self._cancel_silence_timer()
        self._bus.emit(
            event_type="fsm_transition",
            state=self.state.value,
            action=task_name,
            message=f"Executing task: {task_name}",
        )
        return True

    def complete_execution(self, summary: str) -> bool:
        """Transition EXECUTING -> DONE -> IDLE.
        Returns True ONLY ONCE so TTS confirmation fires at most once per task.
        """
        if self.state != JarvisState.EXECUTING:
            return False

        self.state = JarvisState.DONE
        should_speak = not self.spoken_done
        self.spoken_done = True
        self._stop_scanning()

        self._bus.emit(
            event_type="task_done",
            state=self.state.value,
            action=self._active_task_name,
            message=summary,
        )

        # Immediately settle back to IDLE after single-shot DONE pulse
        self.state = JarvisState.IDLE
        self._active_task_name = ""
        self._bus.emit(
            event_type="fsm_transition",
            state=self.state.value,
            action="reset_idle",
            message="Single-shot cycle complete; returned to IDLE.",
        )
        return should_speak

    def fail_execution(self, reason: str) -> None:
        """Abort cleanly to IDLE and report truthful failure without emitting DONE."""
        self._stop_scanning()
        self._cancel_silence_timer()
        failed_task = self._active_task_name
        self.state = JarvisState.IDLE
        self.spoken_done = False
        self._active_task_name = ""
        self._bus.emit(
            event_type="task_failed",
            state=self.state.value,
            action=failed_task,
            message=reason,
        )

    def interrupt_to_idle(self, reason: str = "User barge-in / kill-switch") -> None:
        self._stop_scanning()
        self._cancel_silence_timer()
        prev_action = self._active_task_name
        self.state = JarvisState.IDLE
        self.spoken_done = False
        self._active_task_name = ""
        self._bus.emit(
            event_type="interrupt",
            state=self.state.value,
            action=prev_action,
            interrupted=True,
            message=reason,
        )

    def _start_scanning(self) -> None:
        if not self.screen_scanning:
            self.screen_scanning = True
            if self._on_scan_start:
                self._on_scan_start()
            self._bus.emit(
                event_type="screen_scan_started",
                state=self.state.value,
                action="uia_scan",
                message="On-demand screen scanning enabled.",
            )

    def _stop_scanning(self) -> None:
        if self.screen_scanning:
            self.screen_scanning = False
            if self._on_scan_stop:
                self._on_scan_stop()
            self._bus.emit(
                event_type="screen_scan_stopped",
                state=self.state.value,
                action="uia_scan",
                message="On-demand screen scanning stopped.",
            )

    def _reset_silence_timer(self) -> None:
        self._cancel_silence_timer()
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._silence_timer = loop.create_task(self._silence_watchdog())

    def _cancel_silence_timer(self) -> None:
        if self._silence_timer and not self._silence_timer.done():
            self._silence_timer.cancel()
        self._silence_timer = None

    async def _silence_watchdog(self) -> None:
        try:
            await asyncio.sleep(self._silence_timeout_s)
            if self.state == JarvisState.IDLE and self.screen_scanning:
                self._stop_scanning()
        except asyncio.CancelledError:
            return
