"""Pure-Python statistical rigor helpers: Wilson confidence intervals & flaky detection."""

from __future__ import annotations

import math
from typing import Literal

StabilityClass = Literal["stable_pass", "stable_fail", "flaky"]


def wilson_ci(
    passed: int,
    total: int,
    *,
    z: float = 1.959963984540054,
) -> tuple[float, float]:
    """Compute the two-sided Wilson score confidence interval (default 95% CI).

    Returns (ci_low, ci_high) clamped to [0.0, 1.0]. Zero external dependencies.
    """
    if total <= 0:
        return (0.0, 0.0)
    p = max(0.0, min(1.0, passed / total))
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p + z2 / (2.0 * total)) / denom
    half_width = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * total)) / total)) / denom
    low = max(0.0, min(1.0, center - half_width))
    high = max(0.0, min(1.0, center + half_width))
    return (round(low, 4), round(high, 4))


def classify_stability(passed: int, total: int) -> tuple[StabilityClass, bool, float]:
    """Classify stability across repeated runs.

    Returns (stability_label, is_flaky, flaky_score) where flaky_score peaks at 1.0
    for a 50/50 split and is 0.0 for deterministic 0% or 100% pass rates.
    """
    if total <= 1:
        return ("stable_pass" if passed == total else "stable_fail", False, 0.0)
    if passed == total:
        return ("stable_pass", False, 0.0)
    if passed == 0:
        return ("stable_fail", False, 0.0)
    p = passed / total
    flaky_score = round(4.0 * p * (1.0 - p), 4)
    return ("flaky", True, flaky_score)
