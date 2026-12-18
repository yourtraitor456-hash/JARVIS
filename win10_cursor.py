"""overlay/win10_cursor.py
Custom glowing electric-blue holographic diamond/reticle AI cursor with particle trail.
- Hidden by default during idle and normal voice chat
- Spawns from the top-center Orb when a screen task starts
- Glides smoothly at 60fps with a fading particle trail to target coordinates
- Zips back into the Orb and hides once the task completes
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass

from PyQt6.QtCore import QPointF, Qt, QTimer
from PyQt6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPolygonF, QRadialGradient
from PyQt6.QtWidgets import QWidget


def win10_cubic_bezier(t: float) -> float:
    """Smooth cubic-bezier ease curve."""
    t = max(0.0, min(1.0, t))
    return 4 * t * t * t if t < 0.5 else 1 - math.pow(-2 * t + 2, 3) / 2


@dataclass
class TrailParticle:
    x: float
    y: float
    vx: float
    vy: float
    alpha: float
    size: float


class Win10CursorOverlay(QWidget):
    """Click-through holographic reticle cursor canvas (NO standard OS arrow)."""

    def __init__(self) -> None:
        super().__init__(None)
        self.x = 640
        self.y = 54
        self.visible = False
        self._particles: list[TrailParticle] = []
        self._last_x = float(self.x)
        self._last_y = float(self.y)

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        screen = QGuiApplication.primaryScreen()
        if screen:
            self.setGeometry(screen.geometry())

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step_particles)
        self._timer.start(16)
        self.hide()

    def create_window(self) -> None:
        """Keep hidden until spawn_from_orb() activates an on-screen task."""
        self.hide()

    def spawn_from_orb(self, orb_x: int, orb_y: int, target_x: int, target_y: int, duration_s: float = 0.28) -> None:
        """Emerge from the top-center Orb and glide smoothly to target coordinates."""
        self.x, self.y = orb_x, orb_y
        self._last_x, self._last_y = float(orb_x), float(orb_y)
        self.visible = True
        self.show()
        self.raise_()
        self.move_to(target_x, target_y, duration_s=duration_s)

    def move_to(self, target_x: int, target_y: int, duration_s: float = 0.26) -> None:
        """Animate reticle smoothly at 60fps with particle emission."""
        start_x, start_y = self.x, self.y
        steps = max(int(duration_s * 60), 10)
        for i in range(1, steps + 1):
            eased = win10_cubic_bezier(i / steps)
            self.x = int(start_x + (target_x - start_x) * eased)
            self.y = int(start_y + (target_y - start_y) * eased)
            self._emit_trail()
            self.repaint()
            time.sleep(duration_s / steps)

    def return_to_orb(self, orb_x: int, orb_y: int, duration_s: float = 0.26) -> None:
        """Zip smoothly back into the Orb and disappear until the next task."""
        if not self.visible:
            return
        self.move_to(orb_x, orb_y, duration_s=duration_s)
        self.visible = False
        self._particles.clear()
        self.hide()

    def _emit_trail(self) -> None:
        dist = math.hypot(self.x - self._last_x, self.y - self._last_y)
        if dist > 1.0:
            for _ in range(3):
                self._particles.append(
                    TrailParticle(
                        x=float(self.x) + random.uniform(-2.0, 2.0),
                        y=float(self.y) + random.uniform(-2.0, 2.0),
                        vx=random.uniform(-0.35, 0.35),
                        vy=random.uniform(-0.2, 0.4),
                        alpha=0.88,
                        size=random.uniform(1.4, 2.6),
                    )
                )
        self._last_x, self._last_y = float(self.x), float(self.y)

    def _step_particles(self) -> None:
        alive: list[TrailParticle] = []
        for p in self._particles:
            p.alpha -= 0.05
            if p.alpha > 0.03:
                p.x += p.vx
                p.y += p.vy
                alive.append(p)
        self._particles = alive
        if self.visible or self._particles:
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        if not self.visible and not self._particles:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)

        # Fading holographic particle trail
        for p in self._particles:
            painter.setBrush(QColor(56, 189, 248, int(p.alpha * 255)))
            painter.drawEllipse(QPointF(p.x, p.y), p.size, p.size)

        if not self.visible:
            return

        cx, cy = float(self.x), float(self.y)
        glow = QRadialGradient(QPointF(cx, cy), 22.0)
        glow.setColorAt(0.0, QColor(125, 211, 252, 160))
        glow.setColorAt(1.0, QColor(56, 189, 248, 0))
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(cx, cy), 22.0, 22.0)

        # Outer holographic reticle circle
        painter.setPen(QPen(QColor(56, 189, 248, 175), 1.3))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), 9.5, 9.5)

        # 4-point holographic diamond reticle
        painter.setPen(QPen(QColor(186, 230, 253, 245), 1.4))
        painter.setBrush(QColor(56, 189, 248, 70))
        diamond = QPolygonF(
            [
                QPointF(cx, cy - 14.0),
                QPointF(cx + 3.6, cy - 3.6),
                QPointF(cx + 14.0, cy),
                QPointF(cx + 3.6, cy + 3.6),
                QPointF(cx, cy + 14.0),
                QPointF(cx - 3.6, cy + 3.6),
                QPointF(cx - 14.0, cy),
                QPointF(cx - 3.6, cy - 3.6),
            ]
        )
        painter.drawPolygon(diamond)

        # Inner bright white core diamond
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255))
        core = QPolygonF(
            [
                QPointF(cx, cy - 4.2),
                QPointF(cx + 4.2, cy),
                QPointF(cx, cy + 4.2),
                QPointF(cx - 4.2, cy),
            ]
        )
        painter.drawPolygon(core)

    def destroy(self) -> None:
        self._timer.stop()
        self.close()
