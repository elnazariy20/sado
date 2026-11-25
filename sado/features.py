"""M1: Lab xususiyatlari — geometriya + 3D + piksel matritsasi.

Har kadr uchun 5 guruhli vektor (FEAT_DIM = 219):
  1. coord (80)  40 ta lab nuqtasi (x,y) — markazlashgan, og'iz kengligiga bo'lingan, egilish to'g'rilangan
  2. depth (40)  shu nuqtalarning z (chuqurlik) qiymati — lab cho'zilishi/burilishi ("o", "u")
  3. geom  (12)  aniq o'lchovlar: ichki/tashqi og'iz yuzasi (Gauss shoelace formulasi), 3 nuqtada
                 vertikal ochilish, lab qalinliklari, kenglik/balandlik nisbati, jag' ochilishi
  4. bs    (28)  MediaPipe og'iz ifoda koeffitsientlari (blendshapes)
  5. dct   (59)  og'iz qismining piksel matritsasi: affin almashtirish bilan tekislangan 64x32
                 kulrang tasvir -> 2D DCT (diskret kosinus o'zgartirish) -> past chastotali
                 koeffitsientlar (tish, til, lab ichi ko'rinishi — geometriyada yo'q ma'lumot)
Bundan tashqari, v1 neyron tarmog'i uchun 88x88 og'iz tasviri (roi) qaytariladi.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

OUTER_LIPS = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375,
              291, 409, 270, 269, 267, 0, 37, 39, 40, 185]
INNER_LIPS = [78, 95, 88, 178, 87, 14, 317, 402, 318, 324,
              308, 415, 310, 311, 312, 13, 82, 81, 80, 191]
LIP_IDX = OUTER_LIPS + INNER_LIPS
CORNER_L, CORNER_R = 61, 291
INNER_TOP, INNER_BOTTOM = 13, 14
OUTER_TOP, OUTER_BOTTOM = 0, 17
# ichki labda chap/o'ng vertikal juftlar (ochilishni 3 nuqtada o'lchash)
PAIR_L = (81, 178)
PAIR_R = (311, 402)
NOSE_TIP, FACE_L, FACE_R, CHIN, NOSE_BASE = 1, 234, 454, 152, 2

MOUTH_BLENDSHAPES = [
    "jawOpen", "jawForward", "jawLeft", "jawRight", "mouthClose", "mouthFunnel",
    "mouthPucker", "mouthLeft", "mouthRight", "mouthSmileLeft", "mouthSmileRight",
    "mouthFrownLeft", "mouthFrownRight", "mouthDimpleLeft", "mouthDimpleRight",
    "mouthStretchLeft", "mouthStretchRight", "mouthRollLower", "mouthRollUpper",
    "mouthShrugLower", "mouthShrugUpper", "mouthPressLeft", "mouthPressRight",
    "mouthLowerDownLeft", "mouthLowerDownRight", "mouthUpperUpLeft", "mouthUpperUpRight",
    "cheekPuff",
]

ROI_W, ROI_H = 64, 32          # DCT uchun tekislangan og'iz matritsasi
DCT_K = 8                      # 8x8 past chastota blokidan
ROI_NN = 88                    # v1 (Auto-AVSR) uchun og'iz tasviri

N_COORD, N_DEPTH, N_GEOM, N_BS = 80, 40, 12, len(MOUTH_BLENDSHAPES)
# DCT: 8x8 blok, DC (yorug'lik) va eng yuqori 4 tasi tashlanadi -> 59
_ZZ = sorted(((i, j) for i in range(DCT_K) for j in range(DCT_K)), key=lambda t: (t[0] + t[1], t[0]))
DCT_IDX = _ZZ[1:60]
N_DCT = len(DCT_IDX)

GROUPS = {
    "coord": slice(0, N_COORD),
    "depth": slice(N_COORD, N_COORD + N_DEPTH),
    "geom": slice(N_COORD + N_DEPTH, N_COORD + N_DEPTH + N_GEOM),
    "bs": slice(N_COORD + N_DEPTH + N_GEOM, N_COORD + N_DEPTH + N_GEOM + N_BS),
    "dct": slice(N_COORD + N_DEPTH + N_GEOM + N_BS, N_COORD + N_DEPTH + N_GEOM + N_BS + N_DCT),
}
FEAT_DIM = N_COORD + N_DEPTH + N_GEOM + N_BS + N_DCT   # 219
FEAT_VERSION = 3          # v3: har ibora vaqt bo'yicha RATE_HZ ga keltiriladi + One-Euro silliqlash
RATE_HZ = 25.0            # kanonik vaqt o'qi: kamera 15 yoki 30 kadr bersa ham ibora 25 Hz da saqlanadi
LEGACY_HZ = {2: 15.0}     # v2 namunalar kadr bo'yicha yozilgan; o'sha paytdagi kamera 15 kadr/s edi


@dataclass
class FrameFeatures:
    ok: bool
    vec: np.ndarray | None = None          # FEAT_DIM
    openness: float = 0.0
    lip_px: np.ndarray | None = None       # (40,2) piksel, chizish uchun
    mouth_box: tuple[int, int, int, int] | None = None
    warnings: list[str] = field(default_factory=list)
    bs: np.ndarray | None = None
    roi: np.ndarray | None = None          # (88,88) uint8
    roi_small: np.ndarray | None = None    # (32,64) float, ekranda ko'rsatish uchun


def _rotation(left: np.ndarray, right: np.ndarray):
    d = right - left
    width = float(np.hypot(d[0], d[1])) or 1.0
    ang = float(np.arctan2(d[1], d[0]))
    return (left + right) / 2.0, width, ang


def normalize_lips(pts: np.ndarray) -> np.ndarray:
    """(40,2) piksel nuqtalar -> markazlashgan, og'iz kengligiga bo'lingan, egilishi to'g'rilangan."""
    li, ri = LIP_IDX.index(CORNER_L), LIP_IDX.index(CORNER_R)
    center, width, ang = _rotation(pts[li], pts[ri])
    c, s = np.cos(-ang), np.sin(-ang)
    rot = np.array([[c, -s], [s, c]])
    return ((pts - center) @ rot.T) / width


def polygon_area(p: np.ndarray) -> float:
    """Gauss (shoelace) formulasi: A = 1/2 |sum(x_i*y_{i+1} - x_{i+1}*y_i)|."""
    x, y = p[:, 0], p[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y)))


def geometry(all2: np.ndarray, width: float) -> np.ndarray:
    def dist(a, b):
        return float(np.linalg.norm(all2[a] - all2[b])) / width
    inner = all2[INNER_LIPS]
    outer = all2[OUTER_LIPS]
    a_in = polygon_area(inner) / width ** 2
    a_out = polygon_area(outer) / width ** 2
    open_c = dist(INNER_TOP, INNER_BOTTOM)
    open_l = dist(*PAIR_L)
    open_r = dist(*PAIR_R)
    up_thick = dist(OUTER_TOP, INNER_TOP)
    lo_thick = dist(INNER_BOTTOM, OUTER_BOTTOM)
    outer_h = dist(OUTER_TOP, OUTER_BOTTOM)
    inner_w = dist(78, 308)
    jaw = dist(NOSE_BASE, CHIN)
    return np.array([a_in * 10, a_out * 4, open_c * 3, open_l * 3, open_r * 3, up_thick * 4,
                     lo_thick * 4, outer_h * 2, inner_w, a_in / (a_out + 1e-6), jaw,
                     (open_l - open_r) * 5], dtype=np.float32)


def mouth_roi(gray: np.ndarray, center, width: float, ang: float, out_w: int, out_h: int,
              scale_w: float = 1.6) -> np.ndarray:
    """Affin almashtirish: og'izni gorizontal tekislab, o'lchamini bir xil qilib kesib olish.

    M = T(out_center) * S(out_w / (scale_w*width)) * R(-ang) * T(-center)   (bitta warpAffine, sub-piksel)
    """
    s = out_w / (scale_w * width)
    c, si = np.cos(-ang) * s, np.sin(-ang) * s
    cx, cy = float(center[0]), float(center[1])
    M = np.array([[c, -si, out_w / 2 - (c * cx - si * cy)],
                  [si, c, out_h / 2 - (si * cx + c * cy)]], dtype=np.float32)
    return cv2.warpAffine(gray, M, (out_w, out_h), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REPLICATE)


def dct_features(roi: np.ndarray) -> np.ndarray:
    """Yorug'likdan mustaqil qilish (z-norm) -> 2D DCT -> zigzag tartibda past chastotalar."""
    f = roi.astype(np.float32)
    f = (f - f.mean()) / (f.std() + 1e-3)
    d = cv2.dct(f)
    return np.array([d[i, j] for i, j in DCT_IDX], dtype=np.float32) / 8.0


