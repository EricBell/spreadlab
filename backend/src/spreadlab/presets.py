"""Preset blueprints shipped as plain JSON files in ``presets/``."""

from __future__ import annotations

import json
from pathlib import Path

from .models import StrategyBlueprint

PRESET_DIR = Path(__file__).parent / "presets"


def load_presets() -> list[StrategyBlueprint]:
    return [
        StrategyBlueprint.model_validate(json.loads(p.read_text()))
        for p in sorted(PRESET_DIR.glob("*.json"))
    ]
