"""tests/run_gmail_sim_test.py
End-to-end deterministic timing test using sim/gmail_mock.py.
Never touches the user's real Edge browser.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from automation.gmail_flow import compose_gmail_draft
from core.dashboard_events import DashboardEventBus

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    bus = DashboardEventBus(emit_stdout=True)
    sim_script = ROOT / "sim" / "gmail_mock.py"

    proc = subprocess.Popen([sys.executable, str(sim_script)])
    bus.emit(
        event_type="sim_started",
        state="EXECUTING",
        action="gmail_mock",
        message="Launched local Tkinter Gmail simulator.",
    )

    try:
        # Give Tkinter process 300ms to map its top-level window before UIA polling starts
        time.sleep(0.3)
        result = compose_gmail_draft(
            window_title_hint="Gmail Simulator",
            recipient="alex.rivera@example.com",
            subject="Quarterly Release Sync",
            body="Hi Alex, the Windows UIA automation pipeline passed all timing checks.",
        )

        if not result.ok:
            bus.emit(
                event_type="sim_failed",
                state="IDLE",
                action="compose_gmail_draft",
                message=result.error or "Unknown error",
            )
            return 1

        assert "Quarterly Release Sync" in result.subject_readback
        assert "passed all timing checks" in result.body_readback
        assert "passed all timing checks" not in result.subject_readback

        bus.emit(
            event_type="sim_passed",
            state="DONE",
            action="compose_gmail_draft",
            message="Verified wait_for_element, focus checks, and .ValuePattern proofreading.",
        )
        return 0
    finally:
        proc.terminate()
        proc.wait(timeout=3)


if __name__ == "__main__":
    raise SystemExit(main())
