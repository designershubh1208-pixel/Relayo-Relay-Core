from __future__ import annotations

import random


def calculate_backoff_seconds(
    attempt: int,
    base_sec: float = 1.0,
    max_sec: float = 60.0,
    rng: random.Random | None = None,
) -> float:
    """
    Compute exponential backoff delay with full jitter:
        cap = min(max_sec, base_sec * (2 ** attempt))
        delay = uniform(0, cap)
    """
    if attempt < 0:
        raise ValueError("attempt must be >= 0")
    if base_sec < 0 or max_sec < 0:
        raise ValueError("base_sec and max_sec must be >= 0")

    exp_delay = base_sec * (2 ** min(attempt, 30))
    capped = min(max_sec, exp_delay)
    generator = rng if rng is not None else random
    return float(generator.uniform(0.0, capped))
