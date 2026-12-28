"""Native Qt drawing for the companion and weekly water chart."""
from datetime import date
import math
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget


class Companion(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(166, 132)
        self.phase = 'IDLE'
        self.resting = False
        self.happy_until = 0.
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(40)

    def celebrate(self):
        self.happy_until = time.monotonic() + 2.5

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = time.monotonic()
        happy = t < self.happy_until
        active = self.phase != 'IDLE' and not happy
        accent = QColor('#ffbf68' if active else '#55f2cf')
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor('#0b1c30'))
        p.drawEllipse(QRectF(36, 115, 94, 10))
        p.translate(83, 68 + 3 * math.sin(t * (5 if active else 2)))
        p.rotate(5 * math.sin(t * 9) if happy else 0)
        p.setBrush(QColor('#8daec0'))
        p.drawRoundedRect(QRectF(-3, -47, 6, 16), 3, 3)
        p.setBrush(accent)
        p.drawEllipse(QPointF(0, -48), 6, 6)
        p.drawRoundedRect(QRectF(-72, -14, 144, 32), 10, 10)
        gradient = QLinearGradient(0, -38, 0, 42)
        gradient.setColorAt(0, QColor('#ffffff'))
        gradient.setColorAt(1, QColor('#b7d3e2'))
        p.setBrush(gradient)
        p.drawRoundedRect(QRectF(-63, -36, 126, 82), 30, 30)
        p.setBrush(QColor('#102939'))
        p.drawRoundedRect(QRectF(-54, -27, 108, 62), 23, 23)
        blink = max(0., 1 - abs(t % 4 - 2) * 9)
        for x in (-23, 23):
            p.setPen(QPen(accent, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            if happy:
                p.drawArc(QRectF(x-7, -7, 14, 16), 0, 180*16)
            elif self.resting and not active:
                p.drawLine(QPointF(x-6, 1), QPointF(x+6, 1))
            else:
                p.setPen(Qt.PenStyle.NoPen)
                h = (23 if active else 18) * (1 - blink) + 2
                p.setBrush(accent)
                p.drawRoundedRect(QRectF(x-5, -h/2, 10, h), 5, 5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor('#ff998b'))
            p.drawEllipse(QPointF(x*1.45, 14), 5, 2.5)
        p.setPen(QPen(accent, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if active:
            p.drawEllipse(QPointF(0, 15), 4, 5)
        else:
            path = QPainterPath(QPointF(-8, 13))
            path.quadTo(0, 23 if happy else 20, 8, 13)
            p.drawPath(path)


class WaterChart(QWidget):
    def __init__(self):
        super().__init__()
        self.days = []
        self.setMinimumHeight(115)
        self.setAccessibleName('Water consumed in millilitres over the last seven days')

    def set_days(self, days):
        self.days = days
        text = '\n'.join(f'{day}   {ml:.0f} ml' for day, ml in days)
        self.setToolTip(text)
        self.setAccessibleDescription(text)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = Qt.AlignmentFlag.AlignCenter
        p.setPen(QColor('#587083'))
        if not self.days:
            p.drawText(self.rect(), center, 'Waiting for hydration history…')
            return
        column = self.width() / 7
        high = max(1, max(ml for _, ml in self.days))
        bottom = self.height() - 26
        for i, (day, ml) in enumerate(self.days):
            x = column * (i + 0.5)
            height = max(4, (bottom - 22) * ml / high)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(('#078b85' if i == 6 else '#8bd5cf') if ml else '#dce8ee'))
            p.drawRoundedRect(QRectF(x-12, bottom-height, 24, height), 4, 4)
            p.setPen(QColor('#18374a'))
            p.drawText(QRectF(x-column/2, bottom-height-21, column, 19), center, f'{ml:.0f}')
            p.setPen(QColor('#007a72' if i == 6 else '#587083'))
            day_label = 'Today' if i == 6 else date.fromisoformat(day).strftime('%a')
            p.drawText(QRectF(x-column/2, bottom+4, column, 20), center, day_label)
