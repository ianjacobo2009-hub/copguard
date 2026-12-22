"""Draws the COPGuard app icon and saves assets/icon.png and assets/icon.icns (macOS).

Deep navy squircle with a soft top light, a cream shield outline, and inside it the TRM as a copper line that ends in a
bright dot: the exchange rate, guarded. Run from the project folder: python tools/make_icon.py
"""
import subprocess
import tempfile
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)

NAVY_TOP, NAVY_BOTTOM = "#21476b", "#0c1c2e"
CREAM, COPPER, COPPER_LIGHT = "#f4ecd8", "#c9773a", "#eba86c"


def squircle(r: QRectF, n: float = 5.0, steps: int = 240) -> QPainterPath:
    """Superellipse, the shape of macOS app icons (smoother than a rounded rectangle)."""
    import math
    cx, cy, a, b = r.center().x(), r.center().y(), r.width() / 2, r.height() / 2
    path = QPainterPath()
    for i in range(steps + 1):
        t = 2 * math.pi * i / steps
        c, s = math.cos(t), math.sin(t)
        x = cx + a * math.copysign(abs(c) ** (2 / n), c)
        y = cy + b * math.copysign(abs(s) ** (2 / n), s)
        path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
    path.closeSubpath()
    return path


def shield(s: float) -> QPainterPath:
    """A heater shield: straight top with rounded corners, sides that curve in to a point."""
    l, r, t, b = s * 0.27, s * 0.73, s * 0.24, s * 0.80
    cx = s * 0.5
    p = QPainterPath(QPointF(l + s * 0.03, t))
    p.lineTo(r - s * 0.03, t); p.quadTo(r, t, r, t + s * 0.03)
    p.lineTo(r, s * 0.48)
    p.cubicTo(r, s * 0.64, cx + s * 0.10, s * 0.74, cx, b)
    p.cubicTo(cx - s * 0.10, s * 0.74, l, s * 0.64, l, s * 0.48)
    p.lineTo(l, t + s * 0.03); p.quadTo(l, t, l + s * 0.03, t)
    p.closeSubpath()
    return p


def draw(size: int) -> QImage:
    s = size
    img = QImage(s, s, QImage.Format_ARGB32); img.fill(Qt.transparent)
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing)
    m = s * 0.085                                       # Apple's icon grid leaves a margin around the shape
    box = QRectF(m, m, s - 2 * m, s - 2 * m)
    shape = squircle(box)

    p.save(); p.translate(0, s * 0.012); p.fillPath(shape, QColor(0, 0, 0, 45)); p.restore()   # drop shadow
    g = QLinearGradient(box.topLeft(), box.bottomLeft())
    g.setColorAt(0, QColor(NAVY_TOP)); g.setColorAt(1, QColor(NAVY_BOTTOM))
    p.fillPath(shape, g)
    p.save(); p.setClipPath(shape)
    light = QRadialGradient(QPointF(s * 0.5, box.top()), s * 0.75)
    light.setColorAt(0, QColor(255, 255, 255, 46)); light.setColorAt(1, QColor(255, 255, 255, 0))
    p.fillRect(box, light)

    sh = shield(s)
    fill = QLinearGradient(QPointF(0, s * 0.24), QPointF(0, s * 0.80))
    fill.setColorAt(0, QColor(255, 255, 255, 26)); fill.setColorAt(1, QColor(255, 255, 255, 6))
    p.fillPath(sh, fill)
    p.setPen(QPen(QColor(CREAM), s * 0.022, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.setBrush(Qt.NoBrush)
    p.drawPath(sh)

    # the TRM inside the shield: a jagged rate line that settles into a calm, guarded level
    p.save(); p.setClipPath(sh)
    if s >= 64:
        p.setPen(QPen(QColor(255, 255, 255, 26), max(1.0, s * 0.003)))
        for k in (0.40, 0.50, 0.60):
            p.drawLine(QPointF(s * 0.27, s * k), QPointF(s * 0.73, s * k))
    pts = [(0.30, 0.60), (0.36, 0.47), (0.41, 0.56), (0.47, 0.41), (0.53, 0.52), (0.59, 0.46), (0.66, 0.46)]
    line = QPainterPath(QPointF(s * pts[0][0], s * pts[0][1]))
    for x, y in pts[1:]:
        line.lineTo(QPointF(s * x, s * y))
    p.setPen(QPen(QColor(235, 168, 108, 34), s * 0.040, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.drawPath(line)
    p.setPen(QPen(QColor(COPPER_LIGHT), s * 0.020, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)); p.drawPath(line)
    p.restore()
    end = QPointF(s * pts[-1][0], s * pts[-1][1])
    halo = QRadialGradient(end, s * 0.07)
    halo.setColorAt(0, QColor(235, 168, 108, 160)); halo.setColorAt(1, QColor(235, 168, 108, 0))
    p.setPen(Qt.NoPen); p.setBrush(halo); p.drawEllipse(end, s * 0.07, s * 0.07)
    p.setBrush(QColor(COPPER_LIGHT)); p.drawEllipse(end, s * 0.030, s * 0.030)
    p.setBrush(QColor("#fff3e2")); p.drawEllipse(end, s * 0.012, s * 0.012)
    p.restore()

    p.setPen(QPen(QColor(255, 255, 255, 40), max(1.0, s * 0.004))); p.setBrush(Qt.NoBrush)   # thin inner rim
    p.drawPath(squircle(box.adjusted(s * 0.003, s * 0.003, -s * 0.003, -s * 0.003)))
    p.end()
    return img


if __name__ == "__main__":
    app = QGuiApplication([])
    out = Path(__file__).resolve().parent.parent / "assets"
    draw(1024).save(str(out / "icon.png"))
    with tempfile.TemporaryDirectory() as d:
        iset = Path(d) / "icon.iconset"; iset.mkdir()
        for n in (16, 32, 128, 256, 512):
            draw(n).save(str(iset / f"icon_{n}x{n}.png"))
            draw(n * 2).save(str(iset / f"icon_{n}x{n}@2x.png"))
        subprocess.run(["iconutil", "-c", "icns", str(iset), "-o", str(out / "icon.icns")], check=True)
    print("saved", out / "icon.png", out / "icon.icns")
