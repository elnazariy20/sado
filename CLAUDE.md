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
- `sado/features.py` M1 (FEAT_VERSION 2): 219 o'lcham = coord 80 + depth(z) 40 + geom 12 (shoelace yuza, 3 nuqtada ochilish, qalinlik) + blendshape 28 + DCT 59 (affin tekislangan 64x32 og'iz matritsasi). Har kadr 88x88 og'iz tasviri (v1 uchun) ham
- `sado/vad.py` M2: vizual VAD (ochilish + tezlik + blendshape o'zgarishi, moslashuvchan baseline)
- `sado/profile.py` M3: UUID, PIN -> scrypt -> AES-256-GCM, 5 xato -> blok, eksport/import `.sadoprofile`. Namunalar `samples.db` (SQLite, har qator shifrlangan feat + roi)
- `sado/recognizer.py` M5: `DTWRecognizer` — z-norm + guruh og'irliklari + delta, kosinus prefiltr (matritsa), BLAS masofa + numba DTW, avtomatik reject chegarasi, inkremental kesh. 300x10 namunada ~47 ms
- `sado/llm.py` — Ollama (127.0.0.1) `qwen3.5:4b`: gap rejimida bo'laklar variantlaridan to'g'ri gap tuzadi
- `sado/voice.py` M6: mikrofon yozuvi, fayl import, Windows SAPI oflayn TTS (faqat ru/en), ijro
- `sado/gui/` M4+M7: PySide6 ilova. Oqimlar: kamera thread, Worker QThread (MediaPipe+VAD, kichraytirilgan kadr, ui_busy bilan), RecognizerThread (DTW). Kalibrovka 2 bosqich (30 / 300 ibora) x 10 takror
- `phrases/*.yaml` — 300 ibora (tier 1 = birinchi 30), `scripts/gen_phrases.py` dan; `docs/BOZOR.md` — bozor rejasi
- Namuna kaliti: `"<gapirish_tili>:<ibora_id>"`. Ovoz: `voice/<ovoz_tili>/<id>.wav.enc` (gapirish va ovoz tili alohida — tarjima rejimi)

## Holat (2026-11-25, v0.2)
- v0.2: piksel DCT + 3D + geometriya, SQLite baza, 300 ibora, 10 takror, LLM gap rejimi, qotish tuzatildi (GUI max 55 ms).
- Kamera xona qorong'i bo'lsa 15 kadr/s (avto-ekspozitsiya); qo'lda ekspozitsiya bu drayverda qora tasvir beradi.
- M0–M7 asosiy kod tayyor, 10 test o'tadi, kamera 28-30 FPS, MediaPipe ~17 ms/kadr, DTW 50x5 ~60 ms.
- v0.3 (2026-11-25): o'zbekcha oflayn TTS — Silero v5_cis_base `uzb_saida` (`sado/voice.py` SileroTTS,
  `sado/uzbek.py` lotin->kirill, Yo'q->Йўқ tuzatilgan). Model models/silero/, xeshi models.lock da (pickle — yuklashdan oldin
  verify_model). torch 2.15.0+cu132 (.venv da; requirements-torch.lock — faqat PyTorch indeksi, --require-hashes --no-deps). O'lchov: CPU 70 ms/ibora, GPU 95 ms (LLM 3.6 GB VRAM ni egallagan) ->
  config tts.device: cpu. GPU: LLM (Ollama qwen3.5:4b) 100% GPU; MediaPipe GPU delegate Windows da yo'q (NotImplementedError).
  300 ta uz ibora 37 s da ovozlanadi. Sinov: scripts/tts_bench.py [auto|cuda|cpu].
- Keyingi: haqiqiy odamda kalibrovka + aniqlik o'lchash, VAD chegaralarini sozlash (M8),
  v1 Auto-AVSR ONNX (M9, GPU torch tayyor), qurilma (M10).

## Xavfsizlik qoidalari (o'zgartirmang, scripts/safety_check.py tekshiradi)
- Shoshilinch ibora (emergency: true) lab orqali tanilsa HECH QACHON avtomatik aytilmaydi:
  recognizer.gate_decision -> "confirm". Qizil tugma qo'lda bosilsa darhol aytiladi.
- LLM gapi hech qachon o'zi aytilmaydi: _llm_done faqat ko'rsatadi; _say_sentence tugma bilan.
  LLM tanlovi o'rganishga qo'shilmaydi.
- Probel faqat haqiqatan aytilgan oxirgi iborani (last_spoken) takrorlaydi. Esc kutilganini bekor qiladi.
- PIN 5 xato -> 5 daqiqa bloklash; audit.log matnsiz; shifrlangan eksport/import.
- Kalibrovka standarti: 30 ibora x 5-10 takror. 300 talik 2-bosqich ixtiyoriy.
- Haqiqiy odamdagi aniqlik hali o'lchanmagan (M8). algo_bench natijalari sun'iy.

