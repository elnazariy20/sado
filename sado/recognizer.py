"""M5: Tanuvchi. v0 = tezkor kosinus filtri (matritsa ko'paytmasi) + DTW (numba), ishonch va margin.

Matematika:
  1. z-normallashtirish: z = (x - mu) / sigma  (mu, sigma — shu mijozning barcha namunalaridan)
  2. guruh og'irliklari: har guruh (koordinata, chuqurlik, geometriya, ifoda, piksel DCT)
     masofaga o'z ulushi bilan qo'shiladi: w_g = sqrt(ulush_g / o'lcham_g)
  3. tezlik (delta): x'_t = (x_{t+1} - x_{t-1}) / 2 — lab harakati yo'nalishi
  4. tezkor filtr: har ketma-ketlik 16 kadrga qayta namunalanadi, kosinus o'xshashlik = Q·T^T
  5. DTW: D(i,j) = d(i,j) + min(D(i-1,j), D(i,j-1), D(i-1,j-1)), Sakoe-Chiba oynasi,
     natija yo'l uzunligiga (n+m) bo'linadi
  6. margin = (d2 - d1) / d2 — eng yaxshi va ikkinchi iboralar orasidagi nisbiy farq
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from .features import FEAT_DIM, GROUPS

try:
    from numba import njit
except ImportError:  # numba bo'lmasa oddiy python (sekinroq)
    def njit(*a, **k):
        def deco(f):
            return f
        return deco(a[0]) if a and callable(a[0]) else deco

GROUP_SHARE = {"coord": 0.28, "depth": 0.10, "geom": 0.17, "bs": 0.20, "dct": 0.25}


def group_weights() -> np.ndarray:
    w = np.ones(FEAT_DIM, dtype=np.float32)
    for g, sl in GROUPS.items():
        n = sl.stop - sl.start
        w[sl] = np.sqrt(GROUP_SHARE[g] / n * FEAT_DIM)
    return w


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
    """Umumiy interfeys (v1 neyron enkoder ham shu interfeysni bajaradi)."""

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
    d = np.gradient(seq, axis=0) if len(seq) > 1 else np.zeros_like(seq)
    return np.ascontiguousarray(np.concatenate([seq, 1.5 * d], axis=1), dtype=np.float32)


@njit(cache=True, fastmath=True)
def _dtw_cost(C, band):
    """DTW dinamik dasturlash: C — oldindan hisoblangan (n, m) masofa matritsasi."""
    n, m = C.shape
    D = np.full((n + 1, m + 1), np.inf)
    D[0, 0] = 0.0
    for i in range(1, n + 1):
        c = int(i * m / n)
        j0 = max(1, c - band)
        j1 = min(m, c + band)
        for j in range(j0, j1 + 1):
            best = D[i - 1, j - 1]
            if D[i - 1, j] < best:
                best = D[i - 1, j]
            if D[i, j - 1] < best:
                best = D[i, j - 1]
            D[i, j] = C[i - 1, j - 1] + best
    return D[n, m] / (n + m)


def pairwise_dist(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Evklid masofa matritsasi: |a-b|^2 = |a|^2 + |b|^2 - 2 a·b  (BLAS matritsa ko'paytmasi)."""
    d2 = (a * a).sum(1)[:, None] + (b * b).sum(1)[None, :] - 2.0 * (a @ b.T)
    return np.sqrt(np.maximum(d2, 0.0)).astype(np.float64)


def dtw_distance(a: np.ndarray, b: np.ndarray, band_ratio: float = 0.35) -> float:
    n, m = len(a), len(b)
    band = max(int(band_ratio * max(n, m)), abs(n - m) + 1)
    return float(_dtw_cost(pairwise_dist(a.astype(np.float32), b.astype(np.float32)), band))


