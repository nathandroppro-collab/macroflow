"""Gamma Exposure facultatif. Convention : USD d'équivalent notionnel de couverture pour 1 % du sous-jacent.

brut par série = |gamma| x open interest x multiplicateur x F² x 0,01 (concentration, sans direction)
net estimé     = même formule avec la position nette signée des teneurs de marché, jamais déduite de call/put.
"""
from __future__ import annotations
from dataclasses import dataclass, field, replace
from math import exp, log, sqrt, pi, isfinite
import numpy as np
from ..timeutil import SEC, ny_date, at
from ..instruments import SPECS

YEAR = 365.0 * 86400 * SEC


@dataclass
class Opt:
    option_id: str
    kind: str                     # C | P
    strike: float
    expiry: int                   # µs UTC, heure exacte
    multiplier: float             # USD par point
    style: str = "european"
    oi: float | None = None
    iv: float | None = None
    rate: float | None = 0.0
    gamma: float | None = None    # par point, option longue
    gamma_unit: str = ""          # doit valoir "per_point" pour être utilisé
    net: float | None = None      # position nette estimée des teneurs de marché, en contrats signés
    net_method: str = ""
    oi_date: str = ""
    oi_at: int | None = None      # disponibilité de l'open interest
    vol_at: int | None = None     # âge de la volatilité ou du gamma
    net_at: int | None = None


@dataclass
class Chain:
    chain_id: str
    inst: str
    source_contract: str
    options: list = field(default_factory=list)
    underlying: float | None = None
    under_at: int | None = None
    received_at: int = 0
    source: str = ""
    published: str = ""
    fictive: bool = False
    matched: bool = True          # correspondance vérifiée avec le contrat étudié
    match_note: str = ""
    oi_universe: float | None = None   # dénominateur de couverture vérifiable
    delayed: bool = False
    rights: str = ""


def black76_gamma(F, K, T, sigma, r=0.0):
    """Gamma par point d'une option européenne sur future, longue. T en années."""
    if not (F > 0 and K > 0 and T > 0 and sigma and sigma > 0):
        return None
    d1 = (log(F / K) + .5 * sigma * sigma * T) / (sigma * sqrt(T))
    return exp(-(r or 0) * T) * exp(-.5 * d1 * d1) / sqrt(2 * pi) / (F * sigma * sqrt(T))


def exposure(gamma, contracts, mult, F, signed=False):
    return (gamma if signed else abs(gamma)) * contracts * mult * F * F * .01


def option_gamma(o: Opt, F, t):
    """(gamma, méthode) ; None si aucun gamma fiable."""
    T = (o.expiry - t) / YEAR
    if o.style == "european" and o.iv:
        return black76_gamma(F, o.strike, T, o.iv, o.rate), "Black-76"
    if o.gamma is not None and o.gamma_unit == "per_point":
        return o.gamma, "fourni par la source"
    return None, "option américaine sans gamma fiable" if o.style != "european" else "volatilité et gamma documenté absents"


def as_of(ch: Chain, t: int) -> Chain:
    """Chaîne telle que connue à t : pour chaque série, le dernier relevé disponible. Les relevés postérieurs restent comptés à part."""
    best: dict[str, Opt] = {}
    later = [o for o in ch.options if (o.vol_at or 0) > t or (o.oi_at or 0) > t]
    skip = set(map(id, later))
    dup = []
    for o in ch.options:
        if id(o) in skip:
            continue
        k = best.get(o.option_id)
        if k is None:
            best[o.option_id] = o
        elif (o.vol_at or 0) > (k.vol_at or 0):
            best[o.option_id] = o                      # relevé plus récent de la même série
        elif (o.vol_at or 0) == (k.vol_at or 0):
            dup.append(o)                              # vrai doublon : même série, même instant
    return replace(ch, options=list(best.values()) + dup + later)


CATS = {"all": "Toutes", "dte0": "0DTE", "other": "Autres échéances"}