class LipExtractor:
    """MediaPipe Face Landmarker (VIDEO rejimi) o'rami."""

    def __init__(self, model_path: Path, want_roi: bool = True):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision

        self._mp = mp
        self.want_roi = want_roi
        opts = vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            output_face_blendshapes=True,
            min_face_detection_confidence=0.5,
            min_face_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self._lm = vision.FaceLandmarker.create_from_options(opts)
        self._last_ts = -1
        self._clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4))

    def close(self) -> None:
        self._lm.close()

    def process(self, frame_bgr: np.ndarray, ts_ms: int) -> FrameFeatures:
        if ts_ms <= self._last_ts:
            ts_ms = self._last_ts + 1
        self._last_ts = ts_ms
        h, w = frame_bgr.shape[:2]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        img = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        res = self._lm.detect_for_video(img, ts_ms)
        if not res.face_landmarks:
            return FrameFeatures(ok=False, warnings=["Yuz topilmadi — kameraga qarang"])

        lms = res.face_landmarks[0]
        all3 = np.array([[p.x * w, p.y * h, p.z * w] for p in lms], dtype=np.float32)
        all2 = all3[:, :2]
        pts = all2[LIP_IDX]
        center, width, ang = _rotation(all2[CORNER_L], all2[CORNER_R])

        norm = normalize_lips(pts)
        zc = (all3[CORNER_L, 2] + all3[CORNER_R, 2]) / 2
        depth = (all3[LIP_IDX, 2] - zc) / width
        depth = depth - depth.mean()

        bs = np.zeros(N_BS, dtype=np.float32)
        if res.face_blendshapes:
            m = {c.category_name: c.score for c in res.face_blendshapes[0]}
            bs = np.array([m.get(n, 0.0) for n in MOUTH_BLENDSHAPES], dtype=np.float32)

        geo = geometry(all2, width)
        openness = float(np.linalg.norm(all2[INNER_BOTTOM] - all2[INNER_TOP])) / width

        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        small = mouth_roi(gray, center, width, ang, ROI_W, ROI_H)
        small = self._clahe.apply(small)
        dct = dct_features(small)
        roi = None
        if self.want_roi:
            roi = mouth_roi(gray, center, width, ang, ROI_NN, ROI_NN, scale_w=1.9)

        vec = np.concatenate([norm.reshape(-1), depth * 4.0, geo, bs * 3.0, dct]).astype(np.float32)

        x0, y0 = pts.min(axis=0)
        x1, y1 = pts.max(axis=0)
        pad = 0.35 * (x1 - x0)
        box = (int(max(0, x0 - pad)), int(max(0, y0 - pad)),
               int(min(w, x1 + pad)), int(min(h, y1 + pad)))
        warnings = quality_warnings(gray, all2, box, w)
        return FrameFeatures(ok=True, vec=vec, openness=openness, lip_px=pts, mouth_box=box,
                             warnings=warnings, bs=bs, roi=roi, roi_small=small)


