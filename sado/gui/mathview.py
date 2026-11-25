"""Lab matematikasini jonli ko'rsatish: 219 o'lchamli vektor, lab nuqtalari, o'lchovlar, gap matritsasi.

Hamma narsa haqiqiy hisoblangan sonlardan chiziladi (features.py dagi vektor), bezak emas.
"""
from __future__ import annotations

import time

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QGridLayout, QGroupBox, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout

from ..features import FEAT_DIM, GROUPS, N_COORD
from . import theme as T

MIN_BAND = 22   # piksel: eng kichik guruh polosasi
HIST = 90   # jonli matritsada ko'rsatiladigan oxirgi kadrlar soni (~3-6 s)

GROUP_NAMES = [("coord", "lab nuqtalari x,y (80)"), ("depth", "chuqurlik z (40)"),
               ("geom", "o'lchovlar (12)"), ("bs", "ifoda (28)"), ("dct", "piksel DCT (59)")]

# geom vektoridagi masshtablarni qaytarib, odam tushunadigan birlikka (og'iz kengligi = 1)
GEOM_ROWS = [
    ("Ochilish (markaz)", 2, 1 / 3), ("Ochilish (chap)", 3, 1 / 3), ("Ochilish (o'ng)", 4, 1 / 3),
    ("Ichki yuza", 0, 1 / 10), ("Tashqi yuza", 1, 1 / 4), ("Yuqori lab qalinligi", 5, 1 / 4),
    ("Pastki lab qalinligi", 6, 1 / 4), ("Lab balandligi", 7, 1 / 2), ("Ichki kenglik", 8, 1.0),
    ("Yuza nisbati", 9, 1.0), ("Jag' ochilishi", 10, 1.0), ("Assimetriya", 11, 1 / 5),
]


def heat_rgb(z: np.ndarray) -> np.ndarray:
    """z (taxminan -2.5..2.5) -> diverging rang: ko'k (manfiy) - karta foni (0) - marjon (musbat)."""
    t = np.clip(z / 2.5, -1, 1)[..., None]
    white = np.array([20, 28, 41], np.float32)       # 0 = fon rangi (qorong'i mavzu)
    blue = np.array([77, 140, 255], np.float32)
    red = np.array([255, 107, 107], np.float32)
    rgb = np.where(t < 0, white + (blue - white) * (-t), white + (red - white) * t)
    return np.ascontiguousarray(rgb.astype(np.uint8))


def zscore_rows(m: np.ndarray) -> np.ndarray:
    """(D, T) matritsa: har bir xususiyat (qator) vaqt bo'yicha standartlashtiriladi."""
    mu = m.mean(axis=1, keepdims=True)
    sd = m.std(axis=1, keepdims=True)
    return (m - mu) / (sd + 1e-4)


def matrix_pixmap(mat_dt: np.ndarray, w: int, h: int, title: str) -> QPixmap:
    """(D=219, T) matritsani issiqlik xaritasi qilib chizadi. Har guruh o'z polosasida
    (kichik guruhlar ham ko'rinadigan bo'lishi uchun polosa kamida MIN_BAND piksel)."""
    z = zscore_rows(mat_dt)
    pm = QPixmap(w, h)
    pm.fill(QColor(T.CARD))
    p = QPainter(pm)
    p.setFont(QFont("Segoe UI", 8))
    p.setPen(QColor(T.TEXT))
    p.drawText(4, 12, title)
    left, top = 150, 18
    area_w, area_h = w - left - 4, h - top - 2
    sizes = np.array([GROUPS[k].stop - GROUPS[k].start for k, _ in GROUP_NAMES], float)
    band = np.maximum(MIN_BAND, area_h * sizes / sizes.sum())
    band = band * area_h / band.sum()
    y = float(top)
    for (k, name), bh in zip(GROUP_NAMES, band):
        rgb = heat_rgb(z[GROUPS[k]])
        d, t = rgb.shape[:2]
        img = QImage(rgb.data, t, d, 3 * t, QImage.Format.Format_RGB888).copy()
        p.drawImage(left, int(y), img.scaled(area_w, max(1, int(round(bh))),
                                             Qt.AspectRatioMode.IgnoreAspectRatio,
                                             Qt.TransformationMode.FastTransformation))
        p.setPen(QColor(T.MUTED))
        p.drawText(4, int(y + bh / 2 + 4), name)
        y += bh
        p.setPen(QPen(QColor(T.BORDER), 1))
        p.drawLine(left - 6, int(y), w - 4, int(y))
    p.end()
    return pm


