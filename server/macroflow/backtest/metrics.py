"""Statistiques de performance. Un ratio sans dénominateur vaut N/D (None) avec son motif."""
from __future__ import annotations
import numpy as np
from ..timeutil import from_us, NY, MIN


def summarize(trades: list, equity: list, start_equity: int, session_minutes: int | None = None, seed=11) -> dict:
    n = len(trades)
    nets = [t.net_cents() for t in trades]
    win, los = [x for x in nets if x > 0], [x for x in nets if x < 0]
    R = [t.r_net for t in trades if t.r_net is not None]
    dd = drawdown([e for _, e in equity], [t for t, _ in equity], start_equity)
    streak = cur = 0
    for x in nets:
        cur = cur + 1 if x < 0 else 0
        streak = max(streak, cur)
    fees = sum(t.fees for t in trades)
    slip = sum(t.slip_ticks * t.tick_cents for t in trades)
    spr = sum(t.spread_ticks * t.tick_cents for t in trades)
    lots = sum(t.entry_qty for t in trades)
    days: dict = {}
    for t, x in zip(trades, nets):
        days.setdefault(str(from_us(t.t_open, NY).date()), []).append(x)
    ci = None
    if len(days) >= 5:
        r = np.random.default_rng(seed)
        S = np.array([sum(v) for v in days.values()], np.int64); N = np.array([len(v) for v in days.values()], np.int64)
        ix = r.integers(0, len(S), (1000, len(S)))
        m = S[ix].sum(1) / N[ix].sum(1)
        ci = [float(np.quantile(m, .025)), float(np.quantile(m, .975))]
    top = sorted((sum(v) for v in days.values()), reverse=True)[:3]
    tot = sum(nets)
    why = {}
    if not los:
        why["profit_factor"] = "aucune perte"
    if not n:
        why["win_rate"] = "aucun trade"
    med = lambda a: float(np.median(a)) if a else None
    return {"trades": n, "entries": sum(len(t.entries) for t in trades), "partial_exits": sum(max(0, len(t.exits) - 1) for t in trades), "contracts": lots, "net": tot, "gross": sum(t.gross_cents() for t in trades),
            "win_rate": 100 * len(win) / n if n else None, "avg_win": sum(win) / len(win) if win else None, "avg_loss": sum(los) / len(los) if los else None, "median_r": med(R), "mean_r": sum(R) / len(R) if R else None,
            "expectancy": tot / n if n else None, "expectancy_ci": ci, "profit_factor": sum(win) / -sum(los) if los else None, "drawdown": dd, "worst_streak": streak, "fees": fees, "slippage": slip, "spread": spr,
            "avg_cost": (fees + slip + spr) / n if n else None, "exposure_min": sum((t.t_close - t.t_open) / MIN for t in trades if t.t_close), "exposure_pct": 100 * sum((t.t_close - t.t_open) / MIN for t in trades if t.t_close) / session_minutes if session_minutes else None,
            "mae": med([t.mae for t in trades]), "mfe": med([t.mfe for t in trades]), "r_list": [round(x, 3) for x in R], "splittable_pct": 100 * sum(t.entry_qty > 1 for t in trades) / n if n else None,
            "concentration": 100 * sum(x for x in top if x > 0) / tot if tot > 0 and len(days) > 3 else None, "days": len(days), "why_nd": why,
            "cost_note": "Le spread et le glissement sont déjà dans les prix d'exécution ; seuls les frais s'y ajoutent."}


def drawdown(eq, ts, start):
    pk, pt, mx, mxp, dur, md = start, ts[0] if ts else 0, 0, 0.0, 0, 0
    for e, t in zip(eq, ts):
        if e >= pk:
            pk, pt = e, t
        elif pk - e > mx:
            mx, mxp = pk - e, 100 * (pk - e) / pk
        if e < pk:
            md = max(md, t - pt)
    return {"cents": mx, "pct": mxp, "duration_min": md // MIN}


def underwater(eq: list, start: int, n: int = 700) -> list:
    """Courbe de drawdown [(instant, écart au plus haut)], réduite pour l'affichage sans perdre le creux de chaque tranche."""
    pk, L = start, []
    for t, e in eq:
        pk = max(pk, e)
        L.append((t, e - pk))
    k = max(1, len(L) // n)
    return [min(L[i:i + k], key=lambda x: (x[1], -x[0])) for i in range(0, len(L), k)]


def group(trades, key):
    out: dict = {}
    for t in trades:
        out.setdefault(key(t), []).append(t)
    return {str(k): {"trades": len(v), "net": sum(t.net_cents() for t in v), "win_rate": 100 * sum(t.net_cents() > 0 for t in v) / len(v), "mean_r": sum((t.r_net or 0) for t in v) / len(v)} for k, v in sorted(out.items(), key=lambda x: str(x[0]))}


def breakdown(trades):
    hours: dict = {}
    for t in trades:
        x = hours.setdefault(from_us(t.t_open, NY).strftime("%Hh"), {}).setdefault(t.inst, {"trades": 0, "net": 0})
        x["trades"] += 1
        x["net"] += t.net_cents()
    return {"hour_inst": dict(sorted(hours.items())), "inst": group(trades, lambda t: t.inst), "side": group(trades, lambda t: "achat" if t.side > 0 else "vente"), "hour": group(trades, lambda t: from_us(t.t_open, NY).strftime("%Hh")),
            "strategy": group(trades, lambda t: t.strategy), "mode": group(trades, lambda t: t.mode), "exit": group(trades, lambda t: t.exit_reason)}
