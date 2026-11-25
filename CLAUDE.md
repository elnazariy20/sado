# Sado — lokal lab o'qish tizimi (Claude Code uchun yo'riqnoma)

Foydalanuvchi bilan FAQAT o'zbek tilida gaplash. Reja: `docs/Sado_texnik_reja.pdf`, tadqiqot: `docs/Lab_harakatidan_nutq_hisobot.pdf`.

## Qoidalar
- Hamma narsa shu papka ichida: Python `.tools/python` (3.11, uv orqali), paket keshi `.tools/uv-cache`, muhit `.venv`.
  Paket qo'shish: `$env:UV_CACHE_DIR='D:\Projects\sado\.tools\uv-cache'; uv pip install --python .venv\Scripts\python.exe <paket>`, keyin `requirements.lock` ni yangila.
- Ishlash paytida internet yo'q (`security.enable_offline_guard`). Internet faqat `scripts/download_models.py` da.
- Har model `models.lock` da SHA-256 bilan. Yuz videosi diskka yozilmaydi — faqat lab raqamlari, shifrlangan.
- Profillar `profiles/` — Git'ga qo'shilmaydi. Audit logga gap matni yozilmaydi.
- Har milestone oxirida `.venv\Scripts\python.exe -m pytest -q tests` o'tishi shart.

## Buyruqlar
- `python -m sado app` — ish stoli ilovasi (yorliq: ish stolidagi `Sado`, yoki `Sado.bat`)
- `python -m sado debug-camera` — kamera/lab nuqtalari/FPS/VAD oynasi
- `python -m sado bench` — DTW tezligi

## Tuzilma
- `sado/features.py` M1: MediaPipe FaceLandmarker (VIDEO), 40 lab nuqtasi normallashtirish, 28 og'iz blendshape, ochilish -> 109 o'lchamli vektor; sifat ogohlantirishlari
- `sado/vad.py` M2: vizual VAD (ochilish + tezlik + blendshape o'zgarishi, moslashuvchan baseline)
- `sado/profile.py` M3: UUID, PIN -> scrypt -> AES-256-GCM, 5 xato -> blok, eksport/import `.sadoprofile`
- `sado/recognizer.py` M5: `Recognizer` interfeysi; `DTWRecognizer` (z-norm + delta, kosinus prefiltr top-5, Sakoe-Chiba DTW, margin), `leave_one_out`
- `sado/voice.py` M6: mikrofon yozuvi, fayl import, Windows SAPI oflayn TTS (faqat ru/en), ijro
- `sado/gui/` M4+M7: PySide6 ilova — Jonli / Kalibrovka / Ovoz banki / Natija va sozlamalar
- Namuna kaliti: `"<gapirish_tili>:<ibora_id>"`. Ovoz: `voice/<ovoz_tili>/<id>.wav.enc` (gapirish va ovoz tili alohida — tarjima rejimi)

## Holat (2026-11-25)
- M0–M7 asosiy kod tayyor, 10 test o'tadi, kamera 28-30 FPS, MediaPipe ~17 ms/kadr, DTW 50x5 ~60 ms.
- Keyingi: haqiqiy odamda kalibrovka + aniqlik o'lchash, VAD chegaralarini sozlash (M8),
  o'zbekcha oflayn TTS (Navoiy/Chatterbox, M6.5), v1 Auto-AVSR ONNX (M9), qurilma (M10).
