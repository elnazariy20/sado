"""M2: Vizual VAD — og'iz harakatidan gap boshlanishi va tugashini aniqlash (tugmasiz)."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np


@dataclass
class VadEvent:
    kind: str                     # "start" | "end" | "discard"
    frames: np.ndarray | None = None   # (T, D) faqat "end" da
    rois: np.ndarray | None = None     # (T, 88, 88) og'iz tasvirlari (bo'lsa)
    ts: np.ndarray | None = None       # (T,) har kadr vaqti, soniya


class VisualVAD:
    """Faollik = og'iz ochilishining tinch holatdan farqi + harakat tezligi + ifoda o'zgarishi.

    Tinch holat (baseline) jim paytda sekin yangilanadi, shuning uchun har odamga moslashadi.
    """

    def __init__(self, cfg: dict, fps: float = 30.0):
        self.cfg = cfg
        self.fps = fps
        self.on_th = cfg["on_threshold"]
        self.off_th = cfg["off_threshold"]
        self.on_frames = int(cfg["on_frames"])
        self.end_frames = max(1, int(cfg["end_silence_s"] * fps))
        self.min_frames = max(2, int(cfg["min_len_s"] * fps))
        self.max_frames = int(cfg["max_len_s"] * fps)
        self.pre = deque(maxlen=int(cfg["preroll_frames"]))
        self.rpre = deque(maxlen=int(cfg["preroll_frames"]))
        self.tpre = deque(maxlen=int(cfg["preroll_frames"]))
        self.reset()

    def reset(self) -> None:
        self.active = False
        self.buf: list[np.ndarray] = []
        self.rbuf: list = []
        self.tbuf: list[float] = []
        self.silence = 0
        self.above = 0
        self.baseline: float | None = None
        self.prev_open = None
        self.prev_bs = None
        self.activity = 0.0
        self.pre.clear()
        self.rpre.clear()
        self.tpre.clear()

    def set_fps(self, fps: float) -> None:
        if fps > 5:
            self.fps = fps
            self.end_frames = max(1, int(self.cfg["end_silence_s"] * fps))
            self.min_frames = max(2, int(self.cfg["min_len_s"] * fps))
            self.max_frames = int(self.cfg["max_len_s"] * fps)

    def _activity(self, openness: float, bs: np.ndarray | None) -> float:
        if self.baseline is None:
            self.baseline = openness
        vel = 0.0 if self.prev_open is None else abs(openness - self.prev_open)
        bs_d = 0.0
        if bs is not None and self.prev_bs is not None:
            bs_d = float(np.abs(bs - self.prev_bs).mean())
        self.prev_open, self.prev_bs = openness, bs
        raw = abs(openness - self.baseline) + 2.0 * vel + 1.5 * bs_d
        self.activity = 0.6 * self.activity + 0.4 * raw  # silliqlash
        if not self.active:
            self.baseline = 0.97 * self.baseline + 0.03 * openness
        return self.activity

    def lost(self) -> VadEvent | None:
        """Yuz yo'qolsa: faol gap bo'lsa yakunlaymiz."""
        if self.active:
            return self._finish()
        return None

    def update(self, vec: np.ndarray, openness: float, bs: np.ndarray | None,
               roi: np.ndarray | None = None, t: float | None = None) -> VadEvent | None:
        a = self._activity(openness, bs)
        if t is None:
            t = (self.tbuf[-1] if self.tbuf else (self.tpre[-1] if self.tpre else 0.0)) + 1.0 / self.fps
        if not self.active:
            self.pre.append(vec)
            self.rpre.append(roi)
            self.tpre.append(t)
            self.above = self.above + 1 if a > self.on_th else 0
            if self.above >= self.on_frames:
                self.active = True
                self.buf = list(self.pre)
                self.rbuf = list(self.rpre)
                self.tbuf = list(self.tpre)
                self.silence = 0
                return VadEvent("start")
            return None
        self.buf.append(vec)
        self.rbuf.append(roi)
        self.tbuf.append(t)
        self.silence = self.silence + 1 if a < self.off_th else 0
        if self.silence >= self.end_frames or len(self.buf) >= self.max_frames:
            return self._finish()
        return None

    def _finish(self) -> VadEvent:
        frames, rois, ts = self.buf, self.rbuf, self.tbuf
        if self.silence:
            cut = max(1, len(frames) - self.silence + 2)
            frames, rois, ts = frames[:cut], rois[:cut], ts[:cut]
        self.active = False
        self.buf, self.rbuf, self.tbuf = [], [], []
        self.rpre.clear()
        self.tpre.clear()
        self.above = 0
        self.silence = 0
        self.pre.clear()
        if len(frames) < self.min_frames:
            return VadEvent("discard")
        r = np.stack(rois) if rois and all(x is not None for x in rois) else None
        return VadEvent("end", np.stack(frames), r, np.asarray(ts, np.float64))
