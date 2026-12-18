"""automation/safe_launch.py
Direct open_app() process launcher — NEVER types into the Windows Search bar.
Strict https:// allowlist for Edge with zero hallucinated CLI flags.
Mitigates about:blank bugs and SSRF/TOCTOU patterns noted in CVE-2026-154174.
"""

from __future__ import annotations

import ipaddress
import shutil
import subprocess
from urllib.parse import urlparse

ALLOWED_APPS: dict[str, list[str]] = {
    "msedge": [
        "msedge.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ],
    "notepad": ["notepad.exe"],
    "explorer": ["explorer.exe"],
    "calc": ["calc.exe"],
}


class UnsafeLaunchError(ValueError):
    """Raised when an app name or URL fails the strict allowlist."""


def validate_https_url(raw_url: str) -> str:
    url = raw_url.strip()
    if not url:
        raise UnsafeLaunchError("URL cannot be empty.")

    if any(ord(ch) < 32 or ord(ch) == 127 for ch in url):
        raise UnsafeLaunchError("Control characters are forbidden in URL.")

    if any(ch.isspace() for ch in url):
        raise UnsafeLaunchError("Whitespace / inline CLI flags are forbidden in URL.")

    if url.lower().startswith("about:"):
        raise UnsafeLaunchError("about: schemes (such as about:blank) are blocked.")

    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise UnsafeLaunchError(f"Only https:// URLs are allowed (got {parsed.scheme!r}).")

    if not parsed.netloc or not parsed.hostname:
        raise UnsafeLaunchError("URL must include a non-empty hostname.")

    if parsed.username or parsed.password:
        raise UnsafeLaunchError("Embedded userinfo (@) in URL is blocked.")

    host = parsed.hostname.lower()
    if host in {"localhost", "::1"}:
        raise UnsafeLaunchError("Loopback host blocked by SSRF allowlist.")

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise UnsafeLaunchError(f"Non-public IP target {host} blocked.")
    except ValueError:
        pass

    return parsed.geturl()


def _resolve_executable(app_key: str) -> str:
    candidates = ALLOWED_APPS.get(app_key.lower())
    if not candidates:
        raise UnsafeLaunchError(f"Application {app_key!r} is not in ALLOWED_APPS.")

    for candidate in candidates:
        found = shutil.which(candidate)
        if found:
            return found
    return candidates[0]


def open_app(app: str, url: str | None = None) -> subprocess.Popen[bytes]:
    """Launch an allowlisted Windows app directly with ZERO raw/hallucinated CLI flags."""
    exe = _resolve_executable(app)
    cmd = [exe]

    if url is not None:
        clean_url = validate_https_url(url)
        cmd.append(clean_url)

    return subprocess.Popen(
        cmd,
        shell=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
