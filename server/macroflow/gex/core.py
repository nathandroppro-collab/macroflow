"""Gamma Exposure facultatif. Convention : USD d'équivalent notionnel de couverture pour 1 % du sous-jacent.

brut par série = |gamma| x open interest x multiplicateur x F² x 0,01 (concentration, sans direction)
net estimé     = même formule avec la position nette signée des teneurs de marché, jamais déduite de call/put.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from math import exp, log, sqrt, pi, isfinite, ceil
from ..timeutil import SEC, ny_date, at, iso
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


def compute(ch: Chain, t: int, F: float | None = None, flip_range=5.0, tick=None) -> dict:
    """Expositions, murs, régime et Gamma Flip à l'instant t. N'utilise que ce qui était disponible à t."""
    F = F or ch.underlying
    tick = tick or SPECS[ch.inst].tick
    exc: dict[str, int] = {}
    rows, seen, oi_ok, oi_tot = [], set(), 0.0, 0.0
    bad = lambda why: exc.__setitem__(why, exc.get(why, 0) + 1)
    today = ny_date(t)
    if not F or not isfinite(F) or F <= 0:
        return {"ok": False, "reason": "prix du sous-jacent absent", "rows": [], "excluded": {}}
    for o in ch.options:
        if o.option_id in seen:
            bad("doublon"); continue
        seen.add(o.option_id)
        if o.expiry <= t:
            bad("expirée"); continue
        if o.oi_at is not None and o.oi_at > t or o.vol_at is not None and o.vol_at > t:
            bad("publiée après l'instant étudié"); continue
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
        return {"ok": False, "reason": "aucune série exploitable", "rows": [], "excluded": exc}
    signed = all(r["net"] is not None for r in rows)
    S = lambda f, k="gross": sum(r[k] for r in rows if f(r))
    by: dict[float, dict] = {}
    for r in rows:
        b = by.setdefault(r["strike"], {"strike": r["strike"], "call": 0.0, "put": 0.0, "net": 0.0 if signed else None, "dte0": 0.0})
        b["call" if r["kind"] == "C" else "put"] += r["gross"]
        if signed:
            b["net"] += r["net"]
        if r["dte0"]:
            b["dte0"] += r["gross"]
    strikes = [by[k] for k in sorted(by)]

    def wall(k):
        m = max((b[k] for b in strikes), default=0)
        return [] if m <= 0 else [{"strike": b["strike"], "gross": m, "points": round(b["strike"] - F, 4), "ticks": round((b["strike"] - F) / tick, 1), "pct": round(100 * (b["strike"] / F - 1), 3)} for b in strikes if abs(b[k] - m) <= 1e-9 * m]
    gross = S(lambda r: 1)
    net = S(lambda r: 1, "net") if signed else None
    exps = sorted({r["expiry"] for r in rows})
    heat = {}
    for r in rows:
        heat[(r["strike"], r["expiry"])] = heat.get((r["strike"], r["expiry"]), 0) + r["gross"]
    uni = ch.oi_universe
    ages = {"under": ch.under_at, "vol": min((o.vol_at for o in ch.options if o.vol_at), default=None), "oi": min((o.oi_at for o in ch.options if o.oi_at), default=None), "net": min((o.net_at for o in ch.options if o.net_at), default=None) if signed else None}
    return {"ok": True, "F": F, "t": t, "strikes": strikes, "expiries": exps, "heat": [{"strike": k[0], "expiry": k[1], "gross": v} for k, v in heat.items()], "gross": gross, "net": net, "signed": signed,
            "calls": S(lambda r: r["kind"] == "C"), "puts": S(lambda r: r["kind"] == "P"), "dte0": S(lambda r: r["dte0"]), "other": S(lambda r: not r["dte0"]), "dte0_share": S(lambda r: r["dte0"]) / gross if gross else None,
            "call_wall": wall("call"), "put_wall": wall("put"), "regime": None if net is None else "positif" if net > 0 else "négatif" if net < 0 else "nul",
            "flip": flip(ch, t, F, flip_range, tick) if signed else {"roots": [], "nearest": None, "reason": "signe des positions des teneurs de marché inconnu"},
            "excluded": exc, "n": len(rows), "coverage_chain": 100 * oi_ok / oi_tot if oi_tot else None, "coverage": 100 * oi_ok / uni if uni else None,
            "oi_dates": sorted({o.oi_date for o in ch.options if o.oi_date}), "ages_at": ages, "methods": sorted({r["how"] for r in rows}), "net_methods": sorted({o.net_method for o in ch.options if o.net_method})}


def flip(ch: Chain, t, F, rng_pct=5.0, tick=.25, n=240):
    """Changements de signe du gamma net, recalculé à chaque prix candidat (volatilité et temps constants)."""
    O = [o for o in {o.option_id: o for o in ch.options}.values() if o.expiry > t and o.net and o.oi is not None]
    if any(not (o.style == "european" and o.iv) for o in O):
        return {"roots": [], "nearest": None, "reason": "gammas non recalculables à chaque prix candidat"}
    if not O:
        return {"roots": [], "nearest": None, "reason": "aucune position nette exploitable"}
    f = lambda x: sum(exposure(black76_gamma(x, o.strike, (o.expiry - t) / YEAR, o.iv, o.rate) or 0, o.net, o.multiplier, x, True) for o in O)
    lo, hi = F * (1 - rng_pct / 100), F * (1 + rng_pct / 100)
    xs = [lo + (hi - lo) * i / n for i in range(n + 1)]
    ys = [f(x) for x in xs]
    roots = []
    for a, b, ya, yb in zip(xs, xs[1:], ys, ys[1:]):
        if ya == 0:
            roots.append(a); continue
        if ya * yb < 0:
            while b - a > tick / 2:
                m = (a + b) / 2
                ym = f(m)
                if ya * ym <= 0:
                    b = m
                else:
                    a, ya = m, ym
            roots.append((a + b) / 2)
    roots = [round(round(r / tick) * tick, 6) for r in roots]
    return {"roots": roots, "nearest": min(roots, key=lambda r: abs(r - F)) if roots else None, "reason": "" if roots else f"aucun changement de signe entre {lo:.2f} et {hi:.2f}", "curve": [[round(x, 4), y] for x, y in zip(xs[::4], ys[::4])]}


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
