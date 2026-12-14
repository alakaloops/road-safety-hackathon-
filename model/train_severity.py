"""Train the severity model on SYNTHETIC data and export JSON (FR-09, FR-10).

Features: peak_g, peak_rot_dps, max speed in last 10 s, speed just before impact.
Labels come from a hand-written latent 'harm score' (speed, true force, rotation + noise).
That makes the labels circular by construction: the model learns OUR assumptions, not real
injury outcomes. Metrics below measure fit to the synthetic rule, not clinical accuracy.
Phone-mount variation is simulated by scaling the observed g (0.75-1.3x) after labelling.
"""
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

OUT = Path(__file__).resolve().parent
CLASSES = ["Low", "High", "Critical"]


def synth(n, rng, mount_noise=True):
    v = rng.uniform(15, 95, n)
    g_true = 2.5 + v * 0.11 * rng.lognormal(0, 0.35, n)
    rot = np.clip(60 + v * 2.8 * rng.lognormal(0, 0.4, n), 0, 1200)
    score = 0.045 * v + 0.25 * g_true + 0.004 * rot + rng.normal(0, 0.6, n)
    y = np.digitize(score, [5.0, 7.0])  # 0 Low, 1 High, 2 Critical
    g_obs = g_true * (rng.uniform(0.75, 1.3, n) if mount_noise else 1.0)
    v_before = np.clip(v - rng.uniform(0, 8, n), 0, None)
    X = np.column_stack([g_obs, rot, v, v_before])
    return X, y


def main():
    rng = np.random.default_rng(42)
    X, y = synth(8000, rng)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=1, stratify=y)
    sc = StandardScaler().fit(Xtr)
    clf = LogisticRegression(max_iter=2000).fit(sc.transform(Xtr), ytr)
    pred = clf.predict(sc.transform(Xte))
    cm = confusion_matrix(yte, pred, labels=[0, 1, 2])
    # Robustness: test with NO mount noise vs heavy mount noise (0.5-1.6x)
    Xc, yc = synth(3000, np.random.default_rng(7), mount_noise=False)
    Xh = Xc.copy(); Xh[:, 0] *= np.random.default_rng(9).uniform(0.5, 1.6, len(Xh))
    metrics = {
        "caveat": "Trained and tested on SYNTHETIC data with labels from a hand-written rule. Not clinical accuracy. Retrain on real data before any use.",
        "features": ["peak_g", "peak_rot_dps", "max_speed_kmh_last10s", "speed_before_impact_kmh"],
        "n_train": int(len(ytr)), "n_test": int(len(yte)),
        "accuracy_synthetic_test": round(float((pred == yte).mean()), 4),
        "confusion_matrix_rows_true_cols_pred_[Low,High,Critical]": cm.tolist(),
        "critical_recall": round(float(cm[2, 2] / cm[2].sum()), 4),
        "critical_recall_critical_missed_as_High": int(cm[2, 1]),
        "accuracy_no_mount_noise": round(float((clf.predict(sc.transform(Xc)) == yc).mean()), 4),
        "accuracy_heavy_mount_noise_0.5to1.6x": round(float((clf.predict(sc.transform(Xh)) == yc).mean()), 4),
        "limits": [
            "Labels are circular (derived from the same inputs).",
            "GPS ~1 Hz understates speed before impact (R-04).",
            "Per-mount calibration not built (R-02).",
        ],
    }
    model = {"classes": CLASSES, "mean": sc.mean_.tolist(), "scale": sc.scale_.tolist(),
             "coef": clf.coef_.tolist(), "intercept": clf.intercept_.tolist(), "caveat": metrics["caveat"]}
    (OUT / "severity_model.json").write_text(json.dumps(model, indent=1))
    (OUT / "metrics.json").write_text(json.dumps(metrics, indent=1))
    print(json.dumps(metrics, indent=1))


if __name__ == "__main__":
    main()
