"""Générateur de marché FICTIF à graine fixe : transactions signées et cotations, scénarios nommés.

Le générateur ne connaît aucune règle de décision et n'écrit aucun signal : il produit des prix, des
volumes et des agresseurs. Les scénarios imposent une trajectoire (tendance, repli, choc...), puis le
vrai moteur décide seul.
"""
from __future__ import annotations
import zlib
from dataclasses import dataclass, field, replace
from datetime import date
import numpy as np
from ..timeutil import MIN, SEC, at
from ..instruments import SPECS, ROOTS
from ..market_data.state import Minute

DEMO_DAY = date(2026, 3, 17)     # semaine de décalage d'heure Europe / États-Unis
LAT = 20_000                      # latence fictive de réception, µs
# base (ticks), amplitude 1 min (ticks), volume moyen par minute, spread usuel
BASE = {"MES": (27600, 4.6, 620, 1), "MNQ": (100800, 24.0, 420, 1), "MGC": (43000, 7.0, 260, 1)}
ALIGN = {"MES": 4, "MNQ": 8, "MGC": 10}
ROWS = {"MES": 4, "MNQ": 8, "MGC": 5}      # rangées servant à placer les niveaux, fixes quels que soient les réglages


def rng(*key):
    return np.random.default_rng(zlib.crc32("|".join(map(str, key)).encode()))


@dataclass
class Seg:
    """Segment de trajectoire. Unités : u = amplitude 1 min typique de l'actif."""
    n: int
    kind: str = "drift"           # drift | vwap | hold
    d: float = 0.0                # u par minute (drift) ; décalage au VWAP en u (vwap)
    bias: float | None = None     # part acheteuse - 0,5 ; None = liée au mouvement
    vol: float = 1.0
    noise: float = 1.0
    unk: float = 0.02             # part de volume sans agresseur connu
    spread: int | None = None
    quotes: bool = True
    k: float = .30                # force de rappel vers le VWAP
    dip: float = 0.0              # creux intra-minute en u (mèche)
    gap: float = 0.0              # saut de prix en u au début du segment


def regime(r, n):
    """Séance ordinaire : alternance aléatoire de tendances, replis et plages."""
    out, left = [], n
    tr = r.choice([-1, 1])
    while left > 0:
        k = int(min(left, r.integers(8, 36)))
        x = r.random()
        if x < .36:
            out.append(Seg(k, "drift", float(tr * r.uniform(.10, .42)), vol=float(r.uniform(.9, 1.35))))
        elif x < .66:
            out.append(Seg(min(k, 14), "vwap", float(r.normal(0, .8)), vol=float(r.uniform(.7, 1.1))))
            k = min(k, 14)
        else:
            out.append(Seg(k, "hold", vol=float(r.uniform(.65, 1.0))))
        if r.random() < .18:
            tr = -tr
        left -= k
    return out


class Ticks:
    """Transactions et cotations d'une séance, en tableaux numpy."""
    __slots__ = ("root", "tt", "tp", "tq", "ts", "qt", "qb", "qbs", "qa", "qas", "vwap_path", "day")

    def trades_only(self):
        """Copie compacte sans cotations, pour garder l'historique de préchauffage en mémoire."""
        k = Ticks()
        k.root, k.day, k.vwap_path = self.root, self.day, []
        k.tt, k.tp, k.tq, k.ts = self.tt, self.tp.astype(np.int32), self.tq.astype(np.int32), self.ts.astype(np.int8)
        for a in ("qt", "qb", "qbs", "qa", "qas"):
            setattr(k, a, np.zeros(0, np.int64))
        return k

    def shift(self, k):
        self.tp += k; self.qb += k; self.qa += k
        self.vwap_path = [v + k for v in self.vwap_path]
        return self

    def concat(self, o):
        for a in ("tt", "tp", "tq", "ts", "qt", "qb", "qbs", "qa", "qas"):
            setattr(self, a, np.concatenate([getattr(self, a), getattr(o, a)]))
        self.vwap_path = self.vwap_path + o.vwap_path
        return self


