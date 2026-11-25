"""Xavfsizlik: internetni bloklash va model fayllarini SHA-256 bilan tekshirish."""
from __future__ import annotations

import hashlib
import json
import os
import socket
from pathlib import Path

from .config import MODELS_DIR

_LOCAL = {"127.0.0.1", "::1", "localhost"}
_installed = False


class OfflineViolation(RuntimeError):
    pass


def enable_offline_guard() -> None:
    """Ishlash paytida tashqi tarmoqqa ulanishni taqiqlaydi (faqat localhost ruxsat)."""
    global _installed
    if _installed:
        return
    orig_connect = socket.socket.connect
    orig_cc = socket.create_connection

    def _host(addr):
        return addr[0] if isinstance(addr, tuple) else addr

    def guarded_connect(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6) and _host(address) not in _LOCAL:
            raise OfflineViolation(f"Sado oflayn rejimda: tarmoqqa chiqish taqiqlangan ({address})")
        return orig_connect(self, address)

    def guarded_cc(address, *a, **kw):
        if _host(address) not in _LOCAL:
            raise OfflineViolation(f"Sado oflayn rejimda: tarmoqqa chiqish taqiqlangan ({address})")
        return orig_cc(address, *a, **kw)

    socket.socket.connect = guarded_connect  # type: ignore[method-assign]
    socket.create_connection = guarded_cc  # type: ignore[assignment]
    os.environ["SADO_OFFLINE"] = "1"
    _installed = True


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


LOCK_FILE = MODELS_DIR.parent / "models.lock"


def read_lock() -> dict:
    if LOCK_FILE.exists():
        return json.loads(LOCK_FILE.read_text(encoding="utf-8"))
    return {}


def verify_model(path: Path) -> None:
    """Model fayli models.lock dagi xeshga mos kelmasa, xato beradi."""
    lock = read_lock()
    name = path.name
    if name not in lock:
        raise RuntimeError(f"{name} models.lock da yo'q. Avval: python -m sado download-models")
    actual = sha256_file(path)
    if actual != lock[name]["sha256"]:
        raise RuntimeError(f"{name} xeshi mos emas! Fayl o'zgartirilgan bo'lishi mumkin.")
