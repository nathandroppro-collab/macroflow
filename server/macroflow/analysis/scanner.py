"""« Analyser maintenant » : lecture des six indicateurs et calcul des scores par actif et horizon.

Travaille sur une photographie figée du moteur, n'utilise que des barres closes, n'émet aucun ordre.
"""
from __future__ import annotations
from ..timeutil import MIN, SEC, hm
from ..indicators import core as I
from .scoring import clip, scores, impulse, band_ticks, LAB
from ..strategies.rules import NIV, r2

H = {5: dict(atr=5, w="w5", band="band5_atr", fp=3, name="Scalping", key="horizon_scalp"), 30: dict(atr=15, w="w30", band="band30_atr", fp=15, name="Day trading", key="horizon_day")}
FR = {"haussier": 1, "baissier": -1}


def span(cfg, h: int) -> int:
    """Durée projetée en minutes. h (5 ou 30) désigne le profil de lecture, court ou long ; la durée se règle dans l'atelier."""
    return int(cfg[H[h]["key"]])


def title(cfg, h: int) -> str:
    return f"{H[h]['name']} · {span(cfg, h)} min"


def _sens(x, eps=1e-9, neutral="neutre"):
    return "indisponible" if x is None else "haussier" if x > eps else "baissier" if x < -eps else neutral


def fr(x, n=2):
    return "N/D" if x is None else f"{x:.{n}f}".replace(".", ",")


def pf(st, t):
    """Prix affichable depuis des ticks."""
    return None if t is None else round(t * st.spec.tick, max(2, st.spec.decimals))


def M(label, value, prev=None, unit="", t=None, rule="", param=None, note="", src=None):
    d = None if not isinstance(value, (int, float)) or not isinstance(prev, (int, float)) or isinstance(value, bool) else round(value - prev, 4)
    return {"label": label, "value": value, "prev": prev, "delta": d, "unit": unit, "time": t, "rule": rule, "param": param, "note": note, "source": src}


