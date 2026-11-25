"""Lokal LLM (Ollama, 127.0.0.1) — tanilgan bo'laklardan to'g'ri gap yig'ish va xatoni tuzatish.

Internet kerak emas: Ollama shu kompyuterda ishlaydi, oflayn himoya localhost'ga ruxsat beradi.
Lab o'qish har bo'lak uchun 1–3 variant beradi; LLM ulardan eng ma'noli, grammatik to'g'ri
gapni tanlaydi (masalan "p/b/m" bir xil ko'rinadi — kontekst hal qiladi).
"""
from __future__ import annotations

import json
import re
import urllib.request

URL = "http://127.0.0.1:11434"
LANG_FULL = {"uz": "o'zbek (lotin)", "ru": "rus", "en": "ingliz"}


def available(model: str, timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(URL + "/api/tags", timeout=timeout) as r:
            names = [m["name"] for m in json.load(r).get("models", [])]
        return model in names or any(n.split(":")[0] == model.split(":")[0] for n in names)
    except Exception:  # noqa: BLE001
        return False


def _chat(model: str, system: str, user: str, timeout: float) -> str:
    body = json.dumps({
        "model": model, "stream": False, "think": False, "format": "json",
        "options": {"temperature": 0, "num_predict": 200},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }).encode("utf-8")
    req = urllib.request.Request(URL + "/api/chat", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["message"]["content"]


def warmup(model: str) -> None:
    try:
        _chat(model, "JSON qaytar.", '{"ok":1}', timeout=60)
    except Exception:  # noqa: BLE001
        pass


def build_sentence(model: str, slots: list[list[tuple[str, str]]], speak_lang: str,
                   voice_lang: str, timeout: float = 20.0) -> dict:
    """slots: har bo'lak uchun [(ibora_id, matn), ...] — ishonch tartibida.

    Qaytaradi: {"choice": [har bo'lak uchun tanlangan indeks], "text": gap, "voice_text": tarjima}
    Xato bo'lsa — har bo'lakdan birinchi variant.
    """
    fallback = {"choice": [0] * len(slots),
                "text": " ".join(s[0][1] for s in slots if s), "voice_text": "", "llm": False}
    if not slots:
        return fallback
    lines = []
    for i, s in enumerate(slots, 1):
        opts = " | ".join(f"{j}) {t}" for j, (_, t) in enumerate(s))
        lines.append(f"{i}-bo'lak: {opts}")
    system = (
        "Sen ovozini yo'qotgan bemorga yordam beruvchi tizimsan. Bemor labini qimirlatib bir nechta "
        "bo'lakni ketma-ket aytdi. Lab o'qish tizimi har bo'lak uchun ehtimoliy variantlarni berdi "
        "(0 eng ehtimoliy). Har bo'lakdan bittasini shunday tanla-ki, birgalikda eng ma'noli gap chiqsin. "
        "Keyin ularni bitta tabiiy, grammatik to'g'ri gapga birlashtir: qo'shimcha va tartibni tuzat, "
        "lekin yangi ma'no qo'shma. Faqat JSON qaytar."
    )
    need_tr = voice_lang != speak_lang
    user = (
        f"Til: {LANG_FULL.get(speak_lang, speak_lang)}.\n" + "\n".join(lines) +
        '\nJSON: {"choice": [har bo\'lak uchun indeks], "text": "tuzatilgan gap"' +
        (f', "voice_text": "shu gapning {LANG_FULL.get(voice_lang, voice_lang)} tilidagi tarjimasi"'
         if need_tr else "") + "}"
    )
    try:
        raw = _chat(model, system, user, timeout)
        m = re.search(r"\{.*\}", raw, re.S)
        d = json.loads(m.group(0) if m else raw)
        ch = [int(x) for x in d.get("choice", [])]
        if len(ch) != len(slots) or any(not 0 <= c < len(s) for c, s in zip(ch, slots)):
            ch = [0] * len(slots)
        text = str(d.get("text") or "").strip() or fallback["text"]
        return {"choice": ch, "text": text, "voice_text": str(d.get("voice_text") or "").strip(),
                "llm": True}
    except Exception:  # noqa: BLE001
        return fallback