def _summary(rows, F, tick, signed):
    by: dict[float, dict] = {}
    for r in rows:
        b = by.setdefault(r["strike"], {"strike": r["strike"], "call": 0.0, "put": 0.0, "net": 0.0 if signed else None})
        b["call" if r["kind"] == "C" else "put"] += r["gross"]
        if signed:
            b["net"] += r["net"]
    strikes = [by[k] for k in sorted(by)]

    def wall(k):
        m = max((b[k] for b in strikes), default=0)
        return [] if m <= 0 else [{"strike": b["strike"], "gross": m, "points": round(b["strike"] - F, 4), "ticks": round((b["strike"] - F) / tick, 1), "pct": round(100 * (b["strike"] / F - 1), 3)} for b in strikes if abs(b[k] - m) <= 1e-9 * m]
    net = sum(r["net"] for r in rows) if signed and rows else None
    return {"strikes": strikes, "gross": sum(r["gross"] for r in rows), "net": net, "calls": sum(r["gross"] for r in rows if r["kind"] == "C"), "puts": sum(r["gross"] for r in rows if r["kind"] == "P"), "call_wall": wall("call"), "put_wall": wall("put"),
            "regime": None if net is None else "positif" if net > 0 else "négatif" if net < 0 else "nul", "n": len(rows)}


def compute(ch: Chain, t: int, F: float | None = None, flip_range=5.0, tick=None, levels=True) -> dict:
    """Expositions, murs, régime et Gamma Flip à l'instant t. N'utilise que ce qui était disponible à t."""
    F = F or ch.underlying
    tick = tick or SPECS[ch.inst].tick
    exc: dict[str, int] = {}
    rows, seen, oi_ok, oi_tot = [], set(), 0.0, 0.0
    bad = lambda why: exc.__setitem__(why, exc.get(why, 0) + 1)
    today = ny_date(t)
    if not F or not isfinite(F) or F <= 0:
        return {"ok": False, "reason": "prix du sous-jacent absent", "rows": [], "excluded": {}}
    c = as_of(ch, t)
    for o in c.options:
        if (o.oi_at or 0) > t or (o.vol_at or 0) > t:
            bad("publiée après l'instant étudié"); continue
        if o.option_id in seen:
            bad("doublon"); continue
        seen.add(o.option_id)
        if o.expiry <= t:
            bad("expirée"); continue
        if o.oi is None or not isfinite(o.oi) or o.oi < 0 or o.strike <= 0 or o.multiplier <= 0:
            bad("données invalides"); continue
        oi_tot += o.oi
        g, how = option_gamma(o, F, t)
        if g is None or not isfinite(g):
            bad(how); continue
        oi_ok += o.oi
        net = o.net if o.net is not None and (o.net_at is None or o.net_at <= t) else None
        rows.append({"id": o.option_id, "kind": o.kind, "strike": o.strike, "expiry": o.expiry, "dte0": ny_date(o.expiry) == today, "oi": o.oi, "gamma": g, "how": how, "net_qty": net,
                     "gross": exposure(g, o.oi, o.multiplier, F), "net": None if net is None else exposure(abs(g), net, o.multiplier, F, True)})
    if not rows:
        return {"ok": False, "reason": "aucune série exploitable" + (" (" + ", ".join(f"{k} : {n}" for k, n in exc.items()) + ")" if exc else ""), "rows": [], "excluded": exc}
    signed = all(r["net"] is not None for r in rows)
    cats = {"all": _summary(rows, F, tick, signed), "dte0": _summary([r for r in rows if r["dte0"]], F, tick, signed), "other": _summary([r for r in rows if not r["dte0"]], F, tick, signed)}
    A = cats["all"]
    heat: dict = {}
    for r in rows:
        heat[(r["strike"], r["expiry"])] = heat.get((r["strike"], r["expiry"]), 0) + r["gross"]
    known = [o for o in c.options if (o.oi_at or 0) <= t and (o.vol_at or 0) <= t]
    ages = {"under": ch.under_at, "vol": min((o.vol_at for o in known if o.vol_at), default=None), "oi": min((o.oi_at for o in known if o.oi_at), default=None), "net": min((o.net_at for o in known if o.net_at), default=None) if signed else None}
    uni = ch.oi_universe
    return {"ok": True, "F": F, "t": t, "levels_t": t, "cats": cats, "strikes": A["strikes"], "expiries": sorted({r["expiry"] for r in rows}), "heat": [{"strike": k[0], "expiry": k[1], "gross": v} for k, v in heat.items()], "gross": A["gross"], "net": A["net"], "signed": signed,
            "calls": A["calls"], "puts": A["puts"], "dte0": cats["dte0"]["gross"], "other": cats["other"]["gross"], "dte0_share": cats["dte0"]["gross"] / A["gross"] if A["gross"] else None, "call_wall": A["call_wall"], "put_wall": A["put_wall"], "regime": A["regime"],
            "flip": (flip(c, t, F, flip_range, tick) if signed else {"roots": [], "nearest": None, "reason": "signe des positions des teneurs de marché inconnu"}) if levels else None,
            "excluded": exc, "n": len(rows), "coverage_chain": 100 * oi_ok / oi_tot if oi_tot else None, "coverage": 100 * oi_ok / uni if uni else None,
            "oi_dates": sorted({o.oi_date for o in known if o.oi_date}), "ages_at": ages, "methods": sorted({r["how"] for r in rows}), "net_methods": sorted({o.net_method for o in known if o.net_method})}