def quality_warnings(gray: np.ndarray, allpts: np.ndarray, box, w: int) -> list[str]:
    """Ilova sharoitni o'zi tekshirib ogohlantiradi."""
    out = []
    face_w = float(np.linalg.norm(allpts[FACE_R] - allpts[FACE_L]))
    if face_w < 0.16 * w:
        out.append("Yaqinroq keling")
    elif face_w > 0.75 * w:
        out.append("Biroz uzoqlashing")
    x0, y0, x1, y1 = box
    roi = gray[y0:y1, x0:x1]
    if roi.size:
        lum = float(roi.mean())
        if lum < 55:
            out.append("Yorug'lik kam")
        elif lum > 225:
            out.append("Yorug'lik juda kuchli")
        if (x1 - x0) < 60:
            out.append("Og'iz juda kichik ko'rinyapti — yaqinroq keling")
    mid = (allpts[FACE_L, 0] + allpts[FACE_R, 0]) / 2
    if face_w > 0 and abs(allpts[NOSE_TIP, 0] - mid) / face_w > 0.18:
        out.append("Kameraga to'g'ri qarang")
    return out


# ---------------------------------------------------------------- vaqt o'qi va silliqlash
def to_rate(seq: np.ndarray, ts: np.ndarray, hz: float = RATE_HZ) -> np.ndarray:
    """Notekis vaqtda olingan kadrlarni (ts, soniya) teng qadamli hz panjaraga chiziqli interpolyatsiya.

    Kamera yorug'likka qarab 15 yoki 30 kadr/s beradi; DTW va tezlik (delta) kadrlar soniga
    bog'liq bo'lgani uchun har ibora bir xil vaqt o'qiga keltiriladi.
    """
    ts = np.asarray(ts, np.float64)
    if len(seq) < 2 or ts[-1] - ts[0] <= 0:
        return seq.astype(np.float32)
    ts = np.maximum.accumulate(ts)              # monoton bo'lishi kafolatlanadi
    n = max(2, int(round((ts[-1] - ts[0]) * hz)) + 1)
    grid = ts[0] + np.arange(n) / hz
    idx = np.clip(np.searchsorted(ts, grid, side="right") - 1, 0, len(ts) - 2)
    span = ts[idx + 1] - ts[idx]
    w = np.where(span > 0, (grid - ts[idx]) / np.where(span > 0, span, 1), 0.0)
    w = np.clip(w, 0, 1)[:, None]
    return (seq[idx] * (1 - w) + seq[idx + 1] * w).astype(np.float32)


