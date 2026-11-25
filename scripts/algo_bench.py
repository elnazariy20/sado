"""Algoritm tajribasi (sun'iy, qayta takrorlanadigan): kamera tezligi o'zgarganda tanish aniqligi.

Har "ibora" = 219 o'lchamli silliq trayektoriya (tasodifiy asos funksiyalar yig'indisi).
Kalibrovka 15 kadr/s da, jonli aytish 30 kadr/s da (yorug'lik o'zgardi deb), shovqin va
gapirish tezligi (±20%) har gal har xil. Solishtiriladi:
  A) eski usul — kadrlar shundayligicha
  B) yangi usul — har ibora vaqt belgilari bo'yicha 25 Hz ga keltiriladi (to_rate)
  C) B + One-Euro silliqlash
Ishlatish: .venv\\Scripts\\python.exe scripts\\algo_bench.py
"""
from __future__ import annotations

import numpy as np

from sado.config import load_config
from sado.features import FEAT_DIM, RATE_HZ, OneEuro, to_rate
from sado.recognizer import DTWRecognizer

rng = np.random.default_rng(7)
N_PHRASE, N_TMPL, N_QUERY, NOISE = 30, 6, 6, 0.9


VISEMES = rng.normal(size=(8, FEAT_DIM)).astype(np.float32)   # umumiy lab shakllari (vizemalar)


def make_phrase():
    """Ibora = 3-6 vizema ketma-ketligi va har birining davomiyligi (iboralar vizemalarni bo'lishadi)."""
    k = int(rng.integers(3, 7))
    return rng.integers(0, len(VISEMES), k), rng.uniform(0.12, 0.3, k)


def sample(ph, fps, speed, noise):
    ids, durs = ph
    durs = durs / speed
    knots = np.r_[0, np.cumsum(durs)]
    d = knots[-1]
    n = int(np.ceil(d * fps))
    ts = np.sort(np.arange(n) / fps + rng.normal(0, 0.004, n))
    ts = np.clip(ts, 0, d)
    centers = (knots[:-1] + knots[1:]) / 2
    # vizemalar orasida silliq o'tish (lab bir shakldan ikkinchisiga sekin o'tadi)
    wts = np.exp(-((ts[:, None] - centers[None, :]) ** 2) / (2 * (0.6 * durs[None, :]) ** 2))
    wts /= wts.sum(1, keepdims=True)
    base = wts @ VISEMES[ids]
    x = base + rng.normal(0, noise, base.shape)
    return x.astype(np.float32), ts + 10.0


def smooth(x, ts):
    f = OneEuro()
    return np.stack([f(v, t) for v, t in zip(x, ts)])


def run(mode, qfps=30, noise=NOISE):
    phrases = [make_phrase() for _ in range(N_PHRASE)]
    cfg = load_config()["recognizer"]
    rec = DTWRecognizer(cfg)

    def prep(x, ts):
        if mode in ("B", "C"):
            if mode == "C":
                x = smooth(x, ts)
            return to_rate(x, ts, RATE_HZ)
        return x

    tm = {}
    for i, ph in enumerate(phrases):
        tm[f"p{i}"] = [prep(*sample(ph, 15, rng.uniform(0.8, 1.2), noise)) for _ in range(N_TMPL)]
    ok = tot = 0
    for i, ph in enumerate(phrases):
        for _ in range(N_QUERY):
            q = prep(*sample(ph, qfps, rng.uniform(0.8, 1.2), noise))
            r = rec.recognize(q, tm)
            ok += bool(r.candidates) and r.candidates[0].phrase_id == f"p{i}"
            tot += 1
    return ok / tot


if __name__ == "__main__":
    modes = [("A", "eski (kadrlar shundayligicha)"), ("B", "yangi: 25 Hz vaqt o'qi"),
             ("C", "yangi: 25 Hz + One-Euro")]
    for qfps, noise, title in [(30, NOISE, "namuna 15 kadr/s -> aytish 30 kadr/s, shovqin 0.9"),
                               (15, NOISE, "namuna 15 kadr/s -> aytish 15 kadr/s, shovqin 0.9"),
                               (30, 1.6, "namuna 15 kadr/s -> aytish 30 kadr/s, kuchli shovqin 1.6"),
                               (15, 1.6, "namuna 15 kadr/s -> aytish 15 kadr/s, kuchli shovqin 1.6")]:
        print(title)
        for mode, name in modes:
            rng = np.random.default_rng(7)
            VISEMES = rng.normal(size=(8, FEAT_DIM)).astype(np.float32)
            print(f"   {name:32s} top-1: {run(mode, qfps, noise) * 100:5.1f}%")
