"""core/live_client.py
Free-tier Gemini Live API (BidiGenerateContent WebSocket) client with:
- 16kHz PCM16 microphone upload loop
- 24kHz PCM16 playback loop
- Local RMS/VAD barge-in that immediately flushes playback & cancels pending tool tasks
"""

from __future__ import annotations

import asyncio
import base64
import json
import math
import os
import struct
from typing import AsyncIterator, Awaitable, Callable

import websockets

from core.dashboard_events import DashboardEventBus
from core.planner_queue import PlannerQueue
from core.state_machine import JarvisStateMachine

GEMINI_WS_ENDPOINT = (
    "wss://generativelanguage.googleapis.com/ws/"
    "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
)


class JarvisLiveClient:
    def __init__(
        self,
        fsm: JarvisStateMachine,
        planner: PlannerQueue,
        event_bus: DashboardEventBus,
        model: str = "models/gemini-2.0-flash-exp",
        rms_threshold: float = 900.0,
    ) -> None:
        self.fsm = fsm
        self.planner = planner
        self.bus = event_bus
        self.model = model
        self.rms_threshold = rms_threshold

        self.audio_out_q: asyncio.Queue[bytes] = asyncio.Queue()
        self.active_tool_task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    @staticmethod
    def compute_rms(pcm16_bytes: bytes) -> float:
        sample_count = len(pcm16_bytes) // 2
        if sample_count == 0:
            return 0.0
        samples = struct.unpack(f"<{sample_count}h", pcm16_bytes[: sample_count * 2])
        mean_square = sum(s * s for s in samples) / sample_count
        return math.sqrt(mean_square)

    def is_speech(self, pcm16_bytes: bytes) -> bool:
        return self.compute_rms(pcm16_bytes) > self.rms_threshold

    def trigger_barge_in(self) -> None:
        """Immediately flush buffered TTS audio, cancel active tool tasks, and reset FSM."""
        flushed = 0
        while not self.audio_out_q.empty():
            try:
                self.audio_out_q.get_nowait()
                flushed += 1
            except asyncio.QueueEmpty:
                break

        if self.active_tool_task and not self.active_tool_task.done():
            self.active_tool_task.cancel()

        self.planner.clear_pending()
        self.fsm.interrupt_to_idle(
            reason=f"Local VAD barge-in triggered (flushed {flushed} audio chunks)."
        )

    def stop(self) -> None:
        self._stop_event.set()
        self.trigger_barge_in()

    async def run(
        self,
        mic_stream: Callable[[], AsyncIterator[bytes]],
        play_pcm_24k: Callable[[bytes], Awaitable[None]],
        tool_executor: Callable[[dict], Awaitable[dict]],
    ) -> None:
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY environment variable is required.")

        ws_url = f"{GEMINI_WS_ENDPOINT}?key={api_key}"

        async with websockets.connect(ws_url, max_size=8 * 1024 * 1024) as ws:
            setup_msg = {
                "setup": {
                    "model": self.model,
                    "generationConfig": {
                        "responseModalities": ["AUDIO"],
                        "speechConfig": {
                            "voiceConfig": {
                                "prebuiltVoiceConfig": {"voiceName": "Aoede"}
                            }
                        },
                    },
                }
            }
            await ws.send(json.dumps(setup_msg))
            self.bus.emit(
                event_type="live_connected",
                state=self.fsm.state.value,
                action="gemini_live",
                message="Connected to free Gemini Live BidiGenerateContent WebSocket.",
            )

            async def mic_up_loop() -> None:
                async for pcm_chunk in mic_stream():
                    if self._stop_event.is_set():
                        break
                    if self.is_speech(pcm_chunk):
                        # Only interrupt if audio is playing or a tool is running
                        if not self.audio_out_q.empty() or (
                            self.active_tool_task and not self.active_tool_task.done()
                        ):
                            self.trigger_barge_in()
                        self.fsm.on_user_speech_detected()

                    encoded = base64.b64encode(pcm_chunk).decode("ascii")
                    await ws.send(
                        json.dumps(
                            {
                                "realtimeInput": {
                                    "mediaChunks": [
                                        {
                                            "mimeType": "audio/pcm;rate=16000",
                                            "data": encoded,
                                        }
                                    ]
                                }
                            }
                        )
                    )

            async def ws_down_loop() -> None:
                async for raw in ws:
                    if self._stop_event.is_set():
                        break
                    payload = json.loads(raw)

                    server_content = payload.get("serverContent", {})
                    model_turn = server_content.get("modelTurn", {})
                    for part in model_turn.get("parts", []):
                        inline_data = part.get("inlineData", {})
                        mime = inline_data.get("mimeType", "")
                        if mime.startswith("audio/pcm") and "data" in inline_data:
                            pcm_bytes = base64.b64decode(inline_data["data"])
                            self.audio_out_q.put_nowait(pcm_bytes)

                        text = part.get("text")
                        if text:
                            await self.planner.maybe_dispatch_eager_prep(text)

                    if "toolCall" in payload:
                        for call in payload["toolCall"].get("functionCalls", []):
                            await self.planner.enqueue_mutating_action(call)

            async def speaker_loop() -> None:
                while not self._stop_event.is_set():
                    pcm_bytes = await self.audio_out_q.get()
                    try:
                        await play_pcm_24k(pcm_bytes)
                    except asyncio.CancelledError:
                        break

            async def tool_runner_loop() -> None:
                while not self._stop_event.is_set():
                    action = await self.planner.next_action()
                    self.active_tool_task = asyncio.create_task(
                        self._execute_and_reply(ws, action, tool_executor)
                    )
                    try:
                        await self.active_tool_task
                    except asyncio.CancelledError:
                        self.bus.emit(
                            event_type="tool_cancelled",
                            state=self.fsm.state.value,
                            action=action.get("name", "unknown"),
                            interrupted=True,
                            message="Stale tool task cancelled cleanly.",
                        )

            await asyncio.gather(
                mic_up_loop(),
                ws_down_loop(),
                speaker_loop(),
                tool_runner_loop(),
            )

    async def _execute_and_reply(
        self,
        ws: websockets.WebSocketClientProtocol,
        call: dict,
        tool_executor: Callable[[dict], Awaitable[dict]],
    ) -> None:
        name = call.get("name", "action")
        self.fsm.begin_execution(name)
        try:
            result = await tool_executor(call)
            if result.get("ok"):
                self.fsm.complete_execution(result.get("summary", f"{name} complete"))
            else:
                self.fsm.fail_execution(result.get("error", f"{name} failed"))
        except Exception as exc:  # noqa: BLE001
            result = {"ok": False, "error": str(exc)}
            self.fsm.fail_execution(str(exc))

        await ws.send(
            json.dumps(
                {
                    "toolResponse": {
                        "functionResponses": [
                            {
                                "id": call.get("id", ""),
                                "name": name,
                                "response": result,
                            }
                        ]
                    }
                }
            )
        )