def simulate(root, start_us, segs, p0, r, n_slots=390, slot0=0, vscale=1.0, vwap0=None) -> Ticks:
    base, u, v0, sp0 = BASE[root]
    segl = [s for s in segs for _ in range(s.n)]
    first = {}
    i = 0
    for s in segs:
        first[i] = s; i += s.n
    p = float(p0)
    W, PV = vwap0 or (0.0, 0.0)
    acc = {k: [] for k in ("tt", "tp", "tq", "ts", "qt", "qb", "qbs", "qa", "qas")}
    path, anchor, mom = [], p, 0.0
    for m, s in enumerate(segl):
        if m in first:
            if s.kind == "hold" or s.gap:
                p += s.gap * u
            anchor = p
        vw = PV / W if W else p
        x = (m + slot0) / max(1, n_slots)
        ushape = 1.0 + .9 * np.exp(-x * 14) + .55 * np.exp(-(1 - x) * 12) - .22 * np.exp(-((x - .5) ** 2) / .03)
        if s.kind == "vwap":
            mv = (vw + s.d * u - p) * s.k + r.normal(0, .35) * u * s.noise
        elif s.kind == "hold":
            mv = (anchor - p) * .25 + r.normal(0, .55) * u * s.noise
        else:
            mv = s.d * u + r.normal(0, .42) * u * s.noise
        mv = float(np.clip(mv, -3.2 * u, 3.2 * u))
        # 60 pas d'une seconde : pont brownien entre l'ouverture et la clôture
        w = r.normal(0, 1, 60).cumsum()
        lin = np.arange(1, 61) / 60
        w = (w - lin * w[-1]) * u * .055 * s.noise
        mid = p + mv * lin + w - s.dip * u * np.sin(np.pi * np.minimum(1, lin * 1.15))
        p = p + mv
        b = s.bias if s.bias is not None else float(np.clip(.17 * mv / u + r.normal(0, .05), -.33, .33))
        vol = v0 * vscale * ushape * s.vol * float(np.exp(r.normal(0, .16))) * (1 + .22 * min(3, abs(mv) / u))
        t0 = start_us + m * MIN
        spread = s.spread or sp0
        bid = np.floor(mid - (spread - 1) / 2).astype(np.int64)
        ask = bid + spread
        qt = t0 + np.arange(60, dtype=np.int64) * SEC + r.integers(1_000, 400_000, 60)      # 64 bits explicites : microsecondes
        qt[0] = t0 + 1_000
        if s.quotes:
            acc["qt"].append(qt); acc["qb"].append(bid); acc["qa"].append(ask)
            acc["qbs"].append(r.integers(6, 60, 60)); acc["qas"].append(r.integers(6, 60, 60))
        nt = r.poisson(.95 * max(.6, min(3.0, s.vol ** 1.6)), 60)
        if nt.sum() == 0:
            nt[30] = 1
        idx = np.repeat(np.arange(60, dtype=np.int64), nt.astype(np.intp))
        k = len(idx)
        tt = t0 + idx * SEC + r.integers(420_000, 999_000, k)
        o = np.argsort(tt, kind="stable")
        tt, idx = tt[o], idx[o]
        side = np.where(r.random(k) < .5 + b, 1, -1)
        q = r.exponential(1, k) + .5
        q = np.maximum(1, np.round(q / q.sum() * vol)).astype(np.int64)
        px = np.where(side > 0, ask[idx], bid[idx])
        W += q.sum(); PV += float((px * q).sum())
        if s.unk > 0:
            side = np.where(r.random(k) < s.unk, 0, side)
        acc["tt"].append(tt); acc["tp"].append(px); acc["tq"].append(q); acc["ts"].append(side)
        path.append(PV / W)
    t = Ticks()
    t.root = root
    for k_, v in acc.items():
        setattr(t, k_, np.concatenate(v) if v else np.zeros(0, np.int64))
    t.vwap_path = path
    return t


FAM = [("CPI", "IPC mensuel (fictif)", "major", "%", .1), ("NFP", "Créations d'emplois (fictives)", "major", "emplois", 40_000), ("RETAIL", "Ventes au détail (fictives)", "high", "%", .3)]