def components(st, h: int) -> dict:
    """V, P, C, F, activité, volatilité, critères de range. Toute entrée absente est listée, jamais mise à zéro."""
    c, z, s = st.cfg, H[h], st.cur
    out = {"missing": [], "V": None, "P": None, "C": None, "F": None, "flux": None, "act": None, "vol": None, "R": None, "p0": None, "atr": None, "levels": None}
    miss = out["missing"].append
    if s is None or not s.minutes:
        miss("aucune barre close dans la séance d'étude")
        return out
    m = s.minutes[-1]
    out["p0"] = m.c
    b5 = st.last_tf(5)
    S = out["S"] = b5.S if b5 else None
    # ATR de référence et médiane des 20 précédents
    bars = [b for b in st.bars[z["atr"]] if b.complete]
    A = out["atr"] = bars[-1].atr if bars else None
    if A is None:
        miss(f"ATR {z['atr']} min non initialisé")
    past = [b.atr for b in bars[-21:-1] if b.atr is not None]
    med = out["atr_med"] = I.median(past) if len(past) == 20 else None
    if med and A:
        out["vol_raw"] = A / med
        out["vol"] = clip(A / med, .5, 1.5)
    else:
        miss(f"médiane des 20 ATR {z['atr']} min précédents")
    # VWAP
    if m.vwap is None:
        miss("volume de séance nul")
    if S is None:
        miss("pente S : quatre barres 5 min closes nécessaires")
    if m.vwap is not None and A and S is not None:
        out["v_dist"], out["v_slope"] = clip((m.c - m.vwap) / A), clip(S / c.slope_min)
        out["V"] = .5 * out["v_dist"] + .5 * out["v_slope"]
    if s.approx:
        miss("transactions signées absentes : VWAP et profil approchés, CVD et Footprint indisponibles")
    # Profil
    if h == 5:
        L = st._levels(st.dev_px(2)) if len(s.minutes) > 2 else None
        cl = [x.c for x in s.minutes[-2:]]
        src = "séance en formation, figée avant les deux dernières minutes"
    else:
        L = st.prev_levels
        f = [b for b in st.bars[5] if b.ses == s.day and b.complete][-2:]
        cl = [x.c for x in f]
        src = "séance précédente terminée"
    out["levels"], out["levels_src"] = L, src
    if L is None or len(cl) < 2:
        miss("Volume Profile de référence" if L is None else "deux clôtures de maintien")
    else:
        up, dn = all(x > L["vah"] for x in cl), all(x < L["val"] for x in cl)
        out["P"] = 1.0 if up else -1.0 if dn else .5 * clip((m.c - L["poc_mid"]) / max(L["vah"] - L["val"], 1))
        W = s.minutes[-2:] if h == 5 else f
        hi, lo, end = max(x.h for x in W), min(x.l for x in W), cl[-1]
        out["hold"] = "au-dessus de la VAH" if up else "sous la VAL" if dn else "aucun maintien hors zone"
        out["reject"] = "de la VAH" if hi > L["vah"] >= end else "de la VAL" if lo < L["val"] <= end else "aucun"
    # Flux
    if h == 5:
        d = m.d3
        if d is None:
            miss("D3 : couverture du delta insuffisante ou moins de 3 minutes closes")
    else:
        blk = [I.d_window(s.minutes[len(s.minutes) - 3 * (i + 1): len(s.minutes) - 3 * i], c.coverage_min) for i in range(5)] if len(s.minutes) >= 15 else [None]
        out["blocks"] = blk
        d = None if any(x is None for x in blk) else sum(blk) / 5
        if d is None:
            miss("CVD lissé : cinq blocs de 3 minutes couverts à " + fr(c.coverage_min, 0) + " %")
    out["d"] = d
    if d is not None:
        out["C"] = clip(d / c.d3_min)
    fp = [x.fp_event for x in s.minutes[-z["fp"]:]]
    if len(fp) < z["fp"] or any(x is None for x in fp):
        miss(f"Footprint : {z['fp']} minutes closes et classées nécessaires")
    else:
        out["F"], out["fp_events"] = sum(fp) / len(fp), fp
    if out["C"] is not None and out["F"] is not None:
        out["flux"] = (out["C"] + out["F"]) / 2
    # Activité
    rv, thr = (m.rvol, c.rvol_min) if h == 5 else (m.rvol_cum, c.rvol_cum_min)
    out["rvol"] = rv
    if rv is None:
        hole = s.minutes[s.hole] if s.hole is not None else None
        n = sum(x is not None for x in (st.ref_v if h == 5 else st.ref_c)[m.slot]) if m.slot < len(st.ref_v) else 0
        miss("RVOL : messages manquants dans la dernière minute" if h == 5 and m.partial else f"RVOL cumulé : séance incomplète depuis {hm(hole.start)}, messages manquants" if h == 30 and hole else f"RVOL : {n} séances comparables sur 10 minimum")
    else:
        out["act"] = clip(rv / thr, .5, 1.5)
    if out["missing"]:
        return out
    w = [c[f"{z['w']}_{k}"] for k in "vpf"]
    out["weights"] = w
    out["contrib"] = [w[0] * out["V"], w[1] * out["P"], w[2] * out["flux"]]
    out["direction"] = sum(out["contrib"])
    out["impulsion"] = impulse(out["direction"], out["act"])
    R = [abs(S) <= c.slope_flat, L["val"] <= m.c <= L["vah"], abs(out["C"]) <= c.range_flow and abs(out["F"]) <= c.range_flow, out["act"] <= 1 and out["vol"] <= 1]
    out["R_parts"] = [int(x) for x in R]
    out["R"] = sum(R) / 4
    out["scores"] = scores(out["impulsion"], out["R"])
    return out


