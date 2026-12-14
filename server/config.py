"""Loads config/thresholds.json (FR-30) and hospitals. Nothing else holds thresholds."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name="thresholds.json"):
    with open(ROOT / "config" / name, encoding="utf-8") as f:
        return json.load(f)
