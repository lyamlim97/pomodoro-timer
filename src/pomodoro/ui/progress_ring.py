from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QConicalGradient, QFont, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

from pomodoro.core.phases import Phase
from pomodoro.ui import theme

RING_WIDTH = 14
TRACK_COLOR = QColor(theme.TRACK)
FULL_CIRCLE = 360 * 16  # Qt angles are in 1/16 degree
GRADIENT_SEAM_OFFSET_DEG = 12


def format_mmss(seconds: int) -> str:
    minutes, secs = divmod(max(0, seconds), 60)
    return f"{minutes:02d}:{secs:02d}"


class ProgressRing(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._progress = 0.0
        self._text = "00:00"
        self._color = theme.PHASE_COLORS[Phase.WORK]
        self.setMinimumSize(220, 220)

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt override)
        return QSize(260, 260)

    def set_state(self, remaining_s: int, total_s: int) -> None:
        self._text = format_mmss(remaining_s)
        self._progress = 0.0 if total_s <= 0 else 1 - remaining_s / total_s
        self.update()

    def set_color(self, color: QColor) -> None:
        self._color = color
        self.update()

    def color(self) -> QColor:
        return self._color

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt override)
        side = min(self.width(), self.height()) - RING_WIDTH
        rect = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        pen = QPen(TRACK_COLOR, RING_WIDTH)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawEllipse(rect)

        if self._progress > 0:
            # The arc runs clockwise from 12 o'clock, i.e. from gradient stop 1 down towards 0.
            # The seam sits just counter-clockwise of 12 so the round start cap stays base-coloured.
            gradient = QConicalGradient(rect.center(), 90 + GRADIENT_SEAM_OFFSET_DEG)
            gradient.setColorAt(0.0, self._color.lighter(140))
            gradient.setColorAt(1.0, self._color)
            pen.setBrush(gradient)
            painter.setPen(pen)
            painter.drawArc(rect, 90 * 16, -int(self._progress * FULL_CIRCLE))

        font = QFont(self.font())
        font.setPointSizeF(side / 6.5)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(self.palette().windowText().color())
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._text)
