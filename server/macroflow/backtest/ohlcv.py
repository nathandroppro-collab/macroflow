"""Variante OHLCV simplifiée, identifiée comme telle : aucun flux d'ordres, exécution à la barre suivante.

Si stop et objectif se trouvent dans la même barre, le scénario défavorable est retenu et le trade
est marqué ambigu, comme un stop touché dans la barre même de l'entrée. Peu représentatif du scalping.
"""
from __future__ import annotations
from ..risk.manager import unit_risk_cents


def resolve_bar(side: int, stop: int, target: int, o: int, h: int, l: int):
    """(prix de sortie, motif, ambigu) ou None. Une ouverture au-delà du stop dégrade le prix."""
    if side * (o - stop) <= 0:
        return o, "stop franchi à l'ouverture", False
    hs = l <= stop if side > 0 else h >= stop
    ht = h > target if side > 0 else l < target
    if hs:
        return stop, "stop", ht
    if ht:
        return target, "objectif", False
    return None


def simulate(bars_by_day: list[list[dict]], spec, cfg, tp_r=1.0, max_bars=8) -> dict:
    """Retour au VWAP approché, sans CVD ni Footprint. bars : {t,o,h,l,c,v} en ticks."""
    out, amb = [], 0
    for bars in bars_by_day:
        W = PV = 0.0
        vw, pos, order = [], None, None
        for i, b in enumerate(bars):
            if order and not pos:                              # première exécution possible à la barre suivante
                s, trig, stop, exp = order
                if s * ((b["h"] if s > 0 else b["l"]) - trig) >= 0:
                    px = max(trig, b["o"]) if s > 0 else min(trig, b["o"])
                    px += s * cfg.slippage
                    if s * (px - stop) > 0:
                        pos = dict(s=s, px=px, stop=stop, tp=px + s * round(tp_r * abs(px - stop)), i=i)
                    order = None
                elif i >= exp:
                    order = None
            if pos and i > pos["i"] or pos and pos["i"] == i:
                r = resolve_bar(pos["s"], pos["stop"], pos["tp"], b["o"] if i > pos["i"] else pos["px"], b["h"], b["l"])
                if r is None and (i - pos["i"] >= max_bars or i == len(bars) - 1):
                    r = (b["c"], "durée ou fin de séance", False)
                if r and i == pos["i"] and r[1] == "stop":
                    r = (r[0], r[1], True)                     # stop touché dans la barre d'entrée : avant ou après l'exécution, nul ne le sait
                if r:
                    px = r[0] - (pos["s"] * cfg.slippage if r[1] != "objectif" else 0)
                    amb += r[2]
                    out.append({"t": b["t"], "side": pos["s"], "gross": pos["s"] * (px - pos["px"]) * spec.tick_cents, "net": pos["s"] * (px - pos["px"]) * spec.tick_cents - 2 * cfg.fee_side_cents, "why": r[1], "ambiguous": r[2],
                                "risk": unit_risk_cents(spec, abs(pos["px"] - pos["stop"]), 2 * cfg.slippage, cfg.fee_side_cents)})
                    pos = None
            q = b["v"]
            W += q; PV += q * (b["h"] + b["l"] + b["c"]) / 3
            vw.append(PV / W if W else None)
            if pos or order or i < 20 or vw[-1] is None or vw[-16] is None:
                continue
            sl = vw[-1] - vw[-16]
            s = 1 if sl > 0 else -1
            p = bars[i - 1]
            if abs(sl) >= 2 and s * (p["c"] - vw[-2]) > 2 and b["l"] <= vw[-1] + 2 and b["h"] >= vw[-1] - 2 and s * (b["c"] - vw[-1]) > 0 and s * (b["c"] - b["o"]) > 0:
                trig = b["h"] + 1 if s > 0 else b["l"] - 1
                stop = (b["l"] - cfg.stop_margin) if s > 0 else (b["h"] + cfg.stop_margin)
                order = (s, trig, stop, i + 2)
    return {"engine": "OHLCV simplifié", "trades": out, "n": len(out), "ambiguous": amb, "net": sum(t["net"] for t in out), "warning": "Variante dégradée : ni delta, ni Footprint, ni ordre intra-barre. Ne se compare pas au moteur transactionnel."}