def _net_curve(O, t, iv_scale=1.0):
    """Gamma net en USD pour 1 %, recalculé à chaque prix candidat (volatilité et temps tenus constants)."""
    K = np.array([o.strike for o in O]); S = np.array([o.iv for o in O]) * iv_scale; T = np.array([(o.expiry - t) / YEAR for o in O])
    r = np.array([o.rate or 0.0 for o in O]); w = np.array([o.net * o.multiplier for o in O]) * .01
    sq = S * np.sqrt(T)

    def f(x):
        x = np.asarray(x, float).reshape(-1, 1)
        d1 = (np.log(x / K) + .5 * sq * sq) / sq
        return (np.exp(-r * T) * np.exp(-.5 * d1 * d1) / np.sqrt(2 * np.pi) / (x * sq) * w * x * x).sum(1)
    return f


def flip(ch: Chain, t, F, rng_pct=5.0, tick=.25, n=240, sensitivity=True):
    """Changements de signe du gamma net entre F ± rng_pct %. Racines affinées à un tick près."""
    O = [o for o in {o.option_id: o for o in ch.options if (o.vol_at or 0) <= t and (o.oi_at or 0) <= t}.values() if o.expiry > t and o.net and o.oi is not None]
    if any(not (o.style == "european" and o.iv) for o in O):
        return {"roots": [], "nearest": None, "reason": "gammas non recalculables à chaque prix candidat"}
    if not O:
        return {"roots": [], "nearest": None, "reason": "aucune position nette exploitable"}
    lo, hi = F * (1 - rng_pct / 100), F * (1 + rng_pct / 100)

    def roots(scale):
        f = _net_curve(O, t, scale)
        xs = np.linspace(lo, hi, n + 1)
        ys = f(xs)
        R = []
        for i in np.flatnonzero(np.sign(ys[:-1]) * np.sign(ys[1:]) <= 0):
            a, b, ya = xs[i], xs[i + 1], ys[i]
            if ya == 0:
                R.append(a); continue
            if ys[i + 1] == 0:
                continue                                # compté comme borne basse de l'intervalle suivant
            while b - a > tick / 2:
                m = (a + b) / 2
                ym = f(m)[0]
                if ya * ym <= 0:
                    b = m
                else:
                    a, ya = m, ym
            R.append((a + b) / 2)
        return [round(round(r / tick) * tick, 6) for r in R], xs, ys
    R, xs, ys = roots(1.0)
    near = lambda L: min(L, key=lambda r: abs(r - F)) if L else None
    out = {"roots": R, "nearest": near(R), "reason": "" if R else f"aucun changement de signe entre {lo:.2f} et {hi:.2f}", "curve": [[round(float(x), 4), float(y)] for x, y in zip(xs[::4], ys[::4])]}
    if sensitivity:                                     # sensibilité à une erreur de 10 % sur toutes les volatilités
        out["sensitivity"] = {"vol_-10%": near(roots(.9)[0]), "vol_+10%": near(roots(1.1)[0])}
    return out


def sandbox(ch: Chain, t, F, flip_range, tick, call_share, put_share):
    """Hypothèse manuelle : part nette des positions ouvertes supposée détenue par les teneurs de marché, par type d'option.

    Le calcul porte sur une copie. Rien n'est conservé : ni l'analyse, ni les modèles, ni les niveaux affichés ne lisent ce résultat.
    """
    O = [replace(o, net=None if o.oi is None else (call_share if o.kind == "C" else put_share) * o.oi, net_method="hypothèse manuelle", net_at=None) for o in ch.options]
    s = compute(replace(ch, options=O), t, F, flip_range, tick)
    return {"ok": False, "reason": s["reason"]} if not s["ok"] else {"ok": True, "call_share": call_share, "put_share": put_share, "gross": s["gross"], **{k: s[k] for k in ("net", "regime", "flip", "F", "t")}, "used": False,
                                                                    "label": "HYPOTHÈSE MANUELLE", "note": "Reste dans ce bac à sable : aucun effet sur l'analyse, les probabilités ou le bot."}