def macro_day(seed, day):
    """Annonce fictive d'une séance passée (une séance sur trois environ), ou None. Aucun lien imposé entre surprise et sens."""
    r = rng(seed, "macro", day)
    if r.random() > .36:
        return None
    fam, title, kind, unit, step = FAM[int(r.integers(0, 3))]
    cons = round(float(r.integers(1, 5)) * step, 6)
    val = round(cons + float(r.integers(-2, 3)) * step, 6)
    x = r.random()
    return {"family": fam, "title": title, "kind": kind, "unit": unit, "hhmm": "10:00" if x < .5 else "10:30" if x < .8 else "11:00", "consensus": cons, "value": val,
            "late_s": 90 if r.random() < .15 else 1, "size": abs(val - cons) / step, "dir": {x: int(r.choice([-1, 1])) for x in ROOTS}}


def macro_messages(seed, days):
    M = []
    for d in days:
        e = macro_day(seed, d)
        if not e:
            continue
        T, eid = at(d, e["hhmm"]), f"HIST-{e['family']}-{d}"
        pre = at(d, "07:00")
        M += [(pre, eid, "schedule", dict(family=e["family"], title=e["title"], kind=e["kind"], unit=e["unit"], scheduled=T, period=str(d), source="Calendrier fictif MACROFLOW", fictive=True, prev_initial=e["consensus"])),
              (pre, eid, "consensus", dict(value=e["consensus"])),
              (T + e["late_s"] * SEC, eid, "release", dict(value=e["value"], official_at=T + (e["late_s"] - 1) * SEC))]
    return M


def episode(r):
    """Tendance, repli vers le VWAP, puis relance ou échec tirés au sort. Renvoie (segments, minute du repli)."""
    k = int(r.integers(16, 30))
    f = 1.5 if r.random() < .5 else 1.1
    L = [Seg(4, "drift", float(r.uniform(.5, .8)), vol=1.2), Seg(k, "drift", float(r.uniform(.35, .58)), vol=1.1), Seg(6, "vwap", 1.4, k=.45, vol=.8, noise=.5, bias=-.07), Seg(1, "vwap", .1, k=.9, vol=.9, noise=.4),
         Seg(1, "drift", f, vol=float(r.uniform(1.4, 2.2)), bias=float(r.uniform(.18, .32)), noise=.5), Seg(2, "drift", .9 * f, vol=1.7, bias=float(r.uniform(.15, .31)), noise=.5)]
    if r.random() < .46:
        L += [Seg(int(r.integers(8, 24)), "drift", float(r.uniform(.3, .6)), vol=1.3, bias=.12)]
    else:
        L += [Seg(int(r.integers(4, 9)), "drift", float(-r.uniform(.5, .95)), vol=1.4, bias=-.18), Seg(10, "hold")]
    if r.random() < .5:
        L = [replace(x, d=-x.d, bias=None if x.bias is None else -x.bias) for x in L]
    return L, k + 11


def levels_of(tk, root):
    """POC, VAH et VAL d'une séance fictive, pour ouvrir la suivante à proximité. Indépendant des réglages."""
    from ..indicators.core import profile_levels
    p, i = np.unique(tk.tp, return_inverse=True)
    return profile_levels(dict(zip(p.tolist(), np.bincount(i, tk.tq).astype(np.int64).tolist())), ROWS[root], 70.0)


