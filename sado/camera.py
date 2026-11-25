"""Kamera oqimi: alohida thread faqat eng oxirgi kadrni saqlaydi.

Ishlov sekinlashsa eski kadrlar tashlab yuboriladi — kechikish to'planmaydi.
"""
from __future__ import annotations

import threading
import time

import cv2
import numpy as np


class Camera:
    def __init__(self, index: int = 0, width: int = 1280, height: int = 720, fps: int = 30,
                 mirror: bool = True):
        self.index, self.width, self.height, self.fps, self.mirror = index, width, height, fps, mirror
        self._cap = None
        self._frame: np.ndarray | None = None
        self._ts = 0.0
        self._seq = 0
        self._lock = threading.Lock()
        self._run = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        cap = cv2.VideoCapture(self.index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap = cv2.VideoCapture(self.index)
        if not cap.isOpened():
            raise RuntimeError("Kamera ochilmadi. Boshqa dastur kamerani band qilmaganini tekshiring.")
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))   # 720p da USB tezligi
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        # Avto ekspozitsiya majburan yoqiladi: drayver qo'lda rejimni eslab qolsa tasvir qop-qora bo'ladi.
        # (Qorong'ida drayver o'zi 15 kadr/s ga tushadi — yorug' xonada 30 kadr/s.)
        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)
        self._cap = cap
        self._run = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="sado-camera")
        self._thread.start()

    def _loop(self) -> None:
        while self._run:
            ok, frame = self._cap.read()
            if not ok:
                time.sleep(0.01)
                continue
            if self.mirror:
                frame = cv2.flip(frame, 1)
            with self._lock:
                self._frame = frame
                self._ts = time.monotonic()
                self._seq += 1

    def read(self, last_seq: int = -1, timeout: float = 1.0):
        """Yangi kadrni kutadi. Qaytaradi: (seq, ts, frame) yoki (last_seq, 0, None)."""
        t_end = time.monotonic() + timeout
        while time.monotonic() < t_end:
            with self._lock:
                if self._frame is not None and self._seq != last_seq:
                    return self._seq, self._ts, self._frame
            time.sleep(0.002)
        return last_seq, 0.0, None

    def stop(self) -> None:
        self._run = False
        if self._thread:
            self._thread.join(timeout=1.0)
        if self._cap:
            self._cap.release()
            self._cap = None
