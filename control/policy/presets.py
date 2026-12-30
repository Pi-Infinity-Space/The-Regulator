from __future__ import annotations

import json
from pathlib import Path

PRESET_DIR = Path("contracts/presets")


def load_presets() -> dict[str, dict]:
    presets: dict[str, dict] = {}
    for path in PRESET_DIR.glob("*.json"):
        presets[path.stem] = json.loads(path.read_text())
    return presets


def resolve(name: str, presets: dict[str, dict] | None = None) -> dict:
    available = presets or load_presets()
    normalized = "quality-first" if name == "quality_first" else name
    if normalized not in available:
        raise KeyError(normalized)
    return available[normalized]
