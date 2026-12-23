"""Étude descriptive des réactions autour d'une annonce. Aucune causalité déduite."""
from __future__ import annotations
from bisect import bisect_right, bisect_left
from ..timeutil import SEC, MIN

HORIZONS = (1, 5, 30, 60, 300, 900, 3600)


def reaction(st, t0: int | None, now: int, max_age_s=2.0) -> dict:
    """t0 : publication vérifiée ou première réception. Référence = dernier milieu valide strictement avant t0."""
    P = st.spec.tick
    if t0 is None:
        return {"available": False, "reason": "heure de publication non vérifiée"}
    if t0 > now:
        return {"available": False, "reason": "en attente de la publication"}
    ql = st.qlog
    if not ql:
        return {"available": False, "reason": "aucune cotation : une réaction à la seconde ne se déduit pas de bougies à la minute", "points": [{"s": h, "status": "N/D"} for h in HORIZONS]}
    ts = [q[0] for q in ql]
    i = bisect_left(ts, t0) - 1
    if i < 0 or t0 - ts[i] > max_age_s * SEC:
        return {"available": False, "reason": "pas de cotation valide juste avant l'annonce"}
    ref = (ql[i][1] + ql[i][2]) / 2
    tl = st.tlog
    tt = [x[0] for x in tl]
    pts = []
    for h in HORIZONS:
        e = t0 + h * SEC
        if e > now:
            pts.append({"s": h, "status": "en attente"}); continue
        j = bisect_right(ts, e) - 1
        if e - ts[j] > max_age_s * SEC:
            pts.append({"s": h, "status": "N/D"}); continue
        mid = (ql[j][1] + ql[j][2]) / 2
        a, b = bisect_left(tt, t0), bisect_right(tt, e)
        seg = tl[a:b]
        hi = max([x[1] for x in seg] + [ref]); lo = min([x[1] for x in seg] + [ref])
        pts.append({"s": h, "status": "ok", "ticks": round(mid - ref, 1), "points": round((mid - ref) * P, 4), "pct": round(100 * (mid / ref - 1), 4), "max_spread": max(q[2] - q[1] for q in ql[i:j + 1]), "up": round(hi - ref, 1), "down": round(ref - lo, 1),
                    "volume": sum(x[2] for x in seg), "delta": sum(x[2] * x[3] for x in seg)})
    lo, hi = t0 - 10 * MIN, min(now, t0 + 60 * MIN)
    a, b = bisect_left(ts, lo), bisect_right(ts, hi)
    step = max(1, (b - a) // 700)
    path = [[round((ts[k] - t0) / SEC, 1), round((ql[k][1] + ql[k][2]) / 2 - ref, 1), round(100 * (ql[k][1] + ql[k][2]) / 2 / ref, 5)] for k in range(a, b, step)]
    return {"available": True, "ref": round(ref * P, 4), "ref_time": ts[i], "t0": t0, "points": pts, "path": path}
