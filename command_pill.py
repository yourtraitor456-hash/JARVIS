"""overlay/command_pill.py
Compact OLED black (#000000) command pill expanding smoothly beneath the Jarvis orb.
- Left: minimal animated blue audio waveform bars
- Center: QLineEdit with "Type to talk..." placeholder
- Right: circular bright blue send button with white paper-plane vector icon
- Pressing Enter or Send submits and collapses smoothly back into the orb
"""

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPolygonF
from PyQt6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QWidget


class WaveformBars(QWidget):
    """Minimal animated electric-blue audio waveform bars."""

    clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(28, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._tick = 0.0
        self._listening = False
        self._rms = 0.25
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self._timer.start(30)

    def set_listening(self, active: bool) -> None:
        self._listening = active

    def set_rms(self, normalized_rms: float) -> None:
        self._rms = max(0.15, min(1.0, normalized_rms))

    def _step(self) -> None:
        self._tick += 0.22 if self._listening else 0.1
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        weights = (0.45, 0.78, 1.0, 0.72, 0.5)
        energy = 0.85 if self._listening else self._rms
        for idx, w in enumerate(weights):
            osc = abs(math.sin(self._tick + idx * 1.1))
            bar_h = max(4.0, 4.0 + osc * 14.0 * w * energy)
            x = 2.0 + idx * 5.0
            y = (self.height() - bar_h) / 2.0
            painter.setBrush(QColor(56, 189, 248, 235))
            painter.drawRoundedRect(x, y, 2.8, bar_h, 1.4, 1.4)


class PaperPlaneSendButton(QPushButton):
    """Circular bright blue button with crisp white paper-plane icon."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(32, 32)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            """
            QPushButton {
                background-color: #1D8CFF;
                border: none;
                border-radius: 16px;
            }
            QPushButton:hover {
                background-color: #389BFF;
            }
            QPushButton:pressed {
                background-color: #0E74E0;
            }
            """
        )

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255))
        poly = QPolygonF(
            [
                QPointF(9.5, 9.5),
                QPointF(23.5, 16.0),
                QPointF(9.5, 22.5),
                QPointF(12.2, 16.0),
            ]
        )
        painter.drawPolygon(poly)


class JarvisCommandPill(QWidget):
    """OLED black (#000000) click-to-type pill bar directly beneath the orb."""

    commandSubmitted = pyqtSignal(str)
    waveformClicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(320, 44)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(
            """
            JarvisCommandPill {
                background-color: #000000;
                border: 1px solid rgba(56, 189, 248, 0.40);
                border-radius: 22px;
            }
            """
        )

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 4, 6, 4)
        row.setSpacing(8)

        self.waveform = WaveformBars(self)
        self.waveform.clicked.connect(self.waveformClicked.emit)

        self.input = QLineEdit(self)
        self.input.setPlaceholderText("Type to talk...")
        self.input.setStyleSheet(
            """
            QLineEdit {
                background: transparent;
                border: none;
                color: #FFFFFF;
                font-size: 13px;
            }
            """
        )
        self.input.returnPressed.connect(self._submit)

        self.send_btn = PaperPlaneSendButton(self)
        self.send_btn.clicked.connect(self._submit)

        row.addWidget(self.waveform)
        row.addWidget(self.input, 1)
        row.addWidget(self.send_btn)

    def set_listening(self, active: bool) -> None:
        self.waveform.set_listening(active)

    def expand(self) -> None:
        self.show()
        self.input.setFocus()

    def collapse(self) -> None:
        self.input.clear()
        self.hide()

    def _submit(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        self.commandSubmitted.emit(text)
