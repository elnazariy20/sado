"""Modellarni bir marta yuklab olish. Internet FAQAT shu skriptda kerak.

python scripts/download_models.py

Har bir model models/ ga tushadi va SHA-256 xeshi models.lock ga yoziladi.
Keyingi har yuklashda ilova xeshni tekshiradi.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sado.security import LOCK_FILE, read_lock, sha256_file  # noqa: E402

MODELS = {
    "face_landmarker.task": {
        "url": "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
               "face_landmarker/float16/1/face_landmarker.task",
        "license": "Apache-2.0 (Google MediaPipe)",
        "stage": "v0",
    },
    "v5_cis_base.pt": {   # o'zbekcha oflayn ovoz (uzb_saida)
        "url": "https://models.silero.ai/models/tts/ru/v5_cis_base.pt",
        "license": "MIT (Silero)",
        "stage": "v0.3",
        "path": "silero/v5_cis_base.pt",
    },
}


def main() -> int:
    models_dir = ROOT / "models"
    models_dir.mkdir(exist_ok=True)
    lock = read_lock()
    for name, meta in MODELS.items():
        dst = models_dir / meta.get("path", name)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists():
            print(f"Yuklanmoqda: {name} ...")
            tmp = dst.with_suffix(".part")
            urllib.request.urlretrieve(meta["url"], tmp)
            tmp.replace(dst)
        digest = sha256_file(dst)
        if name in lock and lock[name]["sha256"] != digest:
            print(f"XATO: {name} xeshi models.lock bilan mos emas. Faylni o'chirib qayta yuklang.")
            return 1
        lock[name] = {"sha256": digest, "url": meta["url"], "license": meta["license"],
                      "stage": meta["stage"], "size": dst.stat().st_size}
        print(f"OK  {name}  {digest[:16]}...  {dst.stat().st_size // 1024} KB")
    LOCK_FILE.write_text(json.dumps(lock, indent=2, ensure_ascii=False), encoding="utf-8")
    print("models.lock yangilandi. Endi hammasi internetsiz ishlaydi.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