class MathPanel(QGroupBox):
    """Jonli: og'iz piksel matritsasi, lab nuqtalari, 12 o'lchov, (219 x vaqt) vektor matritsasi."""

    def __init__(self):
        super().__init__("Lab matematikasi — jonli hisob")
        self.buf = np.zeros((HIST, FEAT_DIM), np.float32)
        self.n = 0
        self._last_draw = 0.0
        v = QVBoxLayout(self)

        top = QHBoxLayout()
        self.mouth_lbl = QLabel()
        self.mouth_lbl.setFixedSize(192, 96)
        self.mouth_lbl.setStyleSheet(f"background:{T.VIDEO_BG};border-radius:8px;border:1px solid {T.BORDER};")
        self.mouth_lbl.setToolTip("Og'iz piksel matritsasi: affin almashtirish bilan tekislangan 64×32 "
                                  "kulrang tasvir. Undan 2D DCT orqali 59 koeffitsient olinadi.")
        self.pts_lbl = QLabel()
        self.pts_lbl.setFixedSize(192, 96)
        self.pts_lbl.setStyleSheet(f"background:{T.VIDEO_BG};border-radius:8px;border:1px solid {T.BORDER};")
        self.pts_lbl.setToolTip("40 ta lab nuqtasi (normallangan: markaz 0, kenglik 1, egilish to'g'rilangan). "
                                "Rang = chuqurlik z.")
        cap1 = QLabel("64×32 piksel matritsa")
        cap2 = QLabel("40 nuqta (x, y, z)")
        for c in (cap1, cap2):
            c.setObjectName("muted")
        c1, c2 = QVBoxLayout(), QVBoxLayout()
        c1.addWidget(self.mouth_lbl)
        c1.addWidget(cap1)
        c1.addStretch()
        c2.addWidget(self.pts_lbl)
        c2.addWidget(cap2)
        c2.addStretch()
        top.addLayout(c1)
        top.addLayout(c2)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(0)
        self.geom_vals: list[QLabel] = []
        for i, (name, _, _) in enumerate(GEOM_ROWS[:8]):
            a = QLabel(name + ":")
            a.setObjectName("muted")
            b = QLabel("—")
            b.setStyleSheet(f"font-family:{T.MONO}; font-weight:600; color:{T.ACCENT_HI};")
            grid.addWidget(a, i, 0)
            grid.addWidget(b, i, 1)
            self.geom_vals.append(b)
        unit = QLabel("birlik: og'iz kengligi = 1")
        unit.setObjectName("muted")
        grid.addWidget(unit, 8, 0, 1, 2)
        top.addLayout(grid, 1)
        top.setAlignment(Qt.AlignmentFlag.AlignTop)
        v.addLayout(top)

        self.live_lbl = QLabel()
        self.live_lbl.setMinimumHeight(190)
        self.live_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.live_lbl.setToolTip("Har ustun = 1 kadr, har qator = vektorning 1 soni (219 ta). "
                                 "Rang: qizil = shu son o'rtachadan katta, ko'k = kichik.")
        v.addWidget(self.live_lbl)
        self.seg_lbl = QLabel()
        self.seg_lbl.setMinimumHeight(170)
        self.seg_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        v.addWidget(self.seg_lbl)
        self.seg_info = QLabel("Ibora aytilgach, uning to'liq matritsasi (25 Hz vaqt o'qida) shu yerda chiqadi.")
        self.seg_info.setObjectName("muted")
        self.seg_info.setWordWrap(True)
        v.addWidget(self.seg_info)

    # ---------------- kiruvchi ma'lumot
    def set_mouth(self, img: QImage) -> None:
        self.mouth_lbl.setPixmap(QPixmap.fromImage(img).scaled(
            self.mouth_lbl.size(), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation))

    def push(self, vec: np.ndarray) -> None:
        self.buf = np.roll(self.buf, -1, axis=0)
        self.buf[-1] = vec
        self.n += 1
        self._draw_points(vec)
        g = vec[GROUPS["geom"]]
        for lbl, (_, idx, k) in zip(self.geom_vals, GEOM_ROWS[:8]):
            lbl.setText(f"{g[idx] * k:7.3f}")
        now = time.monotonic()
        if self.n >= 2 and now - self._last_draw >= 0.12:   # matritsa rasmi ~8 Hz — video silliq qoladi
            self._last_draw = now
            m = self.buf[-min(self.n, HIST):].T
            w = max(300, self.live_lbl.width())
            self.live_lbl.setPixmap(matrix_pixmap(
                m, w, 190, f"Jonli vektor matritsasi: 219 son × oxirgi {m.shape[1]} kadr"))

    def show_segment(self, seq: np.ndarray, label: str = "") -> None:
        t = seq.shape[0]
        w = max(300, self.seg_lbl.width())
        self.seg_lbl.setPixmap(matrix_pixmap(seq.T, w, 170, f"Oxirgi ibora matritsasi: {t} qadam (25 Hz, {t / 25:.2f} s) × 219"))
        self.seg_info.setText(f"{label}{t} × 219 = {t * FEAT_DIM} son. Tanish shu matritsani namunalar bilan "
                              "DTW (vaqtni moslashtiruvchi masofa) orqali solishtiradi.")

    def _draw_points(self, vec: np.ndarray) -> None:
        w, h = self.pts_lbl.width(), self.pts_lbl.height()
        xy = vec[:N_COORD].reshape(-1, 2)
        z = vec[GROUPS["depth"]]
        pm = QPixmap(w, h)
        pm.fill(QColor(T.VIDEO_BG))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        sc = w * 0.62
        cx, cy = w / 2, h / 2
        pts = [QPointF(cx + x * sc, cy + y * sc) for x, y in xy]
        p.setPen(QPen(QColor(T.ACCENT_HI), 1.4))
        p.drawPolygon(QPolygonF(pts[:20]))
        p.setPen(QPen(QColor(T.LIP), 1.4))
        p.drawPolygon(QPolygonF(pts[20:]))
        zr = (z - z.min()) / (np.ptp(z) + 1e-6)
        p.setPen(Qt.PenStyle.NoPen)
        for pt, zz in zip(pts, zr):
            p.setBrush(QColor(int(255 * zz), int(220 - 120 * zz), int(255 * (1 - zz))))
            p.drawEllipse(pt, 2.2, 2.2)
        p.end()
        self.pts_lbl.setPixmap(pm)
