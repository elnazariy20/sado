"""M3: Mijoz profili — UUID, PIN, AES-256-GCM shifrlash, eksport/import, audit.

profiles/<UUID>/
  profile.json        ochiq: id, taxallus, tillar, sana, versiya, scrypt tuzi (maxfiy emas)
  check.enc           PIN to'g'riligini tekshirish uchun
  samples.db          SQLite: har namuna = 1 qator, xususiyat matritsasi va og'iz tasvirlari shifrlangan
  voice/<til>/<id>.wav.enc
  audit.log           faqat amal va vaqt (gap matni yozilmaydi)
  lock.json           xato PIN urinishlari
PIN diskda saqlanmaydi; kalit PIN dan scrypt orqali olinadi.
"""
from __future__ import annotations

import io
import json
import os
import sqlite3
import threading
import time
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

import numpy as np
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from .config import PROFILES_DIR

MAGIC = b"SADO1"
CHECK_PLAIN = b"sado-pin-ok"
PROFILE_VERSION = 1


class PinError(Exception):
    pass


class LockedError(Exception):
    pass


def derive_key(pin: str, salt: bytes, n: int = 32768) -> bytes:
    return Scrypt(salt=salt, length=32, n=n, r=8, p=1).derive(pin.encode("utf-8"))


def encrypt(key: bytes, data: bytes, aad: bytes = b"") -> bytes:
    nonce = os.urandom(12)
    return MAGIC + nonce + AESGCM(key).encrypt(nonce, data, aad or None)


def decrypt(key: bytes, blob: bytes, aad: bytes = b"") -> bytes:
    if not blob.startswith(MAGIC):
        raise ValueError("Noma'lum fayl formati")
    nonce, ct = blob[5:17], blob[17:]
    return AESGCM(key).decrypt(nonce, ct, aad or None)


def list_profiles() -> list[dict]:
    out = []
    if PROFILES_DIR.exists():
        for d in sorted(PROFILES_DIR.iterdir()):
            pj = d / "profile.json"
            if pj.exists():
                out.append(json.loads(pj.read_text(encoding="utf-8")))
    return out


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


