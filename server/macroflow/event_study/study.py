"""Réactions historiques regroupées par famille d'annonce, signe de surprise, actif et horizon. Purement descriptif."""
from __future__ import annotations
from ..timeutil import MIN
from .reaction import reaction, HORIZONS

WEAK = 10        # en dessous, l'échantillon est signalé comme faible


def collect(spec, progress=None) -> list[dict]:
    """Rejoue l'historique sans trader et mesure chaque annonce à la publication vérifiée."""
    from ..backtest.runner import drive
    rows: list[dict] = []
    done: set = set()
    nses: dict = {}

    def hook(eng, tm, fresh):
        for i, st in eng.states.items():
            closed = st.cur is None
            for e in eng.macro.events.values():
                k = (e.event_id, i)
                if e.official_at is None or k in done or i not in e.instruments or not (tm >= e.official_at + 61 * MIN or closed and tm > e.official_at and st.qlog):
                    continue
                done.add(k)
                r = reaction(st, e.official_at, tm)
                if not r["available"]:
                    continue
                s = e.surprise()
                near = sum(1 for x in eng.macro.events.values() if x is not e and x.scheduled and abs(x.scheduled - e.scheduled) <= 60 * MIN)
                for p in r["points"]:
                    if p["status"] == "ok":
                        rows.append({"event": e.event_id, "family": e.family, "title": e.title, "sign": "N/D" if s is None else "positive" if s > 0 else "négative" if s < 0 else "nulle", "surprise": s, "inst": i, "h": p["s"], "ticks": p["ticks"], "pct": p["pct"], "spread": p["max_spread"], "delta": p["delta"], "concurrent": near})
            if closed and len(st.sessions) != nses.get(i):          # séance close : les cotations ne servent plus
                nses[i] = len(st.sessions)
                st.qlog, st.tlog = [], []

    def start(eng):
        for st in eng.states.values():
            st.log_ticks = True
        eng.hooks.append(hook)
    drive(dict(spec, trading=False), on_engine=start, progress=progress)
    return rows


def aggregate(rows: list[dict]) -> list[dict]:
    """Moyenne, médiane, part de hausses et dispersion. Le signe de la surprise ne dicte aucun sens de marché."""
    g: dict = {}
    for r in rows:
        g.setdefault((r["family"], r["title"], r["sign"], r["inst"], r["h"]), []).append(r)
    out = []
    for (f, t, s, i, h), L in g.items():
        v = sorted(x["ticks"] for x in L)
        n = len(v)
        out.append({"family": f, "title": t, "sign": s, "inst": i, "h": h, "n": n, "mean": round(sum(v) / n, 2), "median": v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2, "abs": round(sum(map(abs, v)) / n, 2), "up_pct": round(100 * sum(x > 0 for x in v) / n, 1),
                    "spread": max(x["spread"] for x in L), "concurrent": sum(x["concurrent"] > 0 for x in L), "weak": n < WEAK})
    return sorted(out, key=lambda x: (x["family"], x["sign"], x["inst"], x["h"]))


def run(spec, progress=None) -> dict:
    rows = collect(spec, progress)
    return {"events": len({r["event"] for r in rows}), "horizons": list(HORIZONS), "rows": aggregate(rows), "fictive": spec["source"] == "synthetic",
            "note": "Observation descriptive de périodes passées. Un échantillon de moins de 10 annonces est signalé comme faible, et une simultanéité ne prouve aucune cause."}
