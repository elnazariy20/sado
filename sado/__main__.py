"""Sado buyruqlari:

  python -m sado app              ish stoli ilovasi (asosiy)
  python -m sado debug-camera     M1/M2 tekshiruvi: kamera, lab nuqtalari, FPS, VAD (OpenCV oynasi)
  python -m sado download-models  modellarni bir marta yuklash (internet kerak)
  python -m sado bench            DTW tezligini sintetik ma'lumotda o'lchash
"""
from __future__ import annotations

import sys
import time


def debug_camera() -> int:
    import cv2
    import numpy as np

    from .camera import Camera
    from .config import ROOT, load_config
    from .features import LipExtractor
    from .security import enable_offline_guard, verify_model
    from .vad import VisualVAD

    cfg = load_config()
    enable_offline_guard()
    model = ROOT / cfg["model"]["face_landmarker"]
    verify_model(model)
    ext = LipExtractor(model)
    c = cfg["camera"]
    cam = Camera(c["index"], c["width"], c["height"], c["fps"], c.get("mirror", True))
    cam.start()
    vad = VisualVAD(cfg["vad"], fps=c["fps"])
    seq, t0 = -1, time.monotonic()
    fps_t, n, fps, last_seg = time.monotonic(), 0, 0.0, ""
    print("debug-camera: chiqish uchun oynada Q yoki Esc bosing")
    try:
        while True:
            seq, ts, frame = cam.read(seq)
            if frame is None:
                continue
            t_proc = time.perf_counter()
            f = ext.process(frame, int((ts - t0) * 1000))
            proc_ms = (time.perf_counter() - t_proc) * 1000
            ev = vad.update(f.vec, f.openness, f.bs) if f.ok else vad.lost()
            if ev and ev.kind == "end":
                last_seg = f"oxirgi gap: {len(ev.frames)} kadr ({len(ev.frames) / max(fps, 1):.2f} s)"
            n += 1
            if time.monotonic() - fps_t >= 1:
                fps, n, fps_t = n / (time.monotonic() - fps_t), 0, time.monotonic()
                vad.set_fps(fps)
            if f.ok:
                col = (60, 200, 90) if vad.active else (230, 180, 60)
                cv2.polylines(frame, [f.lip_px[:20].astype(np.int32)], True, col, 2)
                cv2.polylines(frame, [f.lip_px[20:].astype(np.int32)], True, col, 1)
            lines = [f"FPS {fps:.0f}  ishlov {proc_ms:.0f} ms",
                     f"ochilish {f.openness:.3f}  faollik {vad.activity:.3f}  "
                     f"{'GAPIRYAPTI' if vad.active else 'jim'}",
                     last_seg] + f.warnings
            for i, s in enumerate(lines):
                cv2.putText(frame, s, (12, 30 + 28 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 0, 0), 4)
                cv2.putText(frame, s, (12, 30 + 28 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 1)
            cv2.imshow("Sado debug-camera", frame)
            if cv2.waitKey(1) & 0xFF in (27, ord("q")):
                break
    finally:
        cam.stop()
        ext.close()
        cv2.destroyAllWindows()
    return 0


def bench() -> int:
    import numpy as np

    from .config import load_config
    from .features import FEAT_DIM
    from .recognizer import DTWRecognizer

    cfg = load_config()["recognizer"]
    rng = np.random.default_rng(0)
    tm = {f"p{i}": [rng.normal(size=(rng.integers(25, 60), FEAT_DIM)).astype(np.float32)
                    for _ in range(5)] for i in range(50)}
    rec = DTWRecognizer(cfg)
    rec.recognize(tm["p0"][0], tm)
    ts = []
    for i in range(20):
        r = rec.recognize(tm[f"p{i}"][0] + 0.05, tm)
        ts.append(r.ms)
    print(f"50 ibora x 5 namuna: o'rtacha {np.mean(ts):.1f} ms, eng sekin {np.max(ts):.1f} ms")
    return 0


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "app"
    if cmd == "app":
        from .gui.app import run_app
        return run_app()
    if cmd == "debug-camera":
        return debug_camera()
    if cmd == "download-models":
        import runpy
        from .config import ROOT
        runpy.run_path(str(ROOT / "scripts" / "download_models.py"), run_name="__main__")
        return 0
    if cmd == "bench":
        return bench()
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
