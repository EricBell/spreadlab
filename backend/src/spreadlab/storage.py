"""Saved strategy blueprints, one JSON file per strategy.

Presets ship with the package and are read-only. Saved strategies live in
``$SPREADLAB_STRATEGY_DIR`` (default: ``backend/data/strategies``).
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .models import StrategyBlueprint
from .presets import load_presets

ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class PresetConflict(Exception):
    """Tried to overwrite a built-in preset."""


def strategy_dir() -> Path:
    default = Path(__file__).resolve().parents[2] / "data" / "strategies"
    return Path(os.environ.get("SPREADLAB_STRATEGY_DIR", default))


def list_saved() -> list[StrategyBlueprint]:
    d = strategy_dir()
    if not d.is_dir():
        return []
    out = []
    for p in sorted(d.glob("*.json")):
        try:
            out.append(StrategyBlueprint.model_validate(json.loads(p.read_text())))
        except (ValueError, OSError):
            continue  # a hand-edited bad file shouldn't break the list
    return out


def get_strategy(strategy_id: str) -> StrategyBlueprint | None:
    for bp in load_presets() + list_saved():
        if bp.id == strategy_id:
            return bp
    return None


def save_strategy(bp: StrategyBlueprint) -> None:
    if not ID_RE.match(bp.id):
        raise ValueError("id must be 1-64 characters of letters, digits, '_' or '-'")
    if any(p.id == bp.id for p in load_presets()):
        raise PresetConflict(bp.id)
    d = strategy_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{bp.id}.json").write_text(bp.model_dump_json(indent=2) + "\n")
