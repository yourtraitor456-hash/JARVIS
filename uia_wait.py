"""automation/uia_wait.py
Native Windows UIA polling wait_for_element() + bounded 2-attempt recovery processor.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

import uiautomation as auto


@dataclass(frozen=True, slots=True)
class RecoveryContext:
    failed_action: str
    error_reason: str
    focused_uia_element: str


class UIAElementTimeoutError(TimeoutError):
    """Raised when a UIA element does not appear within timeout seconds."""


def describe_focused_element() -> str:
    """Return human-readable identity of the currently focused Windows UIA element."""
    try:
        focused = auto.GetFocusedControl()
        if focused is None:
            return "None"
        name = (focused.Name or "").strip()
        ctrl_type = focused.ControlTypeName or "UnknownControl"
        auto_id = (focused.AutomationId or "").strip()
        return f"{ctrl_type}(name={name!r}, automation_id={auto_id!r})"
    except Exception as exc:  # noqa: BLE001
        return f"Unavailable({exc})"


def wait_for_element(
    name: str,
    control_type: str | None = None,
    timeout: float = 10.0,
    poll_ms: int = 250,
    root: auto.Control | None = None,
    substring: bool = True,
) -> auto.Control:
    """Poll the Windows UIA tree every poll_ms until a matching control appears."""
    deadline = time.monotonic() + timeout
    poll_s = max(poll_ms, 50) / 1000.0
    search_root = root or auto.GetRootControl()

    while time.monotonic() < deadline:
        match = _find_matching_control(
            search_root, name=name, control_type=control_type, substring=substring
        )
        if match is not None and match.Exists(0.05, 0.01):
            return match
        time.sleep(poll_s)

    focused = describe_focused_element()
    raise UIAElementTimeoutError(
        f"Element name={name!r} (control_type={control_type!r}) not found within {timeout:.1f}s. "
        f"Currently focused: {focused}"
    )


def _find_matching_control(
    root: auto.Control,
    *,
    name: str,
    control_type: str | None,
    substring: bool,
) -> auto.Control | None:
    kwargs: dict[str, Any] = {}
    if substring:
        kwargs["SubName"] = name
    else:
        kwargs["Name"] = name

    if control_type:
        ct_cls = getattr(auto, f"{control_type}Control", None)
        if ct_cls is not None:
            ctrl = ct_cls(searchFromControl=root, searchDepth=12, **kwargs)
            return ctrl if ctrl.Exists(0.02, 0.01) else None

    ctrl = root.Control(searchDepth=12, **kwargs)
    return ctrl if ctrl.Exists(0.02, 0.01) else None


def read_control_value(ctrl: auto.Control) -> str:
    """Read text via UIA ValuePattern first, falling back to LegacyIAccessible / Name."""
    try:
        vp = ctrl.GetValuePattern()
        if vp is not None:
            return vp.Value or ""
    except Exception:  # noqa: BLE001
        pass
    try:
        tp = ctrl.GetTextPattern()
        if tp is not None:
            return tp.DocumentRange.GetText(-1) or ""
    except Exception:  # noqa: BLE001
        pass
    try:
        lp = ctrl.GetLegacyIAccessiblePattern()
        if lp is not None and lp.Value:
            return lp.Value
    except Exception:  # noqa: BLE001
        pass
    return ctrl.Name or ""


def run_with_bounded_recovery(
    action_name: str,
    step_fn: Callable[[RecoveryContext | None], Any],
    planner_repair_cb: Callable[[RecoveryContext], None] | None = None,
    max_attempts: int = 2,
) -> tuple[bool, Any, RecoveryContext | None]:
    """Execute step_fn up to max_attempts=2. Never silently claims completion on error."""
    last_context: RecoveryContext | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            result = step_fn(last_context)
            return True, result, None
        except Exception as exc:  # noqa: BLE001
            last_context = RecoveryContext(
                failed_action=f"{action_name} (attempt {attempt}/{max_attempts})",
                error_reason=str(exc),
                focused_uia_element=describe_focused_element(),
            )
            if attempt < max_attempts and planner_repair_cb is not None:
                planner_repair_cb(last_context)
            else:
                break
    return False, None, last_context
