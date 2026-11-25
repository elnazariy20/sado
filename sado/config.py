"""Sozlamalar va iboralarni o'qish."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PROFILES_DIR = ROOT / "profiles"
MODELS_DIR = ROOT / "models"
PHRASES_DIR = ROOT / "phrases"

LANG_NAMES = {"uz": "O'zbekcha", "ru": "Русский", "en": "English"}


def load_config(path: Path | None = None) -> dict:
    path = path or ROOT / "config.yaml"
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


@dataclass(frozen=True)
class Phrase:
    id: str
    text: str
    emergency: bool = False
    tier: int = 1


@lru_cache(maxsize=8)
def _load_phrases(lang: str) -> tuple[Phrase, ...]:
    p = PHRASES_DIR / f"{lang}.yaml"
    if not p.exists():
        return ()
    with open(p, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return tuple(Phrase(str(x["id"]), str(x["text"]), bool(x.get("emergency", False)),
                        int(x.get("tier", 1))) for x in data.get("phrases", []))


def load_phrases(lang: str, tier: int | None = None) -> list[Phrase]:
    """tier=1 -> faqat 1-bosqich iboralari; None -> hammasi."""
    ph = _load_phrases(lang)
    return [p for p in ph if tier is None or p.tier <= tier]


@lru_cache(maxsize=8)
def phrase_map(lang: str) -> dict[str, Phrase]:
    return {p.id: p for p in load_phrases(lang)}