class Profile:
    """Ochilgan (PIN bilan) profil. Kalit faqat xotirada turadi."""

    def __init__(self, pid: str, key: bytes, cfg: dict):
        self.id = pid
        self.dir = PROFILES_DIR / pid
        self._key = key
        self.cfg = cfg
        self.meta = json.loads((self.dir / "profile.json").read_text(encoding="utf-8"))
        self.templates: dict[str, list[np.ndarray]] = self._load_templates()

    # ---------- yaratish / ochish ----------
    @staticmethod
    def create(name: str, pin: str, languages: list[str], cfg: dict) -> "Profile":
        if not (pin.isdigit() and 4 <= len(pin) <= 8):
            raise PinError("PIN 4–8 ta raqam bo'lishi kerak")
        pid = str(uuid.uuid4())
        d = PROFILES_DIR / pid
        (d / "voice").mkdir(parents=True)
        salt = os.urandom(16)
        n = int(cfg["security"]["scrypt_n"])
        meta = {
            "id": pid, "name": name, "languages": languages,
            "created": datetime.now().isoformat(timespec="seconds"),
            "version": PROFILE_VERSION, "salt": salt.hex(), "scrypt_n": n,
        }
        (d / "profile.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        key = derive_key(pin, salt, n)
        _write_atomic(d / "check.enc", encrypt(key, CHECK_PLAIN, pid.encode()))
        p = Profile(pid, key, cfg)
        p.audit("profil yaratildi")
        return p

    @staticmethod
    def open(pid: str, pin: str, cfg: dict) -> "Profile":
        d = PROFILES_DIR / pid
        meta = json.loads((d / "profile.json").read_text(encoding="utf-8"))
        lock_path = d / "lock.json"
        lock = json.loads(lock_path.read_text()) if lock_path.exists() else {"fails": 0, "until": 0}
        now = time.time()
        if lock.get("until", 0) > now:
            mins = int((lock["until"] - now) // 60) + 1
            raise LockedError(f"Profil vaqtincha bloklangan. {mins} daqiqadan keyin urinib ko'ring.")
        key = derive_key(pin, bytes.fromhex(meta["salt"]), int(meta.get("scrypt_n", 32768)))
        try:
            ok = decrypt(key, (d / "check.enc").read_bytes(), pid.encode()) == CHECK_PLAIN
        except Exception:
            ok = False
        if not ok:
            lock["fails"] = lock.get("fails", 0) + 1
            left = int(cfg["security"]["pin_max_attempts"]) - lock["fails"]
            if left <= 0:
                lock = {"fails": 0, "until": now + 60 * int(cfg["security"]["lockout_minutes"])}
                lock_path.write_text(json.dumps(lock))
                _audit_raw(d, "PIN xato: bloklandi")
                raise LockedError("PIN ko'p marta xato. Profil vaqtincha bloklandi.")
            lock_path.write_text(json.dumps(lock))
            _audit_raw(d, "PIN xato")
            raise PinError(f"PIN noto'g'ri. Qolgan urinish: {left}")
        lock_path.write_text(json.dumps({"fails": 0, "until": 0}))
        p = Profile(pid, key, cfg)
        p.audit("profil ochildi")
        return p

    # ---------- audit ----------
    def audit(self, action: str) -> None:
        _audit_raw(self.dir, action)

    # ---------- namunalar ----------
    # Namunalar SQLite bazada (samples.db): har namuna alohida qator, har qator alohida shifrlangan.
    #   feat — (T, 219) xususiyat matritsasi;  roi — (T, 88, 88) og'iz tasvirlari (v1 o'qitish uchun)
    def _db_open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.dir / "samples.db", check_same_thread=False)
        db.execute("""CREATE TABLE IF NOT EXISTS samples(
            id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL, created TEXT NOT NULL,
            frames INTEGER NOT NULL, ver INTEGER NOT NULL, src TEXT NOT NULL,
            feat BLOB NOT NULL, roi BLOB)""")
        db.execute("CREATE INDEX IF NOT EXISTS ix_key ON samples(key)")
        db.commit()
        return db

    def _load_templates(self) -> dict[str, list[np.ndarray]]:
        from .features import FEAT_DIM, FEAT_VERSION, LEGACY_HZ, retime
        self._db = self._db_open()
        self._dblock = threading.Lock()
        self._rowids: dict[str, list[int]] = {}
        out: dict[str, list[np.ndarray]] = {}
        vers = [FEAT_VERSION, *LEGACY_HZ]
        q = f"SELECT id, key, src, feat, ver FROM samples WHERE ver IN ({','.join('?' * len(vers))}) ORDER BY id"
        for rid, k, src, blob, ver in self._db.execute(q, vers):
            try:   # AAD = qator metadatasi: kalit/versiya/manba o'zgartirilsa shifr ochilmaydi
                raw = decrypt(self._key, blob, _aad("feat", k, ver, src))
            except Exception:  # noqa: BLE001
                continue       # buzilgan yoki o'zgartirilgan qator e'tiborsiz qoldiriladi
            a = np.load(io.BytesIO(raw), allow_pickle=False)
            if ver in LEGACY_HZ and a.ndim == 2:
                a = retime(a, LEGACY_HZ[ver])   # eski namuna: kadr o'qi -> 25 Hz vaqt o'qi
            if a.ndim == 2 and a.shape[1] == FEAT_DIM:
                out.setdefault(k, []).append(a)
                self._rowids.setdefault(k, []).append(rid)
        return out

    def save_templates(self) -> None:
        """Eski API bilan moslik: bazada har qo'shish darhol saqlanadi."""

    def add_template(self, key: str, seq: np.ndarray, roi: np.ndarray | None = None,
                     src: str = "enroll") -> None:
        from .features import FEAT_VERSION
        seq = seq.astype(np.float32)
        fb = io.BytesIO()
        np.save(fb, seq)
        roi_blob = None
        if roi is not None:
            rb = io.BytesIO()
            np.savez_compressed(rb, roi=roi.astype(np.uint8))
            roi_blob = encrypt(self._key, rb.getvalue(), _aad("roi", key, FEAT_VERSION, src))
        with self._dblock:
            cur = self._db.execute(
                "INSERT INTO samples(key, created, frames, ver, src, feat, roi) VALUES(?,?,?,?,?,?,?)",
                (key, datetime.now().isoformat(timespec="seconds"), len(seq), FEAT_VERSION, src,
                 encrypt(self._key, fb.getvalue(), _aad("feat", key, FEAT_VERSION, src)), roi_blob))
            self._db.commit()
        self.templates.setdefault(key, []).append(seq)
        self._rowids.setdefault(key, []).append(cur.lastrowid)
        mx = int(self.cfg["recognizer"]["max_templates"])
        while len(self.templates[key]) > mx:   # eng eski namuna chiqariladi
            self.templates[key].pop(0)
            self._delete_rows([self._rowids[key].pop(0)])

    def undo_last(self, key: str) -> bool:
        if self._rowids.get(key):
            self.templates[key].pop()
            self._delete_rows([self._rowids[key].pop()])
            return True
        return False

    def _delete_rows(self, ids: list[int]) -> None:
        with self._dblock:
            self._db.executemany("DELETE FROM samples WHERE id=?", [(i,) for i in ids])
            self._db.commit()

    def remove_templates(self, key: str) -> None:
        self.templates.pop(key, None)
        self._delete_rows(self._rowids.pop(key, []))
        self.audit("namunalar o'chirildi")

    def db_stats(self) -> dict:
        with self._dblock:
            n, fr, roi = self._db.execute(
                "SELECT COUNT(*), COALESCE(SUM(frames),0), COUNT(roi) FROM samples").fetchone()
        size = (self.dir / "samples.db").stat().st_size
        return {"samples": n, "frames": fr, "with_roi": roi, "mb": size / 1e6}

    def close(self) -> None:
        with self._dblock:
            self._db.close()

    # ---------- ovoz ----------
    def voice_path(self, lang: str, phrase_id: str) -> Path:
        return self.dir / "voice" / lang / f"{phrase_id}.wav.enc"

    def has_voice(self, lang: str, phrase_id: str) -> bool:
        return self.voice_path(lang, phrase_id).exists()

    def save_voice(self, lang: str, phrase_id: str, wav_bytes: bytes) -> None:
        p = self.voice_path(lang, phrase_id)
        p.parent.mkdir(parents=True, exist_ok=True)
        _write_atomic(p, encrypt(self._key, wav_bytes, f"voice/{lang}/{phrase_id}".encode()))

    def load_voice(self, lang: str, phrase_id: str) -> bytes | None:
        p = self.voice_path(lang, phrase_id)
        if not p.exists():
            return None
        return decrypt(self._key, p.read_bytes(), f"voice/{lang}/{phrase_id}".encode())

    def delete_voice(self, lang: str, phrase_id: str) -> None:
        p = self.voice_path(lang, phrase_id)
        if p.exists():
            p.unlink()

    # ---------- eksport / import ----------
    def export(self, dest: Path) -> Path:
        """Shifrlangan profilni bitta .sadoprofile faylga yig'adi (ichi baribir shifrlangan)."""
        dest = Path(dest)
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            for f in self.dir.rglob("*"):
                if f.is_file() and f.name not in ("lock.json",) and not f.name.endswith(".tmp"):
                    z.write(f, f"{self.id}/{f.relative_to(self.dir).as_posix()}")
        self.audit("eksport qilindi")
        return dest


def import_profile(src: Path) -> str:
    with zipfile.ZipFile(src) as z:
        names = z.namelist()
        top = {n.split("/")[0] for n in names}
        if len(top) != 1:
            raise ValueError("Noto'g'ri profil fayli")
        pid = top.pop()
        uuid.UUID(pid)  # tekshirish
        for n in names:  # yo'l chiqib ketishiga qarshi
            if ".." in n or n.startswith("/"):
                raise ValueError("Xavfli fayl yo'li")
        if (PROFILES_DIR / pid).exists():
            raise ValueError("Bu profil allaqachon mavjud")
        z.extractall(PROFILES_DIR)
    _audit_raw(PROFILES_DIR / pid, "import qilindi")
    return pid


def _aad(kind: str, key: str, ver: int, src: str) -> bytes:
    return f"{kind}|{key}|{ver}|{src}".encode("utf-8")


def _audit_raw(d: Path, action: str) -> None:
    with open(d / "audit.log", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')}\t{action}\n")
