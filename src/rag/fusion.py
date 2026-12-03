from __future__ import annotations

from collections import defaultdict


def fusion_rrf(classements: list[list[int]], k: int = 60) -> dict[int, float]:
    """Reciprocal Rank Fusion, écrite à la main.

    RRF(d) = Σ_r 1 / (k + rang_r(d))
    """
    scores: dict[int, float] = defaultdict(float)
    for classement in classements:
        for rang, index in enumerate(classement, start=1):
            scores[index] += 1.0 / (k + rang)
    return dict(scores)


def classer(scores: dict[int, float], k: int) -> list[tuple[int, float]]:
    return sorted(scores.items(), key=lambda item: item[1], reverse=True)[:k]
