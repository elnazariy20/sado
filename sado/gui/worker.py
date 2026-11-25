"""Oqimlar:
  1. Camera thread   — faqat eng oxirgi kadrni saqlaydi (eski kadrlar tashlanadi)
  2. Worker (QThread) — MediaPipe + xususiyatlar + VAD; ekranga KICHRAYTIRILGAN kadr yuboradi
  3. RecognizerThread — DTW tanish (og'ir hisob) — interfeys hech qachon kutmaydi
Interfeys (asosiy oqim) faqat chizadi.
"""
from __future__ import annotations

import queue
import time

import cv2
import numpy as np
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from ..camera import Camera
from ..config import ROOT
from ..features import RATE_HZ, LipExtractor, OneEuro, nearest_rate, to_rate
from ..security import verify_model
from ..vad import VisualVAD


class Worker(QThread):
    frame = Signal(QImage)
    mouth = Signal(QImage)           # og'iz piksel matritsasi (64x32, kattalashtirilgan)
    feat = Signal(object)            # shu kadrning 219 o'lchamli vektori (ko'rsatish uchun)
    status = Signal(dict)
    segment = Signal(object, object, float)  # (T,D) xususiyatlar, (T,88,88) roi yoki None, vaqt
    vad_start = Signal()
    error = Signal(str)

    def __init__(self, cfg: dict):
        super().__init__()
        self.cfg = cfg
        self._run = True
        self.ui_busy = False         # interfeys oldingi kadrni chizmagan bo'lsa yangisini yubormaymiz

    def stop(self) -> None:
        self._run = False
        self.wait(3000)

    def run(self) -> None:
        cam_cfg = self.cfg["camera"]
        max_w = int(self.cfg.get("display", {}).get("max_width", 720))
        save_roi = bool(self.cfg["model"].get("save_roi", True))
        try:
            model = ROOT / self.cfg["model"]["face_landmarker"]
            verify_model(model)
            ext = LipExtractor(model, want_roi=save_roi)
            cam = Camera(cam_cfg["index"], cam_cfg["width"], cam_cfg["height"],
                         cam_cfg["fps"], cam_cfg.get("mirror", True))
            cam.start()
        except Exception as e:  # noqa: BLE001
            self.error.emit(str(e))
            return
        vad = VisualVAD(self.cfg["vad"], fps=float(cam_cfg["fps"]))
        sm = self.cfg.get("smoothing", {})
        euro = OneEuro(float(sm.get("min_cutoff", 2.5)), float(sm.get("beta", 0.8))) \
            if sm.get("enabled", True) else None
        cam_seq = -1   # kamera kadr hisoblagichi (ibora matritsasi bilan aralashtirmang)
        t_start = time.monotonic()
        fps_t, fps_n, fps, proc_ms = time.monotonic(), 0, 0.0, 0.0
        last_status = 0.0
        try:
            while self._run:
                cam_seq, ts, frame = cam.read(cam_seq)
                if frame is None:
                    continue
                t0 = time.perf_counter()
                f = ext.process(frame, int((ts - t_start) * 1000))
                if f.ok and euro is not None:
                    f.vec = euro(f.vec, ts)          # titrashni so'ndirish (kadr vaqti bilan)
                elif not f.ok and euro is not None:
                    euro.reset()
                ev = vad.update(f.vec, f.openness, f.bs, f.roi, ts) if f.ok else vad.lost()
                if ev is not None:
                    if ev.kind == "start":
                        self.vad_start.emit()
                    elif ev.kind == "end":
                        mat = to_rate(ev.frames, ev.ts, RATE_HZ)      # 15/30 kadr -> 25 Hz
                        rois = nearest_rate(ev.rois, ev.ts, RATE_HZ) if ev.rois is not None else None
                        self.segment.emit(mat, rois, time.monotonic())
                proc_ms = 0.8 * proc_ms + 0.2 * (time.perf_counter() - t0) * 1000

                fps_n += 1
                now = time.monotonic()
                if now - fps_t >= 1.0:
                    fps = fps_n / (now - fps_t)
                    fps_t, fps_n = now, 0
                    vad.set_fps(fps)

                if not self.ui_busy:
                    self.ui_busy = True
                    h, w = frame.shape[:2]
                    sc = min(1.0, max_w / w)
                    small = cv2.resize(frame, (int(w * sc), int(h * sc)), interpolation=cv2.INTER_AREA)
                    self._draw(small, f, vad.active, sc)
                    rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
                    hh, ww = rgb.shape[:2]
                    self.frame.emit(QImage(rgb.data, ww, hh, 3 * ww, QImage.Format.Format_RGB888).copy())
                    if f.ok and f.vec is not None:
                        self.feat.emit(f.vec.copy())
                    if f.roi_small is not None:
                        m = cv2.resize(f.roi_small, (256, 128), interpolation=cv2.INTER_NEAREST)
                        self.mouth.emit(QImage(m.data, 256, 128, 256,
                                               QImage.Format.Format_Grayscale8).copy())
                if now - last_status > 0.1:   # holat 10 marta/s yetarli
                    last_status = now
                    self.status.emit({"fps": fps, "activity": vad.activity, "active": vad.active,
                                      "warnings": f.warnings, "face": f.ok, "proc_ms": proc_ms,
                                      "openness": f.openness})
        finally:
            cam.stop()
            ext.close()

    @staticmethod
    def _draw(img: np.ndarray, f, active: bool, sc: float) -> None:
        if not f.ok or f.lip_px is None:
            return
        color = (60, 200, 90) if active else (230, 180, 60)
        pts = (f.lip_px * sc).astype(np.int32)
        cv2.polylines(img, [pts[:20]], True, color, 1, cv2.LINE_AA)
        cv2.polylines(img, [pts[20:]], True, color, 1, cv2.LINE_AA)
        for p in pts:
            cv2.circle(img, tuple(int(v) for v in p), 1, (255, 255, 255), -1, cv2.LINE_AA)


class RecognizerThread(QThread):
    """Tanish so'rovlarini navbat bilan bajaradi; natija signal orqali qaytadi."""
    done = Signal(object, object, float)   # Result, seq, t_end

    def __init__(self, recognizer):
        super().__init__()
        self.rec = recognizer
        self.q: queue.Queue = queue.Queue()

    def submit(self, seq: np.ndarray, templates: dict, t_end: float) -> None:
        self.q.put((seq, templates, t_end))

    def stop(self) -> None:
        self.q.put(None)
        self.wait(3000)

    def run(self) -> None:
        while True:
            job = self.q.get()
            if job is None:
                return
            seq, templates, t_end = job
            try:
                r = self.rec.recognize(seq, templates)
            except Exception:  # noqa: BLE001
                continue
            self.done.emit(r, seq, t_end)