def gex_features(snap, k, atr_points):
    """Variables candidates connues à t : net/brut, distances en ATR, part 0DTE, interaction avec la pression.

    Une donnée absente rend l'ensemble indisponible : elle ne vaut jamais zéro.
    """
    if not snap or not snap["ok"] or not snap["signed"] or not snap["gross"] or snap["flip"]["nearest"] is None or not snap["call_wall"] or not snap["put_wall"] or not atr_points:
        return None
    r = snap["net"] / snap["gross"]
    d = lambda x: (x - snap["F"]) / atr_points
    return [r, d(snap["flip"]["nearest"]), d(snap["call_wall"][0]["strike"]), d(snap["put_wall"][0]["strike"]), snap["dte0_share"], r * k["direction"]]


def assess(ch: Chain | None, t: int, cfg, snap: dict | None, model_ready: bool, model_reason: str) -> tuple[str, str]:
    """Statut (indisponible | informatif | intégré) et motif."""
    if ch is None:
        return "indisponible", "aucune chaîne d'options pour cet actif"
    if ch.received_at > t:
        return "indisponible", "chaîne reçue après l'instant étudié"
    if not snap or not snap["ok"]:
        return "indisponible", snap["reason"] if snap else "calcul impossible"
    why = []
    if ch.fictive:
        why.append("GEX FICTIF : ne valide aucune probabilité de marché")
    if not ch.matched:
        why.append(f"correspondance non vérifiée avec {ch.source_contract}")
    if ch.delayed:
        why.append("source retardée")
    a = snap["ages_at"]
    age = lambda k: None if a[k] is None else (t - a[k]) / SEC
    for k, lim, lab in (("under", cfg.gex_age_under, "sous-jacent"), ("vol", cfg.gex_age_vol, "volatilités ou gammas"), ("net", cfg.gex_age_net, "positions nettes")):
        x = age(k)
        if x is None:
            why.append(f"{lab} : horodatage absent" if k != "net" else "positions nettes signées absentes")
        elif x > lim:
            why.append(f"{lab} : âge {x:.0f} s pour {lim:g} s au plus")
    if snap["coverage"] is None:
        why.append("couverture non vérifiable (univers d'open interest absent)")
    elif snap["coverage"] < cfg.gex_coverage:
        why.append(f"couverture {snap['coverage']:.1f} % sous {cfg.gex_coverage:g} %")
    if not model_ready:
        why.append(model_reason)
    return ("informatif", " ; ".join(why)) if why else ("intégré", "modèle enrichi validé, données à jour")


def demo_chain(inst: str, F: float, t: int, day, seed="gex") -> Chain:
    """Chaîne d'options FICTIVE pour tester les calculs hors ligne."""
    from ..adapters.synthetic import rng
    from datetime import timedelta
    r = rng(seed, inst, day)
    step = {"MES": 25.0, "MNQ": 100.0, "MGC": 20.0}[inst]
    sp = SPECS[inst]
    base = round(F / step) * step
    opts = []
    for dd in (0, 1, 3, 10, 31):
        e = at(day + timedelta(dd), "16:00" if inst != "MGC" else "13:30")
        if e <= t:
            continue
        for i in range(-10, 11):
            K = base + i * step
            for kind in "CP":
                skew = .0025 * -i
                peak = 5.2 if (kind == "C" and i in (2, 4)) or (kind == "P" and i in (-2, -5)) else 1.0
                oi = int(peak * 900 * exp(-((i - (2 if kind == "C" else -2)) ** 2) / 22) * (0.5 + r.random()) / (1 + dd / 25)) + 5
                net = int(oi * (.42 if kind == "C" else -.50) * (.6 + .6 * r.random()))
                opts.append(Opt(f"{inst}-{dd}-{kind}-{K:g}", kind, K, e, sp.point_cents / 100, "european", oi, round(.15 + skew + .04 * (inst == "MNQ") + .02 * r.random(), 4), .04, net=net,
                                net_method="hypothèse fictive de démonstration", oi_date=str(day - timedelta(1)), oi_at=at(day, "07:00"), vol_at=t, net_at=at(day, "07:00")))
    return Chain(f"DEMO-{inst}", inst, f"{inst}-DEMO", opts, F, t, t, "Chaîne synthétique MACROFLOW", str(day - timedelta(1)), True, True, "", float(sum(o.oi for o in opts)))