def nearest_rate(items: np.ndarray, ts: np.ndarray, hz: float = RATE_HZ) -> np.ndarray:
    """Tasvirlar (roi) uchun: interpolyatsiya emas, eng yaqin kadr (shu panjarada)."""
    ts = np.maximum.accumulate(np.asarray(ts, np.float64))
    if len(items) < 2 or ts[-1] - ts[0] <= 0:
        return items
    n = max(2, int(round((ts[-1] - ts[0]) * hz)) + 1)
    grid = ts[0] + np.arange(n) / hz
    j = np.clip(np.searchsorted(ts, grid), 1, len(ts) - 1)
    j = np.where(grid - ts[j - 1] < ts[j] - grid, j - 1, j)
    return items[j]


def retime(seq: np.ndarray, src_hz: float, dst_hz: float = RATE_HZ) -> np.ndarray:
    """Teng qadamli ketma-ketlikni boshqa chastotaga o'tkazish (eski v2 namunalar uchun)."""
    return to_rate(seq, np.arange(len(seq)) / src_hz, dst_hz)


class OneEuro:
    """One-Euro filtri (Casiez va b., CHI 2012): sekin harakatda titrashni kuchli so'ndiradi,
    tez harakatda deyarli kechikmaydi. Kesish chastotasi: fc = min_cutoff + beta * |dx/dt|."""

    def __init__(self, min_cutoff: float = 2.5, beta: float = 0.8, d_cutoff: float = 1.0):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.x = self.dx = None
        self.t = None

    @staticmethod
    def _alpha(fc, dt):
        tau = 1.0 / (2 * np.pi * fc)
        return 1.0 / (1.0 + tau / dt)

    def reset(self) -> None:
        self.x = self.dx = self.t = None

    def __call__(self, x: np.ndarray, t: float) -> np.ndarray:
        if self.x is None or self.t is None or t - self.t <= 0 or t - self.t > 0.5:
            self.x, self.dx, self.t = x.astype(np.float32), np.zeros_like(x, np.float32), t
            return self.x
        dt = t - self.t
        self.t = t
        dx = (x - self.x) / dt
        a_d = self._alpha(self.d_cutoff, dt)
        self.dx = a_d * dx + (1 - a_d) * self.dx
        fc = self.min_cutoff + self.beta * np.abs(self.dx)
        a = self._alpha(fc, dt)
        self.x = (a * x + (1 - a) * self.x).astype(np.float32)
        return self.x
