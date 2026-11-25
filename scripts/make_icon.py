"""assets/sado.ico ni chizadi (lab + tovush to'lqini)."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen  # noqa: E402

app = QGuiApplication(sys.argv)
S = 256
img = QImage(S, S, QImage.Format.Format_ARGB32)
img.fill(Qt.GlobalColor.transparent)
p = QPainter(img)
p.setRenderHint(QPainter.RenderHint.Antialiasing)
p.setBrush(QColor("#2563eb"))
p.setPen(Qt.PenStyle.NoPen)
p.drawRoundedRect(QRectF(8, 8, 240, 240), 56, 56)
# lab
lip = QPainterPath()
lip.moveTo(40, 128)
lip.cubicTo(70, 78, 105, 92, 128, 104)
lip.cubicTo(151, 92, 186, 78, 216, 128)
lip.cubicTo(180, 186, 76, 186, 40, 128)
p.setBrush(QColor("#ffffff"))
p.drawPath(lip)
pen = QPen(QColor("#2563eb"), 8)
pen.setCapStyle(Qt.PenCapStyle.RoundCap)
p.setPen(pen)
p.drawLine(QPointF(58, 128), QPointF(198, 128))
# tovush to'lqinlari
pen = QPen(QColor("#bfdbfe"), 9)
pen.setCapStyle(Qt.PenCapStyle.RoundCap)
p.setPen(pen)
p.setBrush(Qt.BrushStyle.NoBrush)
for r in (24, 44):
    p.drawArc(QRectF(200 - r, 52 - r, 2 * r, 2 * r), -30 * 16, 60 * 16)
p.end()
out = Path(__file__).resolve().parents[1] / "assets"
img.save(str(out / "sado.png"))
ok = img.scaled(256, 256).save(str(out / "sado.ico"))
print("ico:", ok)
