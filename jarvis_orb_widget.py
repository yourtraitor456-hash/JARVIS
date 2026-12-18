"""overlay/jarvis_orb_widget.py
Lightweight always-on-top floating desktop overlay widget for Jarvis (Python + PyQt6).
- Top-center Dynamic Island positioning with WA_TranslucentBackground
- Click-through on transparent areas (dynamic QWidget.setMask over orb & pill rects only)
- 60fps QPainter electric-blue wireframe/particle orb (zero text labels)
- Hidden/collapsed when idle; smooth scale-in/fade-out via QPropertyAnimation on wake/dismiss
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

from PyQt6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    Qt,
    QTimer,
    pyqtProperty,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QGuiApplication, QPainter, QPen, QRadialGradient, QRegion
from PyQt6.QtWidgets import QApplication, QVBoxLayout, QWidget

from overlay.command_pill import JarvisCommandPill


@dataclass
class JarvisBackendHooks:
    """Modular placeholders for hooking up your existing Jarvis backend & automation."""

    on_command_submitted: Callable[[str], None] | None = None
    on_voice_toggle: Callable[[bool], None] | None = None
    on_cursor_task_requested: Callable[[int, int, str], None] | None = None


class HolographicOrbCanvas(QWidget):
    """60fps glowing electric-blue wireframe/particle sphere (zero text labels)."""

    clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(88, 88)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._phase = 0.0
        self._audio_energy = 0.0
        self._scale_factor = 0.35

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)  # ~60fps

    def set_audio_energy(self, level: float) -> None:
        self._audio_energy = max(0.0, min(1.0, level))

    def _get_scale_factor(self) -> float:
        return self._scale_factor

    def _set_scale_factor(self, value: float) -> None:
        self._scale_factor = value
        self.update()

    scaleFactor = pyqtProperty(float, fget=_get_scale_factor, fset=_set_scale_factor)

    def _tick(self) -> None:
        self._phase += 0.032
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx, cy = self.width() / 2.0, self.height() / 2.0
        painter.translate(cx, cy)
        painter.scale(self._scale_factor, self._scale_factor)

        # Ambient holographic bloom
        halo = QRadialGradient(QPointF(0, 0), 40.0)
        halo.setColorAt(0.0, QColor(125, 211, 252, int(135 + self._audio_energy * 60)))
        halo.setColorAt(0.5, QColor(14, 165, 233, 68))
        halo.setColorAt(1.0, QColor(14, 165, 233, 0))
        painter.setBrush(halo)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(0, 0), 40.0, 40.0)

        # Layered slowly rotating wireframe orbital rings
        rings = [
            (29.0, 11.5, self._phase * 28.0 + 18.0, 190, 1.5),
            (28.0, 10.5, -self._phase * 22.0 - 32.0, 165, 1.3),
            (25.0, 9.5, self._phase * 36.0 + 68.0, 145, 1.15),
        ]
        for rx, ry, deg, alpha, width in rings:
            painter.save()
            painter.rotate(deg)
            pen = QPen(QColor(56, 189, 248, alpha), width)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(0, 0), rx + self._audio_energy * 3.0, ry + self._audio_energy * 2.0)
            painter.restore()

        # Orbiting wireframe particle nodes
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(186, 230, 253, 220))
        for idx in range(28):
            ang = (idx / 28.0) * math.tau + self._phase * (0.65 + (idx % 4) * 0.15)
            r = 20.0 + (idx % 4) * 3.0
            px = math.cos(ang) * r
            py = math.sin(ang) * r * 0.62
            painter.drawEllipse(QPointF(px, py), 1.3, 1.3)

        # Pulsing electric-blue core
        pulse = 8.0 + math.sin(self._phase * 3.0) * 1.3 + self._audio_energy * 3.0
        core = QRadialGradient(QPointF(0, 0), pulse * 2.0)
        core.setColorAt(0.0, QColor(255, 255, 255, 255))
        core.setColorAt(0.4, QColor(125, 211, 252, 235))
        core.setColorAt(0.75, QColor(2, 132, 199, 175))
        core.setColorAt(1.0, QColor(2, 132, 199, 0))
        painter.setBrush(core)
        painter.drawEllipse(QPointF(0, 0), pulse * 2.0, pulse * 2.0)


class JarvisOrbOverlay(QWidget):
    """Top-center floating Dynamic Island widget with auto-hide and click-through mask."""

    def __init__(self, hooks: JarvisBackendHooks | None = None) -> None:
        super().__init__(None)
        self.hooks = hooks or JarvisBackendHooks()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(360, 152)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)

        self.orb = HolographicOrbCanvas(self)
        self.pill = JarvisCommandPill(self)
        self.pill.hide()

        layout.addWidget(self.orb, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.pill, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.orb.clicked.connect(self.toggle_pill)
        self.pill.commandSubmitted.connect(self._handle_submit)
        self.pill.waveformClicked.connect(self._handle_voice_toggle)

        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self.dismiss)

        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(220)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._scale_anim = QPropertyAnimation(self.orb, b"scaleFactor", self)
        self._scale_anim.setDuration(240)
        self._scale_anim.setEasingCurve(QEasingCurve.Type.OutBack)

        self._listening = False
        self._position_top_center()
        self.setWindowOpacity(0.0)
        self.hide()

    def _position_top_center(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen:
            geo: QRect = screen.availableGeometry()
            x = geo.x() + (geo.width() - self.width()) // 2
            y = geo.y() + 10
            self.move(x, y)

    def _sync_click_through_mask(self) -> None:
        """Restrict hit-testing strictly to visible Orb + expanded Pill so desktop stays click-through."""
        region = QRegion(self.orb.geometry(), QRegion.RegionType.Ellipse)
        if self.pill.isVisible():
            region = region.united(QRegion(self.pill.geometry()))
        self.setMask(region)

    def summon(self, auto_hide_ms: int = 10000) -> None:
        """Scale-in smoothly when triggered by global hotkey or wake-word."""
        self._position_top_center()
        self.show()
        self.raise_()
        self._fade_anim.stop()
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.start()

        self._scale_anim.stop()
        self._scale_anim.setStartValue(0.35)
        self._scale_anim.setEndValue(1.0)
        self._scale_anim.start()
        QTimer.singleShot(20, self._sync_click_through_mask)
        if auto_hide_ms > 0 and not self.pill.isVisible():
            self._idle_timer.start(auto_hide_ms)

    def dismiss(self) -> None:
        """Shrink & fade back out smoothly when idle or dismissed."""
        self.pill.hide()
        self._idle_timer.stop()
        self._scale_anim.stop()
        self._scale_anim.setStartValue(self.orb.scaleFactor)
        self._scale_anim.setEndValue(0.35)
        self._scale_anim.start()

        self._fade_anim.stop()
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.finished.connect(self._finish_hide_if_faded)
        self._fade_anim.start()

    def _finish_hide_if_faded(self) -> None:
        if self.windowOpacity() <= 0.05:
            self.hide()

    def toggle_pill(self) -> None:
        if self.pill.isVisible():
            self.pill.collapse()
            self._idle_timer.start(8000)
        else:
            self._idle_timer.stop()
            self.pill.expand()
            self.activateWindow()
        QTimer.singleShot(20, self._sync_click_through_mask)

    def orb_screen_center(self) -> tuple[int, int]:
        pos = self.orb.mapToGlobal(self.orb.rect().center())
        return pos.x(), pos.y()

    def _handle_submit(self, text: str) -> None:
        self.pill.collapse()
        self._sync_click_through_mask()
        if self.hooks.on_command_submitted:
            self.hooks.on_command_submitted(text)
        self._idle_timer.start(9000)

    def _handle_voice_toggle(self) -> None:
        self._listening = not self._listening
        self.pill.set_listening(self._listening)
        if self.hooks.on_voice_toggle:
            self.hooks.on_voice_toggle(self._listening)


if __name__ == "__main__":
    import sys

    app = QApplication(sys.argv)
    overlay = JarvisOrbOverlay(
        JarvisBackendHooks(on_command_submitted=lambda cmd: print(f"[JARVIS CMD] {cmd}"))
    )
    overlay.summon(auto_hide_ms=0)
    sys.exit(app.exec())
