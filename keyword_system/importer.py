from __future__ import annotations

import csv
from pathlib import Path


SUPPORTED = {".csv", ".tsv", ".txt"}


def preview_file(path: str, limit: int = 10) -> dict:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(path)
    if p.suffix.lower() not in SUPPORTED:
        raise ValueError(f"Unsupported file type: {p.suffix}")

    if p.suffix.lower() == ".txt":
        lines = [line.strip() for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
        return {"path": str(p), "rows": lines[:limit], "count": len(lines)}

    delimiter = "," if p.suffix.lower() == ".csv" else "\t"
    rows: list[list[str]] = []
    with p.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f, delimiter=delimiter)
        for idx, row in enumerate(reader):
            rows.append(row)
            if idx + 1 >= limit:
                break

    # count full file quickly
    with p.open("r", encoding="utf-8", newline="") as f:
        total = sum(1 for _ in f)

    return {"path": str(p), "rows": rows, "count": total}


def load_seed_keywords(path: str) -> list[str]:
    p = Path(path)
    return [line.strip() for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
