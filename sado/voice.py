"""M6: Ovoz banki. Iboralar oldindan WAV qilib tayyorlanadi, ishlash paytida faqat ijro etiladi.

Manbalar:
  * mikrofondan yozib olish (mijoz yoki yaqinining ovozi, rozilik bilan)
  * tayyor WAV/MP3/OGG faylni import qilish
  * oflayn Windows TTS (ru/en ovozlar bor) — zaxira variant
"""
from __future__ import annotations

import io
import subprocess
import tempfile
import threading
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 22050


def to_wav_bytes(audio: np.ndarray, sr: int) -> bytes:
    buf = io.BytesIO()
    sf.write(buf, audio, sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def trim_silence(audio: np.ndarray, sr: int, th: float = 0.02) -> np.ndarray:
    mono = audio if audio.ndim == 1 else audio.mean(1)
    idx = np.where(np.abs(mono) > th * (np.abs(mono).max() + 1e-9))[0]
    if len(idx) == 0:
        return audio
    pad = int(0.08 * sr)
    return audio[max(0, idx[0] - pad): idx[-1] + pad]


def normalize(audio: np.ndarray) -> np.ndarray:
    peak = float(np.abs(audio).max()) or 1.0
    return (audio / peak * 0.9).astype(np.float32)


def import_file(path: Path) -> bytes:
    audio, sr = sf.read(str(path), dtype="float32", always_2d=False)
    if audio.ndim > 1:
        audio = audio.mean(1)
    return to_wav_bytes(normalize(trim_silence(audio, sr)), sr)


class Recorder:
    """Mikrofondan yozish: start() ... stop() -> wav bytes."""

    def __init__(self, sr: int = SR):
        self.sr = sr
        self._chunks: list[np.ndarray] = []
        self._stream = None

    def start(self) -> None:
        import sounddevice as sd
        self._chunks = []
        self._stream = sd.InputStream(samplerate=self.sr, channels=1, dtype="float32",
                                      callback=lambda d, *_: self._chunks.append(d.copy()))
        self._stream.start()

    def stop(self) -> bytes | None:
        if not self._stream:
            return None
        self._stream.stop()
        self._stream.close()
        self._stream = None
        if not self._chunks:
            return None
        audio = np.concatenate(self._chunks)[:, 0]
        if np.abs(audio).max() < 0.01:
            return None  # deyarli jimlik
        return to_wav_bytes(normalize(trim_silence(audio, self.sr)), self.sr)


SAPI_VOICES = {"ru": "ru-RU", "en": "en-US"}


def sapi_available(lang: str) -> bool:
    return lang in SAPI_VOICES


def sapi_tts(text: str, lang: str) -> bytes:
    """Windows'ning o'z oflayn ovozi bilan WAV yaratish (internet kerak emas)."""
    culture = SAPI_VOICES[lang]
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "o.wav"
        txt = Path(td) / "t.txt"
        txt.write_text(text, encoding="utf-8")
        ps = (
            "Add-Type -AssemblyName System.Speech;"
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            f"$v=$s.GetInstalledVoices()|?{{$_.VoiceInfo.Culture.Name -eq '{culture}'}}|select -First 1;"
            "if($v){$s.SelectVoice($v.VoiceInfo.Name)};"
            f"$s.SetOutputToWaveFile('{out}');"
            f"$s.Speak([IO.File]::ReadAllText('{txt}',[Text.Encoding]::UTF8));$s.Dispose()"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True,
                       capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        audio, sr = sf.read(str(out), dtype="float32")
        return to_wav_bytes(normalize(trim_silence(audio, sr)), sr)


class Player:
    """Tayyor WAV ni darhol ijro etish (oldingisini to'xtatadi)."""

    def __init__(self):
        self._lock = threading.Lock()

    def play(self, wav_bytes: bytes) -> None:
        import sounddevice as sd
        audio, sr = sf.read(io.BytesIO(wav_bytes), dtype="float32")
        with self._lock:
            sd.stop()
            sd.play(audio, sr)

    def beep(self) -> None:
        import sounddevice as sd
        t = np.linspace(0, 0.12, int(SR * 0.12), endpoint=False)
        sd.play((0.25 * np.sin(2 * np.pi * 880 * t)).astype(np.float32), SR)
