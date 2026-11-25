"""O'zbekcha oflayn ovozni (Silero) sinash: qurilma, birinchi yuklanish va har ibora vaqti.

Ishlatish: .venv\\Scripts\\python.exe scripts\\tts_bench.py [auto|cuda|cpu]
Natija: scripts/tts_bench_<qurilma>.wav (bir nechta ibora ketma-ket)
"""
import sys
import time

import numpy as np
import soundfile as sf
import io

from sado import voice as V
from sado.config import ROOT, load_phrases

dev = sys.argv[1] if len(sys.argv) > 1 else "auto"
V.setup_tts({"tts": {"device": dev}}, ROOT)
phs = [p.text for p in load_phrases("uz")[:10]]
t0 = time.perf_counter()
first = V.tts(phs[0], "uz")
t_first = time.perf_counter() - t0
times, wavs = [], [first]
for t in phs[1:]:
    t0 = time.perf_counter()
    wavs.append(V.tts(t, "uz"))
    times.append((time.perf_counter() - t0) * 1000)
vram = ""
try:
    import torch
    if torch.cuda.is_available():
        vram = f", VRAM ajratilgan {torch.cuda.memory_allocated() / 2**20:.0f} MB"
except Exception:  # noqa: BLE001
    pass
print(f"qurilma: {V._SILERO.device}{vram}")
print(f"birinchi (model yuklash bilan): {t_first:.1f} s")
print(f"keyingi iboralar: o'rtacha {np.mean(times):.0f} ms, eng ko'pi {np.max(times):.0f} ms")
audio = np.concatenate([sf.read(io.BytesIO(w), dtype="float32")[0] for w in wavs])
out = ROOT / "scripts" / f"tts_bench_{V._SILERO.device}.wav"
sf.write(out, audio, V.SileroTTS.RATE)
print("yozildi:", out)
