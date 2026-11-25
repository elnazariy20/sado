"""Kechikish tahlili: kamera rejimlari (format, o'lcham, ekspozitsiya) va ishlov bosqichlari vaqti.

Ishlatish: .venv\\Scripts\\python.exe scripts\\latency_probe.py
"""
import time

import cv2
import numpy as np

from sado.config import ROOT, load_config
from sado.features import LipExtractor


def probe(fourcc, w, h, exposure=None, secs=3.0):
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if fourcc:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*fourcc))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
    cap.set(cv2.CAP_PROP_FPS, 30)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    if exposure is not None:
        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
        cap.set(cv2.CAP_PROP_EXPOSURE, exposure)
    for _ in range(10):
        cap.read()
    t0, n, br = time.perf_counter(), 0, []
    last = None
    while time.perf_counter() - t0 < secs:
        ok, f = cap.read()
        if ok:
            n += 1
            br.append(float(f.mean()))
            last = f
    fps = n / (time.perf_counter() - t0)
    got = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    fc = int(cap.get(cv2.CAP_PROP_FOURCC))
    cap.release()
    name = "".join(chr((fc >> 8 * i) & 0xFF) for i in range(4))
    return fps, got, name, np.mean(br) if br else 0, last


print("== Kamera rejimlari")
best = None
for fourcc in [None, "MJPG"]:
    for (w, h) in [(1280, 720), (640, 480)]:
        fps, got, name, br, last = probe(fourcc, w, h)
        print(f"  {str(fourcc):5} so'ralgan {w}x{h} -> {got[0]}x{got[1]} {name}: {fps:5.1f} kadr/s, yorug'lik {br:5.1f}")
        if fourcc == "MJPG" and w == 1280:
            best = last
for e in [-5, -6, -7]:
    fps, got, name, br, _ = probe("MJPG", 1280, 720, exposure=e)
    print(f"  MJPG 1280x720 ekspozitsiya {e}: {fps:5.1f} kadr/s, yorug'lik {br:5.1f}")

print("== Ishlov bosqichlari (MediaPipe + xususiyatlar)")
cfg = load_config()
ext = LipExtractor(ROOT / cfg["model"]["face_landmarker"], want_roi=True)
frame = best
ts = []
for i in range(40):
    t0 = time.perf_counter()
    f = ext.process(frame, i * 33)
    ts.append((time.perf_counter() - t0) * 1000)
print(f"  to'liq process() 1280x720: o'rtacha {np.mean(ts[5:]):.1f} ms (yuz topildi: {f.ok})")
small = cv2.resize(frame, (640, 360), interpolation=cv2.INTER_AREA)
ts = []
for i in range(40):
    t0 = time.perf_counter()
    ext.process(small, 2000 + i * 33)
    ts.append((time.perf_counter() - t0) * 1000)
print(f"  to'liq process() 640x360: o'rtacha {np.mean(ts[5:]):.1f} ms")
ext.close()
