"""Les six indicateurs, en fonctions pures. Prix en ticks entiers ; None signifie N/D."""
from __future__ import annotations
from bisect import bisect_left
from math import sqrt


# 5.1 VWAP ---------------------------------------------------------------------------------------
def vwap_stats(w: int, pv: int, p2v: int):
    """VWAP et sigma depuis les sommes exactes (entiers) : var = (W·Σp²q - (Σpq)²) / W²."""
    if w <= 0:
        return None, None
    return pv / w, sqrt(max(0, w * p2v - pv * pv)) / w


def vwap_of(trades):
    """trades : (prix, quantité). Renvoie (vwap, variance) ou (None, None)."""
    w = sum(q for _, q in trades)
    if w <= 0:
        return None, None
    m = sum(p * q for p, q in trades) / w
    return m, sum(q * (p - m) ** 2 for p, q in trades) / w


def slope(vwap_now, vwap_3, atr5):
    return None if vwap_now is None or vwap_3 is None or not atr5 else (vwap_now - vwap_3) / atr5


# 5.2 Volume Profile -----------------------------------------------------------------------------
def rows_of(px: dict, k: int) -> dict:
    """Regroupe {prix: volume} en rangées de k ticks (clé = borne inférieure, origine fixe 0)."""
    out: dict[int, int] = {}
    for p, v in px.items():
        r = p // k * k
        out[r] = out.get(r, 0) + v
    return out


def profile_levels(px: dict, k: int, va_pct: float = 70.0, vwap: float | None = None):
    """POC, VAH, VAL. Rangées vides incluses. Égalité POC : centre le plus proche du VWAP, puis la plus basse."""
    rows = rows_of(px, k)
    tot = sum(rows.values())
    if tot <= 0:
        return None
    if vwap is None:
        vwap = sum(p * v for p, v in px.items()) / sum(px.values())
    mx = max(rows.values())
    half = (k - 1) / 2
    poc = min((r for r, v in rows.items() if v == mx), key=lambda r: (abs(r + half - vwap), r))
    lo = hi = poc
    mn, mxr = min(rows), max(rows)
    acc, need = mx, tot * va_pct / 100
    while acc < need - 1e-9 and (lo > mn or hi < mxr):
        up = rows.get(hi + k, 0) if hi < mxr else -1
        dn = rows.get(lo - k, 0) if lo > mn else -1
        if up >= dn and up >= 0:
            hi += k; acc += up
            if up == dn:
                lo -= k; acc += dn
        else:
            lo -= k; acc += dn
    return {"poc": poc, "poc_hi": poc + k - 1, "poc_mid": poc + half, "val": lo, "vah": hi + k - 1, "total": tot, "va_vol": acc, "k": k}


def _pct(sorted_vals, q):
    """Percentile par interpolation linéaire."""
    n = len(sorted_vals)
    if not n:
        return None
    x = (n - 1) * q / 100
    i = int(x)
    return sorted_vals[i] if i + 1 >= n else sorted_vals[i] + (x - i) * (sorted_vals[i + 1] - sorted_vals[i])


def nodes(px: dict, k: int):
    rows = rows_of(px, k)
    if len(rows) < 7:
        return [], []
    ks = list(range(min(rows), max(rows) + k, k))
    v = [rows.get(r, 0) for r in ks]
    s = [None] + [(v[i - 1] + v[i] + v[i + 1]) / 3 for i in range(1, len(v) - 1)] + [None]
    vals = sorted(x for x in s if x is not None)
    hi, lo = _pct(vals, 80), _pct(vals, 20)
    H = [ks[i] for i in range(2, len(s) - 2) if s[i] > hi and s[i] >= s[i - 1] and s[i] > s[i + 1]]
    L = [ks[i] for i in range(2, len(s) - 2) if s[i] < lo and s[i] <= s[i - 1] and s[i] < s[i + 1]]
    return H, L


# 5.3 CVD ----------------------------------------------------------------------------------------
def delta_stats(buy: int, sell: int, unk: int):
    """delta, delta relatif D, couverture %."""
    c, t = buy + sell, buy + sell + unk
    return buy - sell, ((buy - sell) / c if c else None), (100 * c / t if t else None)


def d_window(bars, cov_min: float):
    """Delta relatif agrégé d'une suite de barres closes ; None si une barre manque de couverture."""
    b = s = 0
    for x in bars:
        if x.buy is None or x.cov is None or x.cov < cov_min - 1e-9:
            return None
        b += x.buy; s += x.sell
    return (b - s) / (b + s) if b + s else None


