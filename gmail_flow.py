"""automation/gmail_flow.py
Deterministic Gmail compose automation using UIA wait_for_element(),
explicit focus transition checks, and .ValuePattern read-back proofreading.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import uiautomation as auto

from automation.input_win32 import click_at_screen_pos, paste_text_safe, send_key
from automation.uia_wait import (
    RecoveryContext,
    describe_focused_element,
    read_control_value,
    run_with_bounded_recovery,
    wait_for_element,
)
from overlay.win10_cursor import Win10CursorOverlay


@dataclass(frozen=True, slots=True)
class GmailComposeResult:
    ok: bool
    to_readback: str
    subject_readback: str
    body_readback: str
    error: str | None = None


def _click_uia_control(ctrl: auto.Control, cursor: Win10CursorOverlay | None) -> None:
    rect = ctrl.BoundingRectangle
    cx = (rect.left + rect.right) // 2
    cy = (rect.top + rect.bottom) // 2
    if cursor is not None:
        cursor.move_to(cx, cy, duration_s=0.22)
    click_at_screen_pos(cx, cy)
    time.sleep(0.08)


def _focus_and_verify(
    ctrl: auto.Control,
    expected_name: str,
    forbidden_previous_name: str | None = None,
    cursor: Win10CursorOverlay | None = None,
) -> None:
    _click_uia_control(ctrl, cursor)
    try:
        ctrl.SetFocus()
    except Exception:  # noqa: BLE001
        pass
    time.sleep(0.06)

    focused = auto.GetFocusedControl()
    focused_name = (focused.Name or "") if focused else ""
    if forbidden_previous_name and forbidden_previous_name.lower() in focused_name.lower():
        raise RuntimeError(
            f"Focus collision: focus remained on {focused_name!r} instead of moving to {expected_name!r}."
        )
    if expected_name.lower() not in focused_name.lower():
        raise RuntimeError(
            f"Expected focus on {expected_name!r}, but focused element is {describe_focused_element()}."
        )


def compose_gmail_draft(
    *,
    window_title_hint: str,
    recipient: str,
    subject: str,
    body: str,
    cursor: Win10CursorOverlay | None = None,
    planner_repair_cb=None,
) -> GmailComposeResult:
    """Execute end-to-end Gmail compose with bounded 2-attempt recovery and proofreading."""

    def _run_compose(_ctx: RecoveryContext | None) -> GmailComposeResult:
        win = wait_for_element(window_title_hint, control_type="Window", timeout=10.0, poll_ms=250)
        win.SetActive()

        compose_btn = wait_for_element(
            "Compose", control_type="Button", timeout=10.0, poll_ms=250, root=win
        )
        _click_uia_control(compose_btn, cursor)

        to_field = wait_for_element("To", timeout=10.0, poll_ms=250, root=win)
        _focus_and_verify(to_field, "To", cursor=cursor)
        paste_text_safe(recipient)
        send_key("enter")

        subject_field = wait_for_element("Subject", timeout=10.0, poll_ms=250, root=win)
        _focus_and_verify(
            subject_field, "Subject", forbidden_previous_name="To", cursor=cursor
        )
        paste_text_safe(subject)

        body_field = wait_for_element("Message Body", timeout=10.0, poll_ms=250, root=win)
        _focus_and_verify(
            body_field,
            "Message Body",
            forbidden_previous_name="Subject",
            cursor=cursor,
        )
        paste_text_safe(body)

        # Read back .ValuePattern / Document text to prove Subject & Body did not collide
        to_val = read_control_value(to_field).strip()
        subj_val = read_control_value(subject_field).strip()
        body_val = read_control_value(body_field).strip()

        if body in subj_val:
            raise RuntimeError("Proofread failed: body text collided into Subject field.")
        if subject not in subj_val:
            raise RuntimeError(f"Proofread failed: Subject mismatch (got {subj_val!r}).")
        if body not in body_val:
            raise RuntimeError(f"Proofread failed: Message Body mismatch (got {body_val!r}).")

        return GmailComposeResult(
            ok=True,
            to_readback=to_val,
            subject_readback=subj_val,
            body_readback=body_val,
        )

    ok, result, last_ctx = run_with_bounded_recovery(
        "compose_gmail_draft",
        _run_compose,
        planner_repair_cb=planner_repair_cb,
        max_attempts=2,
    )
    if ok and isinstance(result, GmailComposeResult):
        return result

    err = (
        f"{last_ctx.failed_action}: {last_ctx.error_reason} "
        f"(focused={last_ctx.focused_uia_element})"
        if last_ctx
        else "Unknown compose failure."
    )
    return GmailComposeResult(
        ok=False,
        to_readback="",
        subject_readback="",
        body_readback="",
        error=err,
    )