def session_ticks(root, w, seed, p0, prev=None) -> Ticks:
    """Séance fictive `w`. `prev` : séance précédente, pour les séances à épisode ouvertes près de ses niveaux."""
    r = rng(seed, root, w.day)
    pull = None
    if prev is not None and r.random() < .75:
        ep, pull = episode(r)
        segs = ep + regime(r, w.slots - sum(x.n for x in ep))
    else:
        segs = regime(r, w.slots)
    e = macro_day(seed, w.day)
    if e:                                       # choc de volatilité au moment de l'annonce
        i = int((at(w.day, e["hhmm"]) + e["late_s"] * SEC - w.start) // MIN)
        flat = [replace(s, n=1) for s in segs for _ in range(s.n)]
        k, d = .6 + .8 * e["size"], e["dir"][root]
        for j, x in enumerate((1.0, .5, -.25, .2)):
            if 0 <= i + j < len(flat):
                flat[i + j] = Seg(1, "drift", d * k * x, vol=(3.6, 2.6, 1.8, 1.4)[j], noise=1.7, spread=BASE[root][3] + (2 if j == 0 else 1 if j == 1 else 0), gap=d * k if j == 0 else 0)
        segs = flat
    tk = simulate(root, w.start, segs, p0, r, w.slots, vscale=float(np.exp(r.normal(0, .10))))
    if pull is not None:
        L = levels_of(prev, root)
        lv = L[("vah", "poc_mid", "val")[int(r.integers(0, 3))]] + r.normal(0, .8) * BASE[root][1]
        tk.shift(round((lv - tk.vwap_path[pull]) / ALIGN[root]) * ALIGN[root])
    return tk


def history(seed, days, window):
    """Séances fictives successives : {actif: Ticks} pour chaque jour. window(actif, jour) -> fenêtre de référence."""
    last = {r: None for r in ROOTS}
    for d in days:
        out = {}
        for r in ROOTS:
            pv = last[r]
            p = BASE[r][0] if pv is None else next_open(r, int(pv.tp[-1]), seed, pv.day)
            out[r] = tk = session_ticks(r, window(r, d), seed, p, pv)
            tk.day = d
            last[r] = tk
        yield d, out


def next_open(root, last, seed, day):
    return last + int(rng(seed, "gap", root, day).normal(0, 2.0) * BASE[root][1])


def load_minutes(st, tk: Ticks):
    """Chemin rapide de préchauffage : mêmes agrégats que l'ingestion transaction par transaction (testé)."""
    if not len(tk.tt):
        return
    ms = tk.tt - tk.tt % MIN
    cuts = np.flatnonzero(np.diff(ms)) + 1
    for a, b in zip(np.r_[0, cuts], np.r_[cuts, len(ms)]):
        p, q, s = (x[a:b].astype(np.int64) for x in (tk.tp, tk.tq, tk.ts))
        m = Minute(int(ms[a]))
        m.o, m.c, m.h, m.l = int(p[0]), int(p[-1]), int(p.max()), int(p.min())
        m.v, m.n = int(q.sum()), b - a
        m.pv, m.p2v = int((p * q).sum()), int((p * p * q).sum())
        n = m.h - m.l + 1
        cb, cs, cu = (np.bincount((p[s == k] - m.l).astype(np.intp), q[s == k], n).astype(np.int64) for k in (1, -1, 0))
        m.buy, m.sell, m.unk = int(cb.sum()), int(cs.sum()), int(cu.sum())
        run = np.cumsum(q * s)
        m.dh, m.dl = max(0, int(run.max())), min(0, int(run.min()))
        tot = cb + cs + cu
        m.px = {m.l + int(i): [int(cb[i]), int(cs[i]), int(cu[i])] for i in np.flatnonzero(tot)}
        st.accs[m.start] = m
    st.last = int(tk.tp[-1])


def to_events(tk: Ticks, inst: str, tag: str, seq0=0, lat=LAT) -> list[tuple]:
    """Fusionne cotations et transactions en événements ordonnés, numéros de séquence continus."""
    nq, nt = len(tk.qt), len(tk.tt)
    t = np.concatenate([tk.qt, tk.tt])
    k = np.concatenate([np.zeros(nq, np.int8), np.ones(nt, np.int8)])
    o = np.lexsort((k, t))
    Q = list(zip(tk.qt.tolist(), tk.qb.tolist(), tk.qbs.tolist(), tk.qa.tolist(), tk.qas.tolist()))
    X = list(zip(tk.tt.tolist(), tk.tp.tolist(), tk.tq.tolist(), tk.ts.tolist()))
    out = []
    for seq, i in enumerate(o.tolist(), seq0):
        if i < nq:
            e = Q[i]
            out.append((e[0] + lat, 0, inst, e[0], seq, e[1], e[2], e[3], e[4]))
        else:
            e = X[i - nq]
            out.append((e[0] + lat, 1, inst, e[0], seq, e[1], e[2], e[3], f"{tag}{seq}"))
    return out


def merge(lists: list[list[tuple]]) -> list[tuple]:
    """Tri global : heure de réception, type, actif, séquence (ordre documenté des égalités)."""
    R = {r: i for i, r in enumerate(ROOTS)}
    out = [e for l in lists for e in l]
    out.sort(key=lambda e: (e[0], e[1], R[e[2]], e[4] if e[4] is not None else -1))
    return out
