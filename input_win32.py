"""automation/input_win32.py
Universal multi-device Windows 10/11 input engine using ctypes SendInput:
- Tier 1: Hardware scancodes via active keyboard layout (GetKeyboardLayout + MapVirtualKeyExW)
  plus KEYEVENTF_UNICODE fallback for any international keyboard or device.
- Tier 2: Clipboard-backed Ctrl+V preserving and restoring original user clipboard.
- Universal Pointer: Multi-monitor + high-DPI virtual screen coordinate mapping (click anywhere).
"""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

import pyperclip

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_SCANCODE = 0x0008
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000

SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

EXTENDED_VKS = frozenset({0x25, 0x26, 0x27, 0x28, 0x21, 0x22, 0x23, 0x24, 0x2D, 0x2E, 0x5B, 0x5C})

VK_MAP: dict[str, int] = {
    "ctrl": 0x11,
    "shift": 0x10,
    "alt": 0x12,
    "win": 0x5B,
    "tab": 0x09,
    "enter": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "backspace": 0x08,
    "arrowleft": 0x25,
    "left": 0x25,
    "arrowup": 0x26,
    "up": 0x26,
    "arrowright": 0x27,
    "right": 0x27,
    "arrowdown": 0x28,
    "down": 0x28,
    "a": 0x41,
    "c": 0x43,
    "v": 0x56,
    "w": 0x57,
    "s": 0x53,
    "d": 0x44,
    "r": 0x52,
}


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]


def _send_key_event(vk: int, key_up: bool = False) -> None:
    hkl = user32.GetKeyboardLayout(0)
    scan = user32.MapVirtualKeyExW(vk, 0, hkl)
    flags = KEYEVENTF_SCANCODE
    if vk in EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    if key_up:
        flags |= KEYEVENTF_KEYUP
    inp = INPUT(
        type=INPUT_KEYBOARD,
        union=_INPUT_UNION(
            ki=KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
        ),
    )
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def send_unicode_text(text: str) -> None:
    """Device- and layout-independent Unicode typing via KEYEVENTF_UNICODE."""
    for ch in text:
        code = ord(ch)
        down = INPUT(
            type=INPUT_KEYBOARD,
            union=_INPUT_UNION(
                ki=KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0)
            ),
        )
        up = INPUT(
            type=INPUT_KEYBOARD,
            union=_INPUT_UNION(
                ki=KEYBDINPUT(
                    wVk=0,
                    wScan=code,
                    dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP,
                    time=0,
                    dwExtraInfo=0,
                )
            ),
        )
        arr = (INPUT * 2)(down, up)
        user32.SendInput(2, arr, ctypes.sizeof(INPUT))


def send_key(key_name: str, hold_ms: int = 20) -> None:
    normalized = key_name.strip().lower()
    if normalized in VK_MAP:
        vk = VK_MAP[normalized]
        _send_key_event(vk, key_up=False)
        time.sleep(hold_ms / 1000.0)
        _send_key_event(vk, key_up=True)
        return
    if len(key_name) == 1:
        send_unicode_text(key_name)


def send_hotkey(*keys: str) -> None:
    """Tier 1: Press chord like send_hotkey('ctrl', 'tab') or send_hotkey('ctrl', 'v')."""
    vks = [VK_MAP[k.lower()] for k in keys]
    for vk in vks:
        _send_key_event(vk, key_up=False)
        time.sleep(0.01)
    for vk in reversed(vks):
        _send_key_event(vk, key_up=True)
        time.sleep(0.01)


def paste_text_safe(text: str, restore_delay_s: float = 0.05) -> None:
    """Tier 2: Snapshot user's clipboard, paste UTF-8 text via Ctrl+V, wait 50ms, restore."""
    try:
        previous_clipboard = pyperclip.paste()
    except Exception:  # noqa: BLE001
        previous_clipboard = ""

    try:
        pyperclip.copy(text)
        time.sleep(0.02)
        send_hotkey("ctrl", "v")
        time.sleep(restore_delay_s)
    finally:
        try:
            pyperclip.copy(previous_clipboard)
        except Exception:  # noqa: BLE001
            pass


def _to_virtual_desktop_abs(x: int, y: int) -> tuple[int, int]:
    vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    vw = max(user32.GetSystemMetrics(SM_CXVIRTUALSCREEN) - 1, 1)
    vh = max(user32.GetSystemMetrics(SM_CYVIRTUALSCREEN) - 1, 1)
    abs_x = int((x - vx) * 65535 / vw)
    abs_y = int((y - vy) * 65535 / vh)
    return max(0, min(65535, abs_x)), max(0, min(65535, abs_y))


def click_at_screen_pos(x: int, y: int, button: str = "left", double_click: bool = False) -> None:
    """Click anywhere across any monitor/DPI resolution via MOUSEEVENTF_VIRTUALDESK."""
    abs_x, abs_y = _to_virtual_desktop_abs(x, y)
    base_flags = MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK
    down_flag = MOUSEEVENTF_RIGHTDOWN if button == "right" else MOUSEEVENTF_LEFTDOWN
    up_flag = MOUSEEVENTF_RIGHTUP if button == "right" else MOUSEEVENTF_LEFTUP

    def _single() -> None:
        events = (INPUT * 3)(
            INPUT(
                type=INPUT_MOUSE,
                union=_INPUT_UNION(
                    mi=MOUSEINPUT(
                        dx=abs_x, dy=abs_y, mouseData=0, dwFlags=MOUSEEVENTF_MOVE | base_flags, time=0, dwExtraInfo=0
                    )
                ),
            ),
            INPUT(
                type=INPUT_MOUSE,
                union=_INPUT_UNION(
                    mi=MOUSEINPUT(
                        dx=abs_x, dy=abs_y, mouseData=0, dwFlags=down_flag | base_flags, time=0, dwExtraInfo=0
                    )
                ),
            ),
            INPUT(
                type=INPUT_MOUSE,
                union=_INPUT_UNION(
                    mi=MOUSEINPUT(
                        dx=abs_x, dy=abs_y, mouseData=0, dwFlags=up_flag | base_flags, time=0, dwExtraInfo=0
                    )
                ),
            ),
        )
        user32.SendInput(3, events, ctypes.sizeof(INPUT))

    _single()
    if double_click:
        time.sleep(0.05)
        _single()


def click_normalized(nx: float, ny: float, button: str = "left") -> None:
    """Click anywhere using device-independent [0.0..1.0] normalized coordinates."""
    vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    vw = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    vh = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    px = int(vx + max(0.0, min(1.0, nx)) * vw)
    py = int(vy + max(0.0, min(1.0, ny)) * vh)
    click_at_screen_pos(px, py, button=button)
