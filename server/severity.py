"""Severity classifier (FR-09, FR-10). Loads model/severity_model.json (multinomial logistic
regression trained on SYNTHETIC data by model/train_severity.py). Pure Python inference."""
import json
import math
from pathlib import Path

MODEL_PATH = Path(__file__).resolve().parent.parent / "model" / "severity_model.json"
_model = None
CLASSES = ["Low", "High", "Critical"]


def features(peak_g, peak_rot_dps, trace):
    speeds = [p["speed_kmh"] for p in trace] or [0.0]
    return [peak_g, peak_rot_dps, max(speeds), speeds[-1]]


def _load():
    global _model
    if _model is None:
        _model = json.loads(MODEL_PATH.read_text())
    return _model


def classify(peak_g, peak_rot_dps, trace):
    m = _load()
    x = features(peak_g, peak_rot_dps, trace)
    z = [(a - mu) / s for a, mu, s in zip(x, m["mean"], m["scale"])]
    logits = [sum(w * v for w, v in zip(row, z)) + b for row, b in zip(m["coef"], m["intercept"])]
    mx = max(logits)
    exp = [math.exp(l - mx) for l in logits]
    probs = [e / sum(exp) for e in exp]
    i = max(range(len(probs)), key=probs.__getitem__)
    return m["classes"][i], dict(zip(m["classes"], [round(p, 3) for p in probs]))


def raise_one(cls):
    i = CLASSES.index(cls)
    return CLASSES[min(i + 1, len(CLASSES) - 1)]
