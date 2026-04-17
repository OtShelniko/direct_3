from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass
class Candidate:
    keyword: str
    source: str
    impressions: int = 0
    clicks: int = 0
    ctr: float = 0.0


@dataclass
class Weights:
    w_impressions: float = 0.5
    w_clicks: float = 0.35
    w_ctr: float = 0.15


def score_keyword(c: Candidate, w: Weights) -> float:
    return (
        c.impressions * w.w_impressions
        + c.clicks * 100 * w.w_clicks
        + c.ctr * 1000 * w.w_ctr
    )


def rank(candidates: Iterable[Candidate], top_n: int, w: Weights) -> list[tuple[Candidate, float]]:
    scored = [(c, score_keyword(c, w)) for c in candidates]
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:top_n]
