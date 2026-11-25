"""Sozlamalar va iboralarni o'qish."""
from __future__ import annotations

from dataclasses import dataclass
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


def load_phrases(lang: str) -> list[Phrase]:
    p = PHRASES_DIR / f"{lang}.yaml"
    if not p.exists():
        return []
    with open(p, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return [Phrase(str(x["id"]), str(x["text"]), bool(x.get("emergency", False)))
            for x in data.get("phrases", [])]


def phrase_map(lang: str) -> dict[str, Phrase]:
    return {p.id: p for p in load_phrases(lang)}
