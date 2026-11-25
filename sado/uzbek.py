"""O'zbekcha lotin -> kirill (rasmiy qoidalar). Silero TTS faqat kirill harflarini to'g'ri o'qiydi.

Manba: D:\\Projects\\elnazariy\\elnazariy\\tools\\uzbek.py (bir xil qoidalar, mustaqil nusxa).
"""
from __future__ import annotations

import re

OKINA = "ʻ"  # U+02BB — oʻ, gʻ
_APOS = "'‘’`ʻʼ"

_LAT2CYR_DI = {"o" + OKINA: "ў", "g" + OKINA: "ғ", "sh": "ш", "ch": "ч", "yo": "ё", "yu": "ю", "ya": "я", "ye": "е"}
_LAT2CYR = {
    "a": "а", "b": "б", "d": "д", "f": "ф", "g": "г", "h": "ҳ", "i": "и", "j": "ж", "k": "к", "l": "л",
    "m": "м", "n": "н", "o": "о", "p": "п", "q": "қ", "r": "р", "s": "с", "t": "т", "u": "у", "v": "в",
    "x": "х", "y": "й", "z": "з", "c": "с", "w": "в",
}


def _unify_okina(text: str) -> str:
    return re.sub(r"([OoGg])[" + _APOS + r"]", lambda m: m.group(1) + OKINA, text)


def to_cyrillic(text: str) -> str:
    text = _unify_okina(text)
    out, i = [], 0
    while i < len(text):
        two, ch = text[i:i + 2], text[i]
        before = text[i - 1] if i > 0 else ""
        if two.lower() == "yo" and text[i + 2:i + 3] == OKINA:
            m, step = "й", 1             # Yo'q -> Йўқ (yo + ʻ emas, y + oʻ)
        elif two.lower() in _LAT2CYR_DI:
            m, step = _LAT2CYR_DI[two.lower()], 2
        elif ch.lower() == "e":
            m, step = ("э" if not before.isalpha() else "е"), 1
        elif ch in "'’`ʼ" and before.isalpha() and text[i + 1:i + 2].isalpha():
            m, step = "ъ", 1
        elif ch.lower() in _LAT2CYR:
            m, step = _LAT2CYR[ch.lower()], 1
        else:
            out.append(ch)
            i += 1
            continue
        out.append(m.upper() if ch.isupper() else m)
        i += step
    return "".join(out)