def _cards(st, h, k, now) -> list[dict]:
    """Fiches des six indicateurs."""
    c, s, sp = st.cfg, st.cur, st.spec
    z = H[h]
    P = lambda t: pf(st, t)
    ms = s.minutes if s else []
    m, pm = (ms[-1] if ms else None), (ms[-2] if len(ms) > 1 else None)
    out = []

    def card(key, name, state, obs, role, contrib, ok, metrics, calc):
        out.append({"key": key, "name": name, "state": state if ok else "indisponible", "observation": obs, "role": role, "contribution": r2(contrib, 4), "available": bool(ok), "metrics": metrics, "calc": calc})
    if m is None:
        for key, name in (("vwap", "VWAP"), ("profile", "Volume Profile"), ("cvd", "CVD"), ("footprint", "Footprint"), ("rvol", "RVOL"), ("atr", "ATR")):
            card(key, name, "", "Aucune barre close.", "", None, False, [], "")
        return out
    w = k.get("weights", [c[f"{z['w']}_{x}"] for x in "vpf"])
    ct = k.get("contrib", [None] * 3)
    te = m.end
    b5s = [b for b in st.bars[5] if b.ses == s.day and b.complete]
    b5, pb5 = (b5s[-1] if b5s else None), (b5s[-2] if len(b5s) > 1 else None)
    # 1 VWAP
    z1 = (m.c - m.vwap) / m.sigma if m.vwap is not None and m.sigma else None
    S = k.get("S")
    dist = m.c - m.vwap if m.vwap is not None else None
    wk, wks = st.week_vwap()
    mt = [M("VWAP de séance", P(m.vwap), P(pm.vwap) if pm else None, sp.unit, te, "somme(prix x quantité) / somme(quantité)", note="Approché par HLC3" if s.approx else ""),
          M("Pente S", r2(S, 3), r2(pb5.S, 3) if pb5 else None, "ATR 5 min / 3 barres", b5.end if b5 else None, f"tendance si |S| >= {fr(c.slope_min)} ; plate si |S| <= {fr(c.slope_flat)}", "slope_min"),
          M("Distance au VWAP", P(dist), P(pm.c - pm.vwap) if pm and pm.vwap else None, "points", te), M("Distance", r2(dist, 1), r2(pm.c - pm.vwap, 1) if pm and pm.vwap else None, "ticks", te),
          M("Distance", r2(100 * dist / m.vwap, 3) if dist is not None else None, r2(100 * (pm.c - pm.vwap) / pm.vwap, 3) if pm and pm.vwap else None, "%", te),
          M("z-score", r2(z1), r2((pm.c - pm.vwap) / pm.sigma) if pm and pm.sigma else None, "sigma", te, "Une extension n'annonce aucun retournement mécanique."),
          M("Sigma", P(m.sigma), P(pm.sigma) if pm else None, "points", te, "écart-type pondéré autour du VWAP"),
          M("Volume cumulé", m.W, pm.W if pm else None, "contrats", te), M("VWAP hebdomadaire", P(wk), P(st.week_vwap(pm)[0]) if pm else None, sp.unit, te)]
    for i, q in enumerate((c.band_1, c.band_2, c.band_3), 1):
        if m.sigma is not None and m.vwap is not None:
            mt.append(M(f"Bande ±{fr(q, 1)}", f"{fr(P(m.vwap - q * m.sigma))} / {fr(P(m.vwap + q * m.sigma))}", None, "", te, param=f"band_{i}"))
    for i in (1, 2):
        a = st.anchor_time(i)
        mt.append(M(f"VWAP ancré {i}", P(st.anchored(a)[0]) if a else "désactivé", P(st.anchored(a, 1)[0]) if a else None, sp.unit if a else "", a, param=f"anchor_{i}"))
    cr = [x for a, x in zip(ms[-31:], ms[-30:]) if a.vwap and x.vwap and (a.c - a.vwap) * (x.c - x.vwap) < 0]
    mt.append(M("Franchissements du VWAP (30 min)", len(cr), None, "", cr[-1].end if cr else None, note="dernier à " + hm(cr[-1].end) if cr else ""))
    vz = k["V"]
    st_v = "latéral" if S is not None and abs(S) <= c.slope_flat and abs(k.get("v_dist") or 0) < .25 else _sens(vz, .1)
    card("vwap", "VWAP", st_v, f"Prix {'au-dessus' if (dist or 0) > 0 else 'au-dessous'} du VWAP de {fr(abs(P(dist)) if dist is not None else None)} point(s), pente {fr(S, 3)}" + (", extension marquée" if z1 and abs(z1) > 2 else ""),
         f"Tendance, poids {fr(w[0])}", ct[0], vz is not None, mt, f"V = 0,5 x clip(distance / ATR{z['atr']}) + 0,5 x clip(S / {fr(c.slope_min)}) = {fr(vz, 3)}")
    # 2 Profil
    L, D, pv = k.get("levels"), (st._levels(s.px) if s.px else None), st.prev_levels
    pos = None if not L else "au-dessus de la zone de valeur" if m.c > L["vah"] else "sous la zone de valeur" if m.c < L["val"] else "dans la zone de valeur"
    mt = [M("Profil de référence", k.get("levels_src", "N/D"))]
    ago = lambda n: st._levels(st.dev_px(n)) if len(ms) > n else None
    old, old5 = st.past_levels()
    for nm, x, y, tt in (("Référence", L, ago(3) if h == 5 else old, te), ("Veille", pv, old, st.sessions[-1].w.end if st.sessions else None), ("En formation", D, ago(1), te), (f"Composite {c.composite_sessions} séances", st.comp_levels, old5, st.sessions[-1].w.end if st.sessions else None)):
        if x:
            y = y or {}
            mt += [M(f"{nm} · POC", P(x["poc_mid"]), P(y.get("poc_mid")), sp.unit, tt, note=f"rangée {fr(P(x['poc']))} à {fr(P(x['poc_hi']))}"), M(f"{nm} · VAH", P(x["vah"]), P(y.get("vah")), sp.unit, tt), M(f"{nm} · VAL", P(x["val"]), P(y.get("val")), sp.unit, tt)]
    mt += [M("Zone de valeur", c.value_area_pct, None, "% du volume", None, param="value_area_pct"), M("Taille des rangées", c.profile_row_ticks, None, "ticks", None, param="profile_row_ticks")]
    nz = None
    if L:
        nk, nd = min(((q, L[q] - m.c) for q in ("poc_mid", "vah", "val")), key=lambda x: abs(x[1]))
        nz = {"poc_mid": "POC", "vah": "VAH", "val": "VAL"}[nk]
        mt += [M("Niveau le plus proche", f"{nz} à {fr(P(nd))} point(s)", None, "", te), M("Maintien", k.get("hold", "N/D"), None, "", te, "deux clôtures strictement au-delà de la borne"), M("Rejet", k.get("reject", "N/D"), None, "", te, "borne franchie pendant la barre, clôture revenue dans la zone")]
    if c.nodes_enabled:
        hv, lv = I.nodes(s.px, c.profile_row_ticks)
        mt += [M("HVN", ", ".join(fr(P(x)) for x in hv) or "aucun", param="nodes_enabled"), M("LVN", ", ".join(fr(P(x)) for x in lv) or "aucun", param="nodes_enabled")]
    else:
        mt.append(M("HVN / LVN", "désactivés", param="nodes_enabled"))
    card("profile", "Volume Profile", "latéral" if pos == "dans la zone de valeur" and abs(k["P"] or 0) < .5 else _sens(k["P"], .05), f"Prix {pos or 'N/D'}, {nz or 'niveau'} le plus proche", f"Position, poids {fr(w[1])}", ct[1], k["P"] is not None, mt,
         f"P = ±1 après deux clôtures hors zone, sinon 0,5 x clip((p0 - POC) / largeur) = {fr(k['P'], 3)}")
    # 3 CVD
    dv = st.divergences() if not s.approx else []
    mt = [M("CVD de séance", m.cvd, pm.cvd if pm else None, "contrats", te, f"ancré à {hm(s.w.start)} New York"), M("Delta de la minute", m.delta, pm.delta if pm else None, "contrats", te, "achats agressifs - ventes agressives"),
          M("Delta relatif D", r2(m.D, 3), r2(pm.D, 3) if pm else None, "ratio", te), M("D3", r2(m.d3, 3), r2(pm.d3, 3) if pm else None, "ratio", te, f"pression si |D3| >= {fr(c.d3_min)}", "d3_min"),
          M("Achats agressifs", m.buy, pm.buy if pm else None, "contrats", te), M("Ventes agressives", m.sell, pm.sell if pm else None, "contrats", te), M("Agresseur inconnu", m.unk, pm.unk if pm else None, "contrats", te),
          M("Couverture", r2(m.cov, 1), r2(pm.cov, 1) if pm else None, "%", te, f"minimum {fr(c.coverage_min, 0)} %", "coverage_min")]
    if h == 30:
        mt.append(M("Moyenne des 5 derniers D3", r2(k.get("d"), 3), None, "ratio", te, "blocs de 3 minutes non chevauchants"))
    mt.append(M("Dernière divergence", f"{dv[-1]['sens']}, confirmée à {hm(dv[-1]['confirmed_at'])}" if dv else "aucune", None, "", dv[-1]["confirmed_at"] if dv else None, "Annotation seulement", "divergence_enabled"))
    lat = lambda x: "latéral" if x is not None and abs(x) <= c.range_flow else _sens(x)
    card("cvd", "CVD", lat(k["C"]), "Delta indisponible" if m.delta is None else f"Pression {'acheteuse' if (k.get('d') or 0) > 0 else 'vendeuse'} de {fr(k.get('d'), 3)} pour un seuil de {fr(c.d3_min)}",
         f"Flux, moitié du poids {fr(w[2])}", None if k["C"] is None or not ct[2] and ct[2] != 0 else w[2] * k["C"] / 2, k["C"] is not None, mt, f"C = clip({fr(k.get('d'), 3)} / {fr(c.d3_min)}) = {fr(k['C'], 3)}")
    # 4 Footprint
    win = ms[-z["fp"]:]
    kk = c.fp_row_ticks
    nb, ns = sum(len(x.stk_b) for x in win), sum(len(x.stk_s) for x in win)
    w0 = ms[-z["fp"] - 1:-1]
    nb0, ns0 = (sum(len(getattr(x, q)) for x in w0) if w0 else None for q in ("stk_b", "stk_s"))
    rows = I.fp_rows(m.px, kk) if m.buy is not None else {}
    poc = max(rows, key=lambda r: (sum(rows[r]), -r)) if rows else None
    exc = sum(1 for r, v in rows.items() if not (rows.get(r - kk) and rows[r - kk][1]))
    lst = [f"{hm(x.start)} {'achat' if q is x.stk_b else 'vente'} {a[2]} rangées {fr(P(a[0]))}-{fr(P(a[1]))}" for x in win for q in (x.stk_b, x.stk_s) for a in q][-4:]
    mt = [M("Rangée", kk, None, "ticks", None, param="fp_row_ticks"), M("Ratio diagonal", c.fp_ratio, None, "x", None, "achats[p] / ventes[p-1]", "fp_ratio"), M("Volume dominant minimal", c.fp_min_dominant, None, "contrats", None, param="fp_min_dominant"),
          M("Rangées consécutives exigées", c.fp_stack, None, "rangées", None, param="fp_stack"), M(f"Empilements acheteurs ({z['fp']} min)", nb, nb0, "", te), M(f"Empilements vendeurs ({z['fp']} min)", ns, ns0, "", te),
          M("Détail", " ; ".join(lst) or "aucun empilement"), M("POC de barre", P(poc), None, sp.unit, te), M("Rangées exclues (dénominateur nul ou bord)", exc, None, "rangées", te),
          M("Absorptions possibles", " ; ".join(f"{hm(x.start)} {'achat' if x.ab_cand > 0 else 'vente'}" for x in win if x.ab_cand) or "aucune", None, "", None, "Une absorption non confirmée ne compte pas.", "absorption_delta"),
          M("Absorptions confirmées", " ; ".join(f"{hm(x.start)} {'achat' if x.ab_conf > 0 else 'vente'}" for x in win if x.ab_conf) or "aucune", None, "", None, "clôture suivante au-delà de la barre d'absorption"),
          M("Épuisement possible", " ; ".join(f"{hm(x.start)} {'acheteurs au sommet' if x.ex_hi else 'vendeurs au creux'}" for x in win if x.ex_hi or x.ex_lo) or "aucun", None, "", None, "Information facultative, aucun effet sur le score.", "exhaust_pct")]
    contra = k["F"] is not None and any(x > 0 for x in k["fp_events"]) and any(x < 0 for x in k["fp_events"])
    card("footprint", "Footprint", "contradictoire" if contra else lat(k["F"]), "Transactions signées requises" if k["F"] is None else f"{nb} empilement(s) acheteur(s), {ns} vendeur(s) sur {z['fp']} min",
         f"Flux, moitié du poids {fr(w[2])}", None if k["F"] is None or ct[2] is None else w[2] * k["F"] / 2, k["F"] is not None, mt, f"F = moyenne des événements par minute = {fr(k['F'], 3)}")
    # 5 RVOL
    thr = c.rvol_min if h == 5 else c.rvol_cum_min
    ref = st.ref_v[m.slot] if m.slot < len(st.ref_v) else []
    rf = [x for x in ref if x is not None]
    mt = [M("RVOL de la barre", r2(m.rvol), r2(pm.rvol) if pm else None, "x", te, f"seuil {fr(c.rvol_min)}", "rvol_min"), M("RVOL cumulé", r2(m.rvol_cum), r2(pm.rvol_cum) if pm else None, "x", te, f"seuil {fr(c.rvol_cum_min)}", "rvol_cum_min"),
          M("Volume du créneau", m.v, pm.v if pm else None, "contrats", te), M("Moyenne de référence", r2(sum(rf) / len(rf), 1) if rf else None, None, "contrats", te, f"créneau {hm(m.start)} - {hm(te)} New York"),
          M("Séances de référence", len(rf), None, "séances", None, "minimum 10", "rvol_sessions", note=f"{len(ref) - len(rf)} écartée(s), créneau incomplet" if len(ref) > len(rf) else ""), M("Dates", f"{st.ref_days[0]} au {st.ref_days[-1]}" if st.ref_days else "N/D"), M("Séance écourtée", "oui" if s.w.early else "non")]
    act = k["act"]
    card("rvol", "RVOL", "neutre", f"Activité {'supérieure' if (act or 0) > 1 else 'inférieure ou égale'} au seuil ({fr(k.get('rvol'))} x pour {fr(thr)})", "Module l'intensité, jamais le sens", None, act is not None, mt, f"ACTIVITÉ = clip({fr(k.get('rvol'))} / {fr(thr)} ; 0,5 ; 1,5) = {fr(act, 3)}")
    # 6 ATR
    mt = []
    for tf in (1, 5, 15, 60):
        v = st.atr1_list[-1] if tf == 1 and st.atr1_list else st.atr[tf].value
        L1 = [b.atr for b in st.bars[tf] if b.complete][-2:] if tf > 1 else st.atr1_list[-2:]
        mt.append(M(f"ATR {tf} min", P(v), P(L1[0]) if len(L1) > 1 else None, "points", te if tf == 1 else (st.bars[tf][-1].end if st.bars[tf] else None), f"Wilder {c.atr_period}", "atr_period",
                    note="" if v is None else f"{fr(v, 1)} ticks · {fr(v * sp.tick_cents / 100)} USD/contrat · {fr(100 * v / m.c, 3)} %"))
    mt += [M("Dernier True Range 5 min", P(b5.tr) if b5 else None, P(pb5.tr) if pb5 else None, "points", b5.end if b5 else None), M(f"Médiane des 20 ATR {z['atr']} min", P(k.get("atr_med")), None, "points", te),
           M("Amplitude relative", r2(k.get("vol_raw")), None, "x", te, "ATR de référence / médiane"), M("Demi-bande de range", P(band_ticks(c[z["band"]], k["atr"])) if k["atr"] else None, None, "points", te, f"max(2 ticks ; {fr(c[z['band']])} x ATR {z['atr']} min)", z["band"])]
    card("atr", "ATR", "neutre", f"Amplitude {'supérieure' if (k.get('vol_raw') or 0) > 1 else 'inférieure'} à la médiane récente", "Fixe la bande et le critère de range, jamais le sens", None, k["vol"] is not None, mt, f"VOLATILITÉ = clip({fr(k.get('vol_raw'), 3)} ; 0,5 ; 1,5) = {fr(k['vol'], 3)}")
    src = f"{st.contract_id}, {'bougies OHLCV' if s.approx else 'transactions estimées' if st.estimated else 'transactions signées'}"
    for x in out:
        x["source"], x["time"] = src, te
    return out


