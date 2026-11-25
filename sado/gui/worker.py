"""Ishlov beruvchi oqim: kamera -> MediaPipe -> VAD. Interfeysga signal yuboradi."""
from __future__ import annotations

import time

import cv2
import numpy as np
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from ..camera import Camera
from ..config import ROOT
from ..features import LipExtractor
from ..security import verify_model
from ..vad import VisualVAD


class Worker(QThread):
    frame = Signal(QImage)
    status = Signal(dict)            # fps, activity, active, warnings, face
    segment = Signal(object, float)  # (T,D) massiv, gap tugagan vaqt (monotonic)
    vad_start = Signal()
    error = Signal(str)

    def __init__(self, cfg: dict):
        super().__init__()
        self.cfg = cfg
        self._run = True
        self.paused_vad = False

    def stop(self) -> None:
        self._run = False
        self.wait(3000)

    def run(self) -> None:
        cam_cfg = self.cfg["camera"]
        try:
            model = ROOT / self.cfg["model"]["face_landmarker"]
            verify_model(model)
            ext = LipExtractor(model)
            cam = Camera(cam_cfg["index"], cam_cfg["width"], cam_cfg["height"],
                         cam_cfg["fps"], cam_cfg.get("mirror", True))
            cam.start()
        except Exception as e:  # noqa: BLE001
            self.error.emit(str(e))
            return
        vad = VisualVAD(self.cfg["vad"], fps=float(cam_cfg["fps"]))
        seq = -1
        t_start = time.monotonic()
        fps_t, fps_n, fps = time.monotonic(), 0, 0.0
        try:
            while self._run:
                seq, ts, frame = cam.read(seq)
                if frame is None:
                    continue
                f = ext.process(frame, int((ts - t_start) * 1000))
                ev = None
                if f.ok and not self.paused_vad:
                    ev = vad.update(f.vec, f.openness, f.bs)
                elif not f.ok:
                    ev = vad.lost()
                if ev is not None:
                    if ev.kind == "start":
                        self.vad_start.emit()
                    elif ev.kind == "end":
                        self.segment.emit(ev.frames, time.monotonic())

                fps_n += 1
                now = time.monotonic()
                if now - fps_t >= 1.0:
                    fps = fps_n / (now - fps_t)
                    fps_t, fps_n = now, 0
                    vad.set_fps(fps)

                self._draw(frame, f, vad.active)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                h, w = rgb.shape[:2]
                img = QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
                self.frame.emit(img)
                self.status.emit({"fps": fps, "activity": vad.activity, "active": vad.active,
                                  "warnings": f.warnings, "face": f.ok,
                                  "openness": f.openness})
        finally:
            cam.stop()
            ext.close()

    @staticmethod
    def _draw(frame: np.ndarray, f, active: bool) -> None:
        if not f.ok or f.lip_px is None:
            return
        color = (60, 200, 90) if active else (230, 180, 60)
        pts = f.lip_px.astype(np.int32)
        cv2.polylines(frame, [pts[:20]], True, color, 2, cv2.LINE_AA)
        cv2.polylines(frame, [pts[20:]], True, color, 1, cv2.LINE_AA)
        x0, y0, x1, y1 = f.mouth_box
        cv2.rectangle(frame, (x0, y0), (x1, y1), color, 1, cv2.LINE_AA)
