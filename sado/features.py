"""M1: MediaPipe orqali lab nuqtalari va xususiyat vektori.

Har kadr uchun:
  * 40 ta lab nuqtasi (20 tashqi + 20 ichki) -> normallashtirilgan 80 ta koordinata
  * og'izga oid ifoda koeffitsientlari (blendshapes)
  * og'iz ochilishi (ichki lablar orasidagi masofa / og'iz kengligi)
Va kamera sifati tekshiruvi: yorug'lik, masofa, bosh burilishi.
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
NOSE_TIP, FACE_L, FACE_R = 1, 234, 454

MOUTH_BLENDSHAPES = [
    "jawOpen", "jawForward", "jawLeft", "jawRight", "mouthClose", "mouthFunnel",
    "mouthPucker", "mouthLeft", "mouthRight", "mouthSmileLeft", "mouthSmileRight",
    "mouthFrownLeft", "mouthFrownRight", "mouthDimpleLeft", "mouthDimpleRight",
    "mouthStretchLeft", "mouthStretchRight", "mouthRollLower", "mouthRollUpper",
    "mouthShrugLower", "mouthShrugUpper", "mouthPressLeft", "mouthPressRight",
    "mouthLowerDownLeft", "mouthLowerDownRight", "mouthUpperUpLeft", "mouthUpperUpRight",
    "cheekPuff",
]
N_COORD = len(LIP_IDX) * 2          # 80
N_BS = len(MOUTH_BLENDSHAPES)       # 28
FEAT_DIM = N_COORD + N_BS + 1       # 109
BS_WEIGHT = 3.0                     # ifoda koeffitsientlari 0..1 oralig'ida, kuchaytiramiz
OPEN_WEIGHT = 4.0


@dataclass
class FrameFeatures:
    ok: bool
    vec: np.ndarray | None = None          # FEAT_DIM
    openness: float = 0.0
    lip_px: np.ndarray | None = None       # (40,2) piksel, chizish uchun
    mouth_box: tuple[int, int, int, int] | None = None
    warnings: list[str] = field(default_factory=list)
    bs: np.ndarray | None = None


def normalize_lips(pts: np.ndarray) -> np.ndarray:
    """(40,2) piksel nuqtalar -> markazlashgan, og'iz kengligiga bo'lingan, egilishi to'g'rilangan."""
    li = LIP_IDX.index(CORNER_L)
    ri = LIP_IDX.index(CORNER_R)
    left, right = pts[li], pts[ri]
    center = (left + right) / 2.0
    d = right - left
    width = float(np.hypot(*d)) or 1.0
    ang = np.arctan2(d[1], d[0])
    c, s = np.cos(-ang), np.sin(-ang)
    rot = np.array([[c, -s], [s, c]])
    return ((pts - center) @ rot.T) / width


def build_vector(norm_pts: np.ndarray, bs: np.ndarray, openness: float) -> np.ndarray:
    return np.concatenate([norm_pts.reshape(-1), bs * BS_WEIGHT,
                           [openness * OPEN_WEIGHT]]).astype(np.float32)


class LipExtractor:
    """MediaPipe Face Landmarker (VIDEO rejimi) o'rami."""

    def __init__(self, model_path: Path):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision

        self._mp = mp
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
        allpts = np.array([[p.x * w, p.y * h] for p in lms], dtype=np.float32)
        pts = allpts[LIP_IDX]
        norm = normalize_lips(pts)

        bs = np.zeros(N_BS, dtype=np.float32)
        if res.face_blendshapes:
            m = {c.category_name: c.score for c in res.face_blendshapes[0]}
            bs = np.array([m.get(n, 0.0) for n in MOUTH_BLENDSHAPES], dtype=np.float32)

        width = float(np.linalg.norm(allpts[CORNER_R] - allpts[CORNER_L])) or 1.0
        openness = float(np.linalg.norm(allpts[INNER_BOTTOM] - allpts[INNER_TOP])) / width

        x0, y0 = pts.min(axis=0)
        x1, y1 = pts.max(axis=0)
        pad = 0.35 * (x1 - x0)
        box = (int(max(0, x0 - pad)), int(max(0, y0 - pad)),
               int(min(w, x1 + pad)), int(min(h, y1 + pad)))

        warnings = quality_warnings(frame_bgr, allpts, box, w)
        return FrameFeatures(ok=True, vec=build_vector(norm, bs, openness), openness=openness,
                             lip_px=pts, mouth_box=box, warnings=warnings, bs=bs)


def quality_warnings(frame: np.ndarray, allpts: np.ndarray, box, w: int) -> list[str]:
    """Hisobotdagi tavsiya: ilova sharoitni o'zi tekshirib ogohlantiradi."""
    out = []
    face_w = float(np.linalg.norm(allpts[FACE_R] - allpts[FACE_L]))
    if face_w < 0.16 * w:
        out.append("Yaqinroq keling")
    elif face_w > 0.75 * w:
        out.append("Biroz uzoqlashing")
    x0, y0, x1, y1 = box
    roi = frame[y0:y1, x0:x1]
    if roi.size:
        lum = float(cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY).mean())
        if lum < 55:
            out.append("Yorug'lik kam")
        elif lum > 225:
            out.append("Yorug'lik juda kuchli")
    # Bosh burilishi: burun uchining yuz o'rtasidan siljishi
    mid = (allpts[FACE_L, 0] + allpts[FACE_R, 0]) / 2
    if face_w > 0 and abs(allpts[NOSE_TIP, 0] - mid) / face_w > 0.18:
        out.append("Kameraga to'g'ri qarang")
    return out