def _arguments(st, k, cards):
    """Arguments issus des mesures, triés par contribution absolue."""
    A = []
    c = st.cfg
    if k["V"] is not None:
        A.append((k["contrib"][0], f"Le prix se situe {'au-dessus' if k['v_dist'] > 0 else 'au-dessous'} du VWAP et la pente S vaut {fr(k['S'], 3)}"))
        A.append((k["contrib"][1], {"au-dessus de la VAH": "Deux clôtures se maintiennent au-dessus de la VAH", "sous la VAL": "Deux clôtures se maintiennent sous la VAL"}.get(k["hold"], f"Le prix est {'au-dessus' if k['P'] > 0 else 'au-dessous'} du POC, sans sortie confirmée de la zone de valeur")))
        A.append((k["weights"][2] * k["C"] / 2, f"La pression {'acheteuse' if k['C'] > 0 else 'vendeuse'} du CVD atteint {fr(abs(k['d']) / c.d3_min, 1)} fois son seuil"))
        A.append((k["weights"][2] * k["F"] / 2, f"Le Footprint montre un déséquilibre {'acheteur' if k['F'] > 0 else 'vendeur'} sur {sum(1 for x in k['fp_events'] if x * k['F'] > 0)} minute(s)" if k["F"] else "Le Footprint ne montre aucun déséquilibre net"))
    return A