def pivots(vals, high: bool, side: int = 2):
    """Indices des pivots confirmés par `side` barres de chaque côté. À extrême égal, la première barre est retenue."""
    sg = 1 if high else -1
    out = []
    for i in range(side, len(vals) - side):
        v = vals[i] * sg
        if all(v > vals[j] * sg for j in range(i - side, i)) and all(v >= vals[j] * sg for j in range(i + 1, i + side + 1)):
            out.append(i)
    return out


# 5.4 Footprint ----------------------------------------------------------------------------------
def fp_rows(px: dict, k: int) -> dict:
    """{prix: [achat, vente, inconnu]} -> rangées de k ticks."""
    out: dict[int, list] = {}
    for p, (b, s, u) in px.items():
        r = out.get(p // k * k)
        if r is None:
            out[p // k * k] = [b, s, u]
        else:
            r[0] += b; r[1] += s; r[2] += u
    return out


def imbalances(rows: dict, k: int, ratio: float, min_dom: int):
    """Déséquilibres diagonaux. Dénominateurs nuls et rangées hors grille ignorés."""
    B, S = [], []
    for r, (b, s, _) in rows.items():
        dn, up = rows.get(r - k), rows.get(r + k)
        if dn and b >= min_dom and dn[1] > 0 and b / dn[1] >= ratio:
            B.append(r)
        if up and s >= min_dom and up[0] > 0 and s / up[0] >= ratio:
            S.append(r)
    return sorted(B), sorted(S)


def stacks(levels: list, k: int, n: int):
    """Suites d'au moins n rangées consécutives : [(bas, haut, nombre)]."""
    out, run = [], []
    for r in levels + [None]:
        if run and r is not None and r == run[-1] + k:
            run.append(r)
        else:
            if len(run) >= n:
                out.append((run[0], run[-1], len(run)))
            run = [r]
    return out


def absorption(bar, D, vol, prev_vols, thr, pctile):
    """+1 achat possible, -1 vente possible, 0 rien. prev_vols : 30 volumes classés précédents."""
    if D is None or bar.h == bar.l or len(prev_vols) < 30:
        return 0
    if vol < _pct(sorted(prev_vols), pctile):
        return 0
    pos = (bar.c - bar.l) / (bar.h - bar.l)
    return 1 if D <= -thr and pos >= 2 / 3 else -1 if D >= thr and pos <= 1 / 3 else 0


def exhaustion(rows: dict, k: int, pct: float, min_dom: int, close: int):
    """(sommet, creux) : l'agresseur se tarit à la rangée extrême, et la barre clôture en deçà. Lecture facultative."""
    if len(rows) < 4:
        return False, False
    top, bot, z = max(rows), min(rows), (0, 0, 0)
    up = sum(rows.get(top - i * k, z)[0] for i in (1, 2, 3)) / 3
    dn = sum(rows.get(bot + i * k, z)[1] for i in (1, 2, 3)) / 3
    return up >= min_dom and rows[top][0] <= pct / 100 * up and close < top, dn >= min_dom and rows[bot][1] <= pct / 100 * dn and close >= bot + k


# 5.5 RVOL ---------------------------------------------------------------------------------------
def rvol(vol, refs, minimum: int = 10):
    """Volume du créneau / moyenne des mêmes créneaux historiques (None = créneau absent)."""
    r = [x for x in refs if x is not None]
    if len(r) < minimum:
        return None
    m = sum(r) / len(r)
    return vol / m if m > 0 else None


# 5.6 ATR ----------------------------------------------------------------------------------------
def true_range(h, l, prev_c):
    return h - l if prev_c is None else max(h - l, abs(h - prev_c), abs(l - prev_c))


class Wilder:
    __slots__ = ("n", "seed", "value")

    def __init__(self, n: int):
        self.n, self.seed, self.value = n, [], None

    def push(self, tr: float):
        if self.value is None:
            self.seed.append(tr)
            if len(self.seed) == self.n:
                self.value = sum(self.seed) / self.n
        else:
            self.value = ((self.n - 1) * self.value + tr) / self.n
        return self.value

    def copy(self):
        w = Wilder(self.n)
        w.seed, w.value = list(self.seed), self.value
        return w


def median(xs):
    s = sorted(xs)
    n = len(s)
    return None if not n else (s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2)


def pct_rank(xs, v):
    s = sorted(xs)
    return 100 * bisect_left(s, v) / len(s) if s else None
