"""Double calcul. Tous les indicateurs et les scores sont recalculés ici depuis les transactions brutes, par une écriture naïve et séparée qui n'emploie aucune fonction de calcul du moteur.
Le moteur, incrémental, doit retrouver les mêmes nombres sur les trois actifs, les deux horizons et plusieurs heures."""
from math import exp, floor, sqrt
import pytest
from macroflow.adapters.synthetic import DEMO_DAY
from macroflow.analysis.scanner import components
from macroflow.engine import factory as F
from macroflow.engine.factory import run, scenario_engine
from macroflow.timeutil import MIN, at

K = {"MES": dict(s=("09:30", "16:00"), prof=4, foot=1, dom=10, d3=.10, rv=1.10, rvc=1.05), "MNQ": dict(s=("09:30", "16:00"), prof=8, foot=4, dom=8, d3=.12, rv=1.20, rvc=1.10), "MGC": dict(s=("08:20", "13:30"), prof=5, foot=2, dom=3, d3=.10, rv=1.15, rvc=1.05)}
clip = lambda x, a=-1.0, b=1.0: max(a, min(b, x))


def minutes(day, hours, trades, until=None):
    """Bougies d'une minute : [ouverture, haut, bas, clôture, transactions]. Sans échange, la minute garde la dernière clôture et un volume nul."""
    a, b = at(day, hours[0]), at(day, hours[1]); n = ((until or b) - a) // MIN; L = [[] for _ in range(n)]
    for t, p, q, s in trades:
        if a <= t < a + n * MIN:
            L[(t - a) // MIN].append((p, q, s))
    out, last = [], None
    for x in L:
        P = [p for p, _, _ in x]; out.append((P[0], max(P), min(P), P[-1], x) if x else (last, last, last, last, [])); last = out[-1][3]
    return out


def grouped(m, n):
    """Bougies de n minutes, minutes vides ignorées ; la dernière peut être incomplète."""
    out = []
    for i in range(0, len(m), n):
        g = [x for x in m[i:i + n] if x[4]] or m[i:i + n][-1:]; out.append((max(x[1] for x in g), min(x[2] for x in g), g[-1][3], len(m[i:i + n]) == n))
    return out


def wilder(sessions, n):
    """ATR de Wilder, 14 périodes, sur la suite des séances ; une bougie incomplète ne compte pas mais sa clôture sert au gap. Renvoie la suite des ATR."""
    tr, prev, atr, out = [], None, None, []
    for m in sessions:
        for h, l, c, full in ([(x[1], x[2], x[3], bool(x[4])) for x in m] if n == 1 else grouped(m, n)):
            if n == 1 and not full:
                continue
            r = h - l if prev is None else max(h - l, abs(h - prev), abs(l - prev)); prev = c
            if not full:
                continue
            tr.append(r); atr = None if len(tr) < 14 else sum(tr) / 14 if len(tr) == 14 else (13 * atr + r) / 14; out.append(atr)
    return out


def profile(T, k):
    """POC, VAH et VAL selon la règle écrite en 5.2."""
    rows = {}
    for p, q, _ in T:
        rows[p // k] = rows.get(p // k, 0) + q
    tot = sum(rows.values()); vw = sum(p * q for p, q, _ in T) / tot; top = max(rows.values()); mid = lambda r: r * k + (k - 1) / 2
    poc = sorted((r for r in rows if rows[r] == top), key=lambda r: (abs(mid(r) - vw), r))[0]; lo = hi = poc; got = top
    while got < .7 * tot - 1e-9:
        up, dn = rows.get(hi + 1, 0) if hi < max(rows) else None, rows.get(lo - 1, 0) if lo > min(rows) else None
        if dn is None or up is not None and up > dn:
            hi += 1; got += up
        elif up is None or dn > up:
            lo -= 1; got += dn
        else:
            hi += 1; lo -= 1; got += up + dn
    return mid(poc), hi * k + k - 1, lo * k


def percentile(v, q):
    v = sorted(v); x = (len(v) - 1) * q; i = floor(x); return v[i] + (x - i) * (v[min(i + 1, len(v) - 1)] - v[i])


def flow(m, prev_minutes, k, dom, atr5_at, levels):
    """Par minute : +1, -1 ou 0 selon les empilements et absorptions confirmées ; et D3 d'une suite quelconque de minutes."""
    B = lambda x: sum(q for _, q, s in x[4] if s > 0); S = lambda x: sum(q for _, q, s in x[4] if s < 0); V = lambda x: sum(q for _, q, _ in x[4])
    ok = lambda x: bool(x[4]) and B(x) + S(x) >= .9 * V(x) - 1e-9; hist = [B(x) + S(x) for x in prev_minutes if ok(x)]; ev, cand, W, PV = [], 0, 0, 0
    for i, x in enumerate(m):
        W += V(x); PV += sum(p * q for p, q, _ in x[4]); b, s = {}, {}
        for p, q, d in x[4]:
            (b if d > 0 else s if d < 0 else {})[p // k] = (b if d > 0 else s if d < 0 else {}).get(p // k, 0) + q
        buy = {r for r in b if b[r] >= dom and s.get(r - 1, 0) > 0 and b[r] / s[r - 1] >= 3}; sell = {r for r in s if s[r] >= dom and b.get(r + 1, 0) > 0 and s[r] / b[r + 1] >= 3}
        stack = lambda R: any(r + 1 in R and r + 2 in R for r in R); conf = cand if cand > 0 and x[3] > m[i - 1][1] or cand < 0 and x[3] < m[i - 1][2] else 0; cand = 0
        if ok(x):
            D, amp = (B(x) - S(x)) / (B(x) + S(x)), x[1] - x[2]
            if amp and len(hist) >= 30 and B(x) + S(x) >= percentile(hist[-30:], .8):
                pos = (x[3] - x[2]) / amp; cand = 1 if D <= -.25 and pos >= 2 / 3 else -1 if D >= .25 and pos <= 1 / 3 else 0
                tol = max(2, -(-.15 * atr5_at(i) // 1)); edge = x[2] if cand > 0 else x[1]                                     # près du VWAP ou d'un niveau de la veille
                cand = cand if any(x[2] - tol <= L <= x[1] + tol and abs(edge - L) <= tol + amp for L in (PV / W, *levels)) else 0
            hist.append(B(x) + S(x)); up, dn = stack(buy) or conf > 0, stack(sell) or conf < 0; ev.append(0 if up == dn else 1 if up else -1)
        else:
            ev.append(None)
    press = lambda L: (sum(map(B, L)) - sum(map(S, L))) / (sum(map(B, L)) + sum(map(S, L)))
    return ev, press


@pytest.fixture(scope="module")
def raw():
    """Transactions brutes des 25 séances de référence, puis de la séance de démonstration, sans aucun agrégat."""
    past = [(d, {r: list(zip(*(getattr(x, a).tolist() for a in ("tt", "tp", "tq", "ts")))) for r, x in tk.items()}) for d, tk in F.synth_history(25, "demo", DEMO_DAY)]
    e, ev = scenario_engine("demo"); return past, e, ev


def test_indicateurs_et_scores_retrouves_depuis_les_transactions(raw):
    past, e, ev = raw; seen, i0, kinds = 0, 0, set()
    for hh in ("09:56", "10:00", "10:07", "10:41", "11:33", "12:18", "12:59"):
        t = at(DEMO_DAY, hh); i1 = next(i for i, x in enumerate(ev) if x[0] > t + 200_000); [e.process(x) for x in ev[i0:i1]]; e.advance(t + 200_000); i0 = i1
        for r, k in K.items():
            old = [minutes(d, k["s"], T[r]) for d, T in past]; m = minutes(DEMO_DAY, k["s"], [(x[3], x[5], x[6], x[7]) for x in ev[:i1] if x[1] == 1 and x[2] == r], t); st = e.states[r]
            vol = lambda x: sum(q for _, q, _ in x[4]); T = [y for x in m for y in x[4]]; W = sum(q for _, q, _ in T); vw = sum(p * q for p, q, _ in T) / W; b = st.cur.minutes[-1]; n = len(m)
            assert (b.o, b.h, b.l, b.c, b.v, n) == (*m[-1][:4], vol(m[-1]), len(st.cur.minutes)) and b.vwap == pytest.approx(vw) and b.sigma == pytest.approx(sqrt(sum(q * (p - vw) ** 2 for p, q, _ in T) / W)) and b.cvd == sum(q * s for _, q, s in T)
            A = {u: wilder(old + [m], u) for u in (1, 5, 15, 60)}
            for u in A:
                assert st.atr[u].value == pytest.approx(A[u][-1]), (r, hh, u)
            ref = old[-20:]; rv, rvc = vol(m[-1]) / (sum(vol(s[n - 1]) for s in ref) / 20), W / (sum(vol(x) for s in ref for x in s[:n]) / 20); assert (b.rvol, b.rvol_cum) == (pytest.approx(rv), pytest.approx(rvc))
            y = profile([z for x in old[-1] for z in x[4]], k["prof"]); L = st.prev_levels; assert (L["poc_mid"], L["vah"], L["val"]) == y
            w5 = [(lambda Z: sum(p * q for p, q, _ in Z) / sum(q for _, q, _ in Z))([z for x in m[:j] for z in x[4]]) for j in range(5, n + 1, 5)]; a5 = A[5]; S = (w5[-1] - w5[-4]) / a5[-1] if len(w5) > 3 else None
            done = sum(len(s) // 5 for s in old); ev_, press = flow(m, [x for s in old for x in s], k["foot"], k["dom"], lambda i: a5[done + (i // 5) - 1], y)
            for h in (5, 30):
                c = components(st, h); u = 5 if h == 5 else 15; a = A[u][-1]; med = sorted(A[u][-21:-1]); med = (med[9] + med[10]) / 2; p0 = m[-1][3]
                fp = ev_[-3:] if h == 5 else ev_[-15:]
                if S is None or None in fp or len(fp) < (3 if h == 5 else 15):
                    assert c["missing"] and "scores" not in c; continue
                V = .5 * clip((p0 - vw) / a) + .5 * clip(S / .10); g = profile([z for x in m[:-2] for z in x[4]], k["prof"]) if h == 5 else y; z = [x[3] for x in m[-2:]] if h == 5 else [x[2] for x in grouped(m[:n // 5 * 5], 5)[-2:]]
                P = 1 if min(z) > g[1] else -1 if max(z) < g[2] else .5 * clip((p0 - g[0]) / max(g[1] - g[2], 1)); d = press(m[-3:]) if h == 5 else sum(press(m[n - 3 * (j + 1):n - 3 * j]) for j in range(5)) / 5
                C, F_ = clip(d / k["d3"]), sum(fp) / len(fp); act, vo = clip((rv / k["rv"]) if h == 5 else rvc / k["rvc"], .5, 1.5), clip(a / med, .5, 1.5); w = (.30, .20, .50) if h == 5 else (.45, .30, .25)
                D = w[0] * V + w[1] * P + w[2] * (C + F_) / 2; I = clip(D * (.75 + .25 * act)); R = ((abs(S) <= .05) + (g[2] <= p0 <= g[1]) + (abs(C) <= .25 and abs(F_) <= .25) + (act <= 1 and vo <= 1)) / 4
                assert [c[q] for q in ("V", "P", "C", "F", "act", "vol", "direction", "impulsion", "R")] == pytest.approx([V, P, C, F_, act, vo, D, I, R]), (r, hh, h)
                raw3 = (2 * I, -2 * I, 3 * (R - .5) - abs(I)); X = [exp(v - max(raw3)) for v in raw3]; X = [97 * v / sum(X) for v in X]; pts = [floor(v + 1e-9) for v in X]
                for j in sorted(range(3), key=lambda j: (-round(X[j] - pts[j], 9), j))[:97 - sum(pts)]:
                    pts[j] += 1
                assert list(c["scores"]["points"].values()) == [v + 1 for v in pts] and sum(pts) == 97; seen += 1
                kinds |= {"F" if F_ else "F0", "maintien" if abs(P) == 1 else "zone", "borné" if abs(V) == 1 or abs(C) == 1 else "libre", f"R{R:g}", max(zip(pts, "HBR"))[1]}
    assert seen >= 30 and {"F", "F0", "maintien", "zone", "borné", "libre", "R0", "H", "B", "R"} <= kinds, kinds                     # cas variés, pas seulement une matinée calme
