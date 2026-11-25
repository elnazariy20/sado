"""M6: Ovoz banki. Iboralar oldindan WAV qilib tayyorlanadi, ishlash paytida faqat ijro etiladi.

Manbalar:
  * mikrofondan yozib olish (mijoz yoki yaqinining ovozi, rozilik bilan)
  * tayyor WAV/MP3/OGG faylni import qilish
  * oflayn TTS — zaxira variant: o'zbekcha Silero uzb_saida (GPU/CPU), ru/en Windows ovozi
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


class SileroTTS:
    """O'zbekcha oflayn ovoz: Silero v5 CIS base (MIT), ovoz uzb_saida.

    device="auto": videokarta bo'lsa CUDA, xotira yetmasa (LLM egallagan bo'lsa) protsessorga o'tadi.
    """

    RATE = 24000

    def __init__(self, model_file: Path, speaker: str = "uzb_saida", device: str = "auto"):
        self.model_file = Path(model_file)
        self.speaker = speaker
        self.want = device
        self.device = None          # haqiqatda ishlatilayotgan qurilma ("cuda"/"cpu")
        self.model = None
        self._lock = threading.Lock()

    def problem(self) -> str | None:
        import importlib.util
        if importlib.util.find_spec("torch") is None:
            return "torch o'rnatilmagan"
        if not self.model_file.is_file():
            return f"ovoz modeli topilmadi: {self.model_file}"
        return None

    def _load(self, device: str) -> None:
        import torch
        from .security import verify_model
        verify_model(self.model_file)   # pickle fayl: xesh mos bo'lmasa yuklanmaydi
        torch.set_num_threads(4)
        m = torch.package.PackageImporter(str(self.model_file)).load_pickle("tts_models", "model")
        m.to(torch.device(device))
        self.model, self.device = m, device

    def _gen(self, text: str) -> np.ndarray:
        import torch
        with torch.inference_mode():
            a = self.model.apply_tts(text=text, speaker=self.speaker, sample_rate=self.RATE)
        return a.detach().float().cpu().numpy()

    def synth(self, text: str) -> bytes:
        from .uzbek import to_cyrillic   # Silero faqat kirillni to'g'ri o'qiydi
        cyr = to_cyrillic(text.strip())
        if not cyr:
            raise ValueError("bo'sh matn")
        if cyr[-1] not in ".!?":
            cyr += "."
        with self._lock:
            if self.model is None:
                import torch
                dev = "cuda" if self.want in ("auto", "cuda") and torch.cuda.is_available() else "cpu"
                try:
                    self._load(dev)
                except RuntimeError:     # GPU xotirasi yetmadi
                    self._load("cpu")
            try:
                audio = self._gen(cyr)
            except RuntimeError as e:
                if self.device != "cuda" or "out of memory" not in str(e).lower():
                    raise
                import torch
                torch.cuda.empty_cache()
                self._load("cpu")        # GPU to'lgan — protsessorda davom etamiz
                audio = self._gen(cyr)
        return to_wav_bytes(normalize(trim_silence(audio, self.RATE)), self.RATE)


_SILERO: SileroTTS | None = None


def setup_tts(cfg: dict, root: Path) -> None:
    """config.yaml dagi tts bo'limidan o'zbekcha ovozni sozlaydi (model faqat birinchi so'zda yuklanadi)."""
    global _SILERO
    t = cfg.get("tts") or {}
    _SILERO = SileroTTS(root / t.get("silero_model", "models/silero/v5_cis_base.pt"),
                        t.get("speaker", "uzb_saida"), str(t.get("device", "auto")))


def tts_available(lang: str) -> bool:
    if lang == "uz":
        return _SILERO is not None and _SILERO.problem() is None
    return sapi_available(lang)


def tts_engine(lang: str) -> str:
    if lang == "uz":
        return f"Silero ({_SILERO.device or 'yuklanmagan'})" if _SILERO else "yo'q"
    return "Windows" if sapi_available(lang) else "yo'q"


def tts(text: str, lang: str) -> bytes:
    """Tilga mos oflayn ovoz: uz — Silero, ru/en — Windows."""
    if lang == "uz":
        if _SILERO is None:
            raise RuntimeError("o'zbekcha ovoz sozlanmagan")
        return _SILERO.synth(text)
    return sapi_tts(text, lang)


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
