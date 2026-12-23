"""Scores techniques A4 : fonctions pures, testables à la main. Ce ne sont pas des probabilités."""
from __future__ import annotations
from math import exp, floor, ceil

SCEN = ("hausse", "baisse", "range")
LAB = {"hausse": "Hausse", "baisse": "Baisse", "range": "Range"}


def clip(x, a=-1.0, b=1.0):
    return min(b, max(a, x))


def largest_remainder(parts, total):
    """Répartition entière de `total` ; à reste égal, ordre d'affichage stable."""
    raw = [p * total for p in parts]
    out = [floor(x + 1e-9) for x in raw]
    order = sorted(range(len(raw)), key=lambda i: (-round(raw[i] - out[i], 9), i))
    for i in order[: total - sum(out)]:
        out[i] += 1
    return out


def scores(impulsion: float, R: float) -> dict:
    """Trois points de soutien relatifs, total 100, plancher technique de 1 par scénario."""
    B = (2 * impulsion, -2 * impulsion, 3 * (R - .5) - abs(impulsion))
    m = max(B)
    e = [exp(b - m) for b in B]
    parts = [x / sum(e) for x in e]
    pts = [1 + n for n in largest_remainder(parts, 97)]
    o = sorted(range(3), key=lambda i: (-parts[i], i))
    return {"raw": dict(zip(SCEN, B)), "parts": dict(zip(SCEN, parts)), "points": dict(zip(SCEN, pts)), "dominant": SCEN[o[0]], "second": SCEN[o[1]],
            "gap_part": parts[o[0]] - parts[o[1]], "gap_points": pts[o[0]] - pts[o[1]], "tie": abs(parts[o[0]] - parts[o[1]]) < 1e-12}


def impulse(direction, activity):
    return clip(direction * (.75 + .25 * activity))


def band_ticks(k: float, atr: float) -> int:
    return max(2, ceil(k * atr - 1e-9))


def outcome(p0: float, b: float, close: float) -> str:
    """Bornes incluses dans le range."""
    return "hausse" if close > p0 + b else "baisse" if close < p0 - b else "range"


def pct_tenths(probs):
    """Trois pourcentages au dixième, total 100,0 exactement, sans plancher."""
    return [x / 10 for x in largest_remainder(list(probs), 1000)]
