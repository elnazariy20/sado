"""M3: Mijoz profili — UUID, PIN, AES-256-GCM shifrlash, eksport/import, audit.

profiles/<UUID>/
  profile.json        ochiq: id, taxallus, tillar, sana, versiya, scrypt tuzi (maxfiy emas)
  check.enc           PIN to'g'riligini tekshirish uchun
  templates.enc       iboralar namunalari (npz)
  voice/<til>/<id>.wav.enc
  audit.log           faqat amal va vaqt (gap matni yozilmaydi)
  lock.json           xato PIN urinishlari
PIN diskda saqlanmaydi; kalit PIN dan scrypt orqali olinadi.
"""
from __future__ import annotations

import io
import json
import os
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
    def _load_templates(self) -> dict[str, list[np.ndarray]]:
        f = self.dir / "templates.enc"
        if not f.exists():
            return {}
        raw = decrypt(self._key, f.read_bytes(), b"templates")
        z = np.load(io.BytesIO(raw), allow_pickle=False)
        out: dict[str, list[np.ndarray]] = {}
        for k in z.files:  # kalit: "<ibora_id>__<n>"
            pid, _ = k.rsplit("__", 1)
            out.setdefault(pid, []).append(z[k])
        return out

    def save_templates(self) -> None:
        buf = io.BytesIO()
        arrays = {f"{pid}__{i:03d}": a for pid, lst in self.templates.items()
                  for i, a in enumerate(lst)}
        np.savez_compressed(buf, **arrays)
        _write_atomic(self.dir / "templates.enc", encrypt(self._key, buf.getvalue(), b"templates"))

    def add_template(self, phrase_id: str, seq: np.ndarray, save: bool = True) -> None:
        lst = self.templates.setdefault(phrase_id, [])
        lst.append(seq.astype(np.float32))
        mx = int(self.cfg["recognizer"]["max_templates"])
        if len(lst) > mx:
            del lst[0]  # eng eski namuna chiqariladi
        if save:
            self.save_templates()

    def remove_templates(self, phrase_id: str) -> None:
        self.templates.pop(phrase_id, None)
        self.save_templates()
        self.audit("namunalar o'chirildi")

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


def _audit_raw(d: Path, action: str) -> None:
    with open(d / "audit.log", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')}\t{action}\n")
