"""FR-3 & FR-4: De-vig methods.

Two methods exposed:
  multiplicative — simple proportional scaling (fast, standard)
  shin           — Shin (1993) model, accounts for informed-betting fraction z

Both return (p_home, p_draw, p_away, margin) where margin = sum(implied) - 1.
"""

import numpy as np

Probs = tuple[float, float, float, float]  # (p_h, p_d, p_a, margin)


def multiplicative_devig(odds_h: float, odds_d: float, odds_a: float) -> Probs:
    """Proportional de-vig: scale implied probs so they sum to 1."""
    w = np.array([1 / odds_h, 1 / odds_d, 1 / odds_a])
    margin = float(w.sum() - 1.0)
    q = w / w.sum()
    return float(q[0]), float(q[1]), float(q[2]), margin


def shin_devig(odds_h: float, odds_d: float, odds_a: float) -> Probs:
    """Shin (1993) de-vig — closed-form solution.

    Derived from the equilibrium condition in a market with insider fraction z:
        q_i = r_i * (z + (1−z)*r_i)       where r_i = 1/decimal_i
        sum(q_i) = 1  →  z = (1 − S₂) / (W − S₂)

    Compared to multiplicative: favorites get slightly more, longshots slightly
    less, reflecting that insiders' money inflates longshot implied probabilities.
    Falls back to multiplicative when margin is essentially zero.
    """
    r = np.array([1 / odds_h, 1 / odds_d, 1 / odds_a])
    W = float(r.sum())
    margin = W - 1.0

    if margin < 1e-9:
        return float(r[0]), float(r[1]), float(r[2]), 0.0

    S2 = float((r ** 2).sum())
    denom = W - S2
    if abs(denom) < 1e-12:
        # Degenerate — fall back to multiplicative
        q = r / W
    else:
        z = (1.0 - S2) / denom
        q = r * (z + (1.0 - z) * r)

    return float(q[0]), float(q[1]), float(q[2]), margin


def compute_fair_probs(odds_h: float, odds_d: float, odds_a: float) -> dict:
    """Compute both methods. Returns dict keyed by method name."""
    keys = ("p_home", "p_draw", "p_away", "margin")
    return {
        "multiplicative": dict(zip(keys, multiplicative_devig(odds_h, odds_d, odds_a))),
        "shin":           dict(zip(keys, shin_devig(odds_h, odds_d, odds_a))),
    }