def analyse(st, h: int, now: int, *, gates=None, macro=None, live_quote=True) -> dict:
    """Résultat complet pour un actif et un horizon à l'instant figé `now`."""
    c, z, sp = st.cfg, H[h], st.spec
    P = lambda t: pf(st, t)
    k = components(st, h)
    s = st.cur
    m = s.minutes[-1] if s and s.minutes else None
    cards = _cards(st, h, k, now)
    navail = sum(x["available"] for x in cards)
    out = {"inst": sp.root, "contract": st.contract_id, "horizon": h, "minutes": span(c, h), "horizon_name": title(c, h), "spread": None if st.spread is None else int(st.spread), "spread_max": c.spread_max, "t_ref": now, "p0_time": m.end if m else None, "p0": P(m.c) if m else None, "p0_ticks": m.c if m else None,
           "last_price": P(st.last), "last_time": st.last_recv, "available": navail, "indicators": cards, "missing": k["missing"], "scores": None, "parts": None, "status": "nd", "band": None, "components": None,
           "undecided": False, "contradictory": False, "dominant": None, "gap_points": None, "arguments": [], "counter": None, "levels": [], "text": "", "end_time": None, "probabilities": None, "outcome": None}
    age = None if st.last_recv is None else round((now - max(st.last_recv, st.q_recv or 0)) / SEC, 1)
    cov = [x.cov for x in s.minutes[-15:] if x.cov is not None] if s else []
    pb = [f"{a} ({b})" for a, b in st.issues.items()]
    qual = "indisponible" if m is None else "insuffisante" if k["missing"] else "dégradée" if st.status != "ok" or (age is not None and age > c.feed_alert) or st.estimated else "bonne"
    out["quality"] = {"level": qual, "age_s": age, "feed": st.status, "coverage": r2(sum(cov) / len(cov), 1) if cov else None, "issues": pb, "reference_sessions": len(st.ref_days),
                      "aggressor": "N/D" if s is None or s.approx else "estimé" if st.estimated else "signé"}
    if m and k["atr"]:
        b = band_ticks(c[z["band"]], k["atr"])
        out["band"] = {"ticks": b, "points": P(b), "low": P(m.c - b), "high": P(m.c + b)}
        out["end_time"] = m.end + span(c, h) * MIN
    if macro:
        out["macro"] = macro
    if gates is not None:
        bad = [g for g in gates if not g["ok"]]
        out["permission"] = {"allowed": not bad, "reasons": [f"{g['label']} : {g['action'] or g['value']}" for g in bad]}
    lv = []
    if m:
        for nm, x in ((("VWAP", m.vwap),) + tuple((NIV[q], st.prev_levels[q]) for q in NIV if st.prev_levels) + (("Plus haut de séance", s.hi), ("Plus bas de séance", s.lo))):
            if x is not None:
                lv.append({"name": nm, "price": P(x), "dist": P(x - m.c), "ticks": r2(x - m.c, 1), "effect": "" })
        lv.sort(key=lambda x: abs(x["dist"]))
        out["levels"] = lv
    if m and out["end_time"] and out["end_time"] > s.w.end:
        out["status"], out["text"] = "hors_seance", "Horizon hors séance : la fenêtre projetée dépasse la fin de séance. La fiche reste descriptive."
        return out
    if k["missing"]:
        out["text"] = "Analyse incomplète : " + " ; ".join(k["missing"]) + f". {navail} indicateur(s) sur 6 restent lisibles."
        return out
    sc = k["scores"]
    out.update(status="ok", scores=sc["points"], parts=sc["parts"], raw=sc["raw"], dominant=sc["dominant"], second=sc["second"], gap_points=sc["gap_points"], tie=sc["tie"], undecided=sc["gap_part"] < c.undecided_gap,
               contradictory=k["V"] * k["flux"] < 0 and abs(k["V"]) >= .5 and abs(k["flux"]) >= .5)
    out["components"] = {q: k[q] for q in ("V", "P", "C", "F", "flux", "act", "vol", "direction", "impulsion", "R", "S", "d", "atr")} | {"R_parts": k["R_parts"], "weights": k["weights"], "contrib": k["contrib"], "v_dist": k["v_dist"], "v_slope": k["v_slope"]}
    A = _arguments(st, k, cards)
    rng = [t for ok, t in zip(k["R_parts"], ("la pente du VWAP est plate", "le prix reste dans la zone de valeur", "le flux est équilibré", "l'activité et la volatilité restent modérées")) if ok]
    sg = {"hausse": 1, "baisse": -1, "range": 0}[sc["dominant"]]
    if sg:
        fav = sorted([a for a in A if a[0] * sg > 1e-6], key=lambda a: -abs(a[0]))
        opp = sorted([a for a in A if a[0] * sg < -1e-6], key=lambda a: -abs(a[0]))
        out["arguments"] = [a[1] for a in fav[:2]]
        out["counter"] = opp[0][1] if opp else (rng[0][0].upper() + rng[0][1:] if rng else None)
    else:
        out["arguments"] = [x[0].upper() + x[1:] for x in rng[:2]]
        out["counter"] = max(A, key=lambda a: abs(a[0]))[1]
    up = [x for x in lv if x["dist"] > 0][:1]
    dn = [x for x in lv if x["dist"] < 0][:1]
    out["change_levels"] = [f"{x['name']} {fr(x['price'])}" for x in up + dn]
    T = ["Les signaux sont contradictoires : tendance et flux s'opposent nettement." if out["contradictory"] else
         f"Aucun scénario ne se détache ({LAB[sc['dominant']]} et {LAB[sc['second']]} à {sc['gap_points']} point(s) d'écart) : analyse indécise, ce qui ne signifie pas range." if out["undecided"] else
         f"{LAB[sc['dominant']]} en tête avec {sc['gap_points']} points d'avance."]
    T += [a + "." for a in out["arguments"]]
    if out["counter"]:
        T.append("Facteur contraire : " + out["counter"][0].lower() + out["counter"][1:] + ".")
    if out["change_levels"]:
        T.append("Un franchissement de " + " ou de ".join(out["change_levels"]) + " modifierait la lecture.")
    if macro:
        if macro.get("blocked"):
            T.append(f"Une annonce suspend les entrées ({macro['reason']})" + (f", reprise au plus tôt à {hm(macro['until'])} New York." if macro.get("until") else ", reprise après réception vérifiée."))
        elif macro.get("next") and macro["next"]["kind"] != "low" and macro["next"]["in_s"] < 3600:
            T.append(f"{macro['next']['title']} dans {macro['next']['in_s'] // 60} minutes.")
    out["text"] = " ".join(T)
    return out


def horizon_note(rows: list[dict]) -> str:
    """Phrase de comparaison des deux horizons d'un même actif, sans jamais les additionner."""
    d = {r["horizon"]: r for r in rows}
    if 5 not in d or 30 not in d or any(d[h]["status"] != "ok" for h in (5, 30)):
        return ""
    L = lambda r: "indécis" if r["undecided"] else LAB[r["dominant"]].lower()
    a, b = L(d[5]), L(d[30])
    n = d[30].get("minutes", 30)
    return f"{a[0].upper() + a[1:]} à court terme et sur {n} min" if a == b else f"{a[0].upper() + a[1:]} à court terme, {b} sur {n} min"