class Normalizer:
    """Profil namunalari bo'yicha z-normallashtirish + guruh og'irliklari."""

    def __init__(self, templates: dict[str, list[np.ndarray]]):
        allf = [s for lst in templates.values() for s in lst]
        self.w = group_weights()
        self.count = len(allf)
        if allf:
            cat = np.concatenate(allf)
            self.mu = cat.mean(0)
            self.sd = cat.std(0) + 1e-3
        else:
            self.mu, self.sd = np.zeros(FEAT_DIM, np.float32), np.ones(FEAT_DIM, np.float32)

    def __call__(self, seq: np.ndarray) -> np.ndarray:
        z = (seq - self.mu) / self.sd
        z = z - z.mean(0, keepdims=True) * 0.5   # bosh holati / masofa farqini kamaytirish
        return (z * self.w).astype(np.float32)


FAST_LEN = 12   # tezkor filtr: 12 kadr x 219 (deltasiz)


class DTWRecognizer(Recognizer):
    """Kesh: har namuna bir marta tayyorlanadi (id bo'yicha). Normallashtirish statistikasi
    namunalar soni 25% dan ko'p o'zgargandagina qayta hisoblanadi — yangi namuna qo'shish arzon."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self._cache_key = None
        self._prep: dict[str, list[np.ndarray]] = {}
        self._item_cache: dict[int, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
        self._fast_mat = np.zeros((0, 1), np.float32)
        self._fast_ids: list[str] = []
        self._fast_pos: list[int] = []
        self._norm: Normalizer | None = None
        self.reject = float("inf")

    def _prepare(self, templates: dict[str, list[np.ndarray]]) -> None:
        key = tuple((k, len(v), id(v[0]), id(v[-1])) for k, v in sorted(templates.items()) if v)
        if key == self._cache_key:
            return
        self._cache_key = key
        total = sum(len(v) for v in templates.values())
        renorm = self._norm is None or not (0.8 * self._norm.count <= total <= 1.25 * self._norm.count)
        if renorm:
            self._norm = Normalizer(templates)
            self._item_cache = {}
        alive = set()
        self._prep, rows, ids, pos = {}, [], [], []
        for pid, lst in templates.items():
            out = []
            for i, s in enumerate(lst):
                k = id(s)
                alive.add(k)
                if k not in self._item_cache:
                    z = self._norm(s)
                    full = add_deltas(z)
                    v = resample(z, FAST_LEN).reshape(-1)
                    self._item_cache[k] = (s, full, (v / (np.linalg.norm(v) + 1e-9)).astype(np.float32))
                _, full, v = self._item_cache[k]
                out.append(full)
                rows.append(v)
                ids.append(pid)
                pos.append(i)
            self._prep[pid] = out
        for k in list(self._item_cache):   # o'chirilgan namunalar keshdan chiqadi
            if k not in alive:
                del self._item_cache[k]
        self._fast_mat = np.stack(rows) if rows else np.zeros((0, 1), np.float32)
        self._fast_ids, self._fast_pos = ids, pos
        self._pid_arr = np.array(ids)
        if renorm or not np.isfinite(self.reject):
            self.reject = self._auto_reject()

    def _auto_reject(self) -> float:
        """Chegara = factor x (bir iboraning namunalari orasidagi eng yaqin DTW masofalar medianasi).

        Ya'ni yangi gap har qanday iboradan odatdagi farqdan ~2 baravar uzoq bo'lsa -> "Tushunmadim".
        """
        cfg = self.cfg.get("reject_distance", "auto")
        if cfg != "auto":
            return float(cfg)
        band = float(self.cfg["band_ratio"])
        pairs = [(pid, i) for pid, lst in self._prep.items() if len(lst) >= 2 for i in range(len(lst))]
        if len(pairs) < 4:
            return float("inf")
        rng = np.random.default_rng(1)
        if len(pairs) > 80:
            pairs = [pairs[j] for j in rng.choice(len(pairs), 80, replace=False)]
        ds = [min(dtw_distance(self._prep[pid][i], s, band)
                  for j, s in enumerate(self._prep[pid]) if j != i) for pid, i in pairs]
        self._reject_base = float(np.median(ds))
        return self._reject_base * float(self.cfg.get("reject_factor", 2.0))

    def recognize(self, seq: np.ndarray, templates: dict[str, list[np.ndarray]]) -> Result:
        t0 = time.perf_counter()
        templates = {k: v for k, v in templates.items() if v}
        if not templates:
            return Result("empty", [], 0.0, 0.0)
        self._prepare(templates)
        if getattr(self, "_reject_base", None) and self.cfg.get("reject_distance", "auto") == "auto":
            self.reject = self._reject_base * float(self.cfg.get("reject_factor", 2.0))
        z = self._norm(seq)
        v = resample(z, FAST_LEN).reshape(-1)
        return self._decide(self._rank(add_deltas(z), v / (np.linalg.norm(v) + 1e-9)), t0)

    def _rank(self, q: np.ndarray, qv: np.ndarray,
              exclude: tuple[str, int] | None = None) -> list[Candidate]:
        # 1) tezkor filtr: bitta matritsa-vektor ko'paytmasi bilan barcha namunalarga kosinus o'xshashlik
        sims = self._fast_mat @ qv
        if exclude is not None:
            for r, (pid, i) in enumerate(zip(self._fast_ids, self._fast_pos)):
                if pid == exclude[0] and i == exclude[1]:
                    sims[r] = -2.0
        order = np.argsort(-sims)
        top, seen = [], set()
        for r in order:
            pid = self._fast_ids[r]
            if pid not in seen:
                seen.add(pid)
                top.append(pid)
                if len(top) >= int(self.cfg["prefilter_top"]):
                    break

        # 2) DTW faqat nomzodlar bilan
        band = float(self.cfg["band_ratio"])
        cands = []
        for pid in top:
            ds = sorted(dtw_distance(q, s, band) for i, s in enumerate(self._prep[pid])
                        if exclude != (pid, i))
            if not ds:
                continue
            k = min(3, len(ds))
            cands.append(Candidate(pid, float(np.mean(ds[:k]))))   # 3 ta eng yaqin namuna o'rtachasi
        cands.sort(key=lambda c: c.distance)
        return cands

    def _decide(self, cands: list[Candidate], t0: float) -> Result:
        if not cands:
            return Result("empty", [], 0.0, 0.0)
        d1 = cands[0].distance
        d2 = cands[1].distance if len(cands) > 1 else d1 * 2
        margin = (d2 - d1) / (d2 + 1e-9)
        if not np.isfinite(self.reject):
            decision = "choose"          # chegara hali kalibrlanmagan: faqat tasdiqlash bilan
        elif d1 > self.reject:
            decision = "reject"
        elif margin >= float(self.cfg["auto_margin"]):
            decision = "auto"
        else:
            decision = "choose"
        return Result(decision, cands[:3], margin, (time.perf_counter() - t0) * 1000)


def leave_one_out(templates: dict[str, list[np.ndarray]], cfg: dict, limit: int = 600) -> dict:
    """Aniqlikni o'lchash: har namunani olib qo'yib, qolganlari bilan tanish."""
    rec = DTWRecognizer(cfg)
    templates = {k: v for k, v in templates.items() if v}
    rec._prepare(templates)
    total = top1 = top3 = 0
    times = []
    pairs = [(pid, i) for pid, lst in templates.items() if len(lst) >= 2 for i in range(len(lst))]
    if len(pairs) > limit:   # ko'p bo'lsa tasodifiy tanlab tekshiramiz
        sel = np.random.default_rng(0).choice(len(pairs), limit, replace=False)
        pairs = [pairs[j] for j in sorted(sel)]
    for pid, i in pairs:
        t0 = time.perf_counter()
        row = next(r for r, (p_, i_) in enumerate(zip(rec._fast_ids, rec._fast_pos)) if p_ == pid and i_ == i)
        r = rec._decide(rec._rank(rec._prep[pid][i], rec._fast_mat[row], exclude=(pid, i)), t0)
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


def gate_decision(decision: str, top_id: str | None, emergency_ids) -> str:
    """Xavfsizlik qoidasi: shoshilinch ibora ("Nafas ololmayapman" va h.k.) hech qachon avtomatik
    aytilmaydi — tanish qanchalik ishonchli bo'lmasin, tasdiq so'raladi ("confirm").
    Noto'g'ri tanilgan shoshilinch ibora xodimlarni behuda bezovta qiladi yoki ishonchni yo'qotadi."""
    if decision == "auto" and top_id is not None and top_id in emergency_ids:
        return "confirm"
    return decision
