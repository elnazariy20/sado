# Sado — silent speech to voice

🇺🇿 [O'zbekcha](README.uz.md)

A person who cannot use their voice mouths a phrase to the camera. Sado reads the lip movement, picks the phrase and says it aloud. Everything runs on the local computer.

> Prototype for a fixed set of phrases that each user records in advance. It is not open-vocabulary lip reading and not a medical device.

## How it works

```mermaid
flowchart LR
  C[Camera] --> F[Face landmarks: MediaPipe]
  F --> S[Speech segment detection]
  S --> R[Matching with the user's own samples]
  R -->|high confidence| V[Spoken phrase]
  R -->|low confidence| Q[2 or 3 options to choose from]
```

1. **Calibrate:** the user mouths each phrase five times.
2. **Record a voice bank,** or use a synthetic voice.
3. **Talk.** Input and output languages are separate, for example Uzbek in and Russian out.

Phrases are available in Uzbek, Russian and English. User profiles are encrypted and protected by a PIN.

**Stack:** Python 3.11, MediaPipe, OpenCV, Numba, PySide6, Silero TTS

## Author

**Elnazar Sharopov** · [GitHub](https://github.com/elnazariy20) · [elnazariy.uz](https://elnazariy.uz) · [Telegram](https://t.me/al_elnazariy_20)
