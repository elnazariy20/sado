"""M5: Tanuvchi. v0 = tezkor kosinus filtri + DTW, ishonch va margin.

Recognizer interfeysi bitta: keyin v1 (neyron enkoder) shu interfeys bilan almashtiriladi.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np


@dataclass
class Candidate:
    phrase_id: str
    distance: float


@dataclass
class Result:
    decision: str                  # "auto" | "choose" | "reject" | "empty"
    candidates: list[Candidate]
    margin: float
    ms: float


class Recognizer:
    """Umumiy interfeys."""

    def recognize(self, seq: np.ndarray, templates: dict[str, list[np.ndarray]]) -> Result:
        raise NotImplementedError


def resample(seq: np.ndarray, n: int) -> np.ndarray:
    t = len(seq)
    if t == n:
        return seq
    idx = np.linspace(0, t - 1, n)
    lo = np.floor(idx).astype(int)
    hi = np.minimum(lo + 1, t - 1)
    w = (idx - lo)[:, None]
    return seq[lo] * (1 - w) + seq[hi] * w


def add_deltas(seq: np.ndarray) -> np.ndarray:
    """Harakat tezligini qo'shamiz: lab o'qishda shakl o'zgarishi shaklning o'zidan muhimroq."""
    d = np.gradient(seq, axis=0) if len(seq) > 1 else np.zeros_like(seq)
    return np.concatenate([seq, 2.0 * d], axis=1)


def dtw_distance(a: np.ndarray, b: np.ndarray, band_ratio: float = 0.35) -> float:
    """Sakoe-Chiba oynali DTW, yo'l uzunligiga normallashtirilgan."""
    n, m = len(a), len(b)
    cost = np.sqrt(((a[:, None, :] - b[None, :, :]) ** 2).sum(-1))
    band = max(int(band_ratio * max(n, m)), abs(n - m) + 1)
    inf = np.inf
    D = np.full((n + 1, m + 1), inf)
    D[0, 0] = 0.0
    for i in range(1, n + 1):
        j0 = max(1, int(i * m / n) - band)
        j1 = min(m, int(i * m / n) + band)
        prev = D[i - 1]
        cur = D[i]
        ci = cost[i - 1]
        for j in range(j0, j1 + 1):
            best = prev[j - 1]
            if prev[j] < best:
                best = prev[j]
            if cur[j - 1] < best:
                best = cur[j - 1]
            cur[j] = ci[j - 1] + best
    return float(D[n, m] / (n + m))


class Normalizer:
    """Profilning barcha namunalari bo'yicha z-normallashtirish (har odamga moslashadi)."""

    def __init__(self, templates: dict[str, list[np.ndarray]]):
        allf = [s for lst in templates.values() for s in lst]
        if allf:
            cat = np.concatenate(allf)
            self.mu = cat.mean(0)
            self.sd = cat.std(0) + 1e-3
        else:
            self.mu, self.sd = 0.0, 1.0

    def __call__(self, seq: np.ndarray) -> np.ndarray:
        # har gapning o'z o'rtachasini ham ayiramiz: bosh holati, masofa farqlarini kamaytiradi
        z = (seq - self.mu) / self.sd
        return z - z.mean(0, keepdims=True) * 0.5


class DTWRecognizer(Recognizer):
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self._cache_key = None
        self._prep: dict[str, list[np.ndarray]] = {}
        self._fast: list[tuple[str, np.ndarray]] = []
        self._norm: Normalizer | None = None

    def _prepare(self, templates: dict[str, list[np.ndarray]]) -> None:
        key = tuple((k, len(v), id(v[-1]) if v else 0) for k, v in sorted(templates.items()))
        if key == self._cache_key:
            return
        self._cache_key = key
        self._norm = Normalizer(templates)
        n = int(self.cfg["resample_len"])
        self._prep, self._fast = {}, []
        for pid, lst in templates.items():
            self._prep[pid] = [add_deltas(self._norm(s)) for s in lst]
            for s in self._prep[pid]:
                v = resample(s, n).reshape(-1)
                self._fast.append((pid, v / (np.linalg.norm(v) + 1e-9)))

    def recognize(self, seq: np.ndarray, templates: dict[str, list[np.ndarray]]) -> Result:
        t0 = time.perf_counter()
        templates = {k: v for k, v in templates.items() if v}
        if not templates:
            return Result("empty", [], 0.0, 0.0)
        self._prepare(templates)
        q = add_deltas(self._norm(seq))

        # 1) tezkor filtr: kosinus o'xshashlik -> eng yaxshi K ta ibora
        n = int(self.cfg["resample_len"])
        qv = resample(q, n).reshape(-1)
        qv = qv / (np.linalg.norm(qv) + 1e-9)
        best_sim: dict[str, float] = {}
        for pid, v in self._fast:
            s = float(qv @ v)
            if s > best_sim.get(pid, -2):
                best_sim[pid] = s
        top = sorted(best_sim, key=best_sim.get, reverse=True)[: int(self.cfg["prefilter_top"])]

        # 2) DTW faqat nomzodlar bilan
        band = float(self.cfg["band_ratio"])
        cands = []
        for pid in top:
            ds = sorted(dtw_distance(q, s, band) for s in self._prep[pid])
            # 2 ta eng yaqin namunaning o'rtachasi — tasodifiy o'xshashlikka chidamliroq
            d = float(np.mean(ds[:2])) if len(ds) > 1 else ds[0]
            cands.append(Candidate(pid, d))
        cands.sort(key=lambda c: c.distance)

        d1 = cands[0].distance
        d2 = cands[1].distance if len(cands) > 1 else d1 * 2
        margin = (d2 - d1) / (d2 + 1e-9)
        if d1 > float(self.cfg["reject_distance"]):
            decision = "reject"
        elif margin >= float(self.cfg["auto_margin"]):
            decision = "auto"
        else:
            decision = "choose"
        return Result(decision, cands[:3], margin, (time.perf_counter() - t0) * 1000)


def leave_one_out(templates: dict[str, list[np.ndarray]], cfg: dict) -> dict:
    """Profil namunalari bo'yicha aniqlikni o'lchash: har namunani olib qo'yib, qolganlari bilan tanish."""
    rec = DTWRecognizer(cfg)
    total = top1 = top3 = 0
    times = []
    for pid, lst in templates.items():
        if len(lst) < 2:
            continue
        for i in range(len(lst)):
            rest = {k: (v[:i] + v[i + 1:] if k == pid else v) for k, v in templates.items()}
            rest = {k: v for k, v in rest.items() if v}
            rec._cache_key = None
            r = rec.recognize(lst[i], rest)
            times.append(r.ms)
            total += 1
            ids = [c.phrase_id for c in r.candidates]
            top1 += bool(ids and ids[0] == pid)
            top3 += pid in ids
    return {
        "n": total,
        "top1": top1 / total if total else 0.0,
        "top3": top3 / total if total else 0.0,
        "ms_avg": float(np.mean(times)) if times else 0.0,
    }
