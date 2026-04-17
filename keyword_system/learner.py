from __future__ import annotations

import json
from pathlib import Path

from .selector import Weights


def load_weights(path: str) -> Weights:
    p = Path(path)
    if not p.exists():
        return Weights()
    data = json.loads(p.read_text(encoding="utf-8"))
    return Weights(**data)


def save_weights(path: str, w: Weights) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(w.__dict__, ensure_ascii=False, indent=2), encoding="utf-8")


def update_weights_from_feedback(feedback_file: str, state_file: str) -> Weights:
    """Simple recursive learning step.

    Rule: positive labels and higher conversions increase click/ctr weights.
    """
    w = load_weights(state_file)
    p = Path(feedback_file)
    if not p.exists():
        return w

    pos = 0
    conv = 0.0
    rows = 0
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        item = json.loads(line)
        rows += 1
        if str(item.get("label", "")).lower() in {"good", "positive", "1", "true"}:
            pos += 1
        conv += float(item.get("conversions", 0))

    if rows > 0:
        positivity = pos / rows
        conv_norm = min(conv / max(rows, 1), 100) / 100
        w.w_clicks = min(0.7, max(0.1, w.w_clicks + (positivity - 0.5) * 0.1 + conv_norm * 0.05))
        w.w_ctr = min(0.4, max(0.05, w.w_ctr + conv_norm * 0.05))
        w.w_impressions = max(0.1, 1.0 - w.w_clicks - w.w_ctr)

    save_weights(state_file, w)
    return w
