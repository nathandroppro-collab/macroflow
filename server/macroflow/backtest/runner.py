"""Backtests déterministes. Une spécification = un dictionnaire sérialisable ; un seul moteur pour toutes les variantes."""
from __future__ import annotations
import time, copy
from datetime import timedelta, date
from ..config import effective, default_doc, common_doc, validate, digest, with_values
from ..instruments import ROOTS, SPECS
from ..timeutil import MIN, SEC, at
from ..engine.core import Engine
from ..engine import factory as F
from ..market_data.state import InstrumentState, TFS, whole
from ..macro_calendar.model import MacroBook
from ..adapters import synthetic as syn
from .metrics import summarize, breakdown, underwater

SKIP_REF = ("level", "c15", "d3", "rvol", "fp", "space")     # référence « VWAP + stop ATR »
WARM = 20


def spec(**kw) -> dict:
    s = {"label": "Test", "source": "synthetic", "seed": "demo", "sessions": 15, "doc": default_doc(), "exit_mode": None, "isolated": False, "skip": [], "roots": list(ROOTS), "from": None, "to": None, "warm": WARM, "record": False, "view": "observed"}
    s.update(kw)
    return s


def synth_days(s) -> list[date]:
    """Séances de test : les n séances fictives précédant la séance de démonstration."""
    days = F.CAL.trading_days(syn.DEMO_DAY - timedelta(1), -int(s["sessions"]))
    return [d for d in days if (not s["from"] or str(d) >= s["from"]) and (not s["to"] or str(d) <= s["to"])]


def drive(s, on_engine=None, progress=None):
    """Construit le moteur, rejoue les séances et renvoie (moteur, jours). Aucun état partagé entre variantes."""
    doc = validate(s["doc"])
    kw = dict(isolated=s["isolated"], exit_mode=s["exit_mode"], skip=s["skip"], record=s["record"], mode="backtest", run_id=s.get("run_id", "bt"), trading=s.get("trading", True))
    roots = [r for r in ROOTS if r in s["roots"]]
    if s["source"] == "synthetic":
        days = synth_days(s)
        if not days:
            raise ValueError("Aucune séance dans cette période")
        full = F.CAL.trading_days(syn.DEMO_DAY - timedelta(1), -int(s["sessions"]))
        # La suite de séances démarre toujours au même jour : une période plus courte lit exactement les mêmes données.
        alld = F.CAL.trading_days(full[0] - timedelta(1), -s["warm"]) + full
        w0 = alld[max(0, alld.index(days[0]) - s["warm"])]
        states, eng, wanted = None, None, set(days)
        for i, (d, tk) in enumerate(syn.history(s["seed"], alld, F.ref_window)):
            if d < w0:
                continue                                      # génération seule, hors préchauffage utile
            if d > days[-1]:
                break
            if d < days[0]:
                if states is None:
                    states = {r: InstrumentState(SPECS[r], effective(doc, r), F.demo_contract(r).contract_id) for r in roots}
                for r, st in states.items():
                    st.open_session(F.CAL.window(d, st.cfg))
                    syn.load_minutes(st, tk[r])
                    st.close_session()
                continue
            if eng is None:
                eng = Engine(doc, states, F.CAL, macro=MacroBook(shift_macro(syn.macro_messages(s["seed"], full), s)), **kw)
                eng.command("start")
                if on_engine:
                    on_engine(eng)
            L = [syn.to_events(tk[r], r, f"{d}:{r}:", seq0=(eng.seq[r] + 1) if eng.seq[r] is not None else 0) for r in roots]
            eng.trading = kw["trading"] and d in wanted       # séance hors sélection : préchauffage sans transaction
            for e in syn.merge(L):
                eng.process(e)
            eng.advance(max(F.CAL.window(d, eng.cfg[r]).end for r in roots) + 2 * MIN)
            if progress:
                progress((i + 1) / len(alld))
        eng.trading = kw["trading"]
    else:
        from ..adapters.files import Datasets
        ds = Datasets(F.VAR / "datasets")
        eng, days = dataset_run(ds, s["source"], doc, kw, s, roots, on_engine, progress)
    eng.finish()
    return eng, days


def shift_macro(msgs, s):
    """Retards à l'étude. Réception : le chiffre arrive plus tard, son heure officielle ne change pas. Publication : les deux glissent."""
    a, b = s.get("macro_delay_s") or 0, s.get("macro_late_s") or 0
    if not a and not b:
        return msgs
    late = lambda d: {**d, "official_at": d["official_at"] + b * SEC} if d.get("official_at") else d
    return [(m[0] + (a + b) * SEC, m[1], m[2], late(m[3])) if m[2] == "release" else m for m in msgs]


def warm_from_dataset(ds, dsid, root, contract, days, doc, cal, view="observed"):
    """Préchauffe un contrat avec ses propres séances passées. Aucune série ajustée entre échéances."""
    cfg = effective(doc, root)
    st = InstrumentState(SPECS[root], cfg, contract)
    est = int(cfg.quote_max_age * 1_000_000) if cfg.allow_estimated else None
    cap = ds.meta(dsid)["capabilities"][root]
    st.signed, st.estimated = cap["level"] == "A", cap["CVD"] == "estimé"      # sens connu mais non garanti par la source : décisions bloquées, sauf expérience déclarée
    for d in days:
        w = cal.window(d, cfg)
        if not w:
            continue
        tk = ds.ticks(dsid, root, contract, w.start, w.end, view, est) if "trades" in ds.meta(dsid)["files"] else None
        rows = [] if tk is not None and len(tk.tt) else ds.bars(dsid, root, contract, w.start, w.end)
        if (tk is None or not len(tk.tt)) and not rows:
            continue
        st.open_session(w)
        for h in ds.holes(dsid, root, contract, w.start, w.end):
            st.partial.update(range(max(w.start, h[2] // MIN * MIN), h[3] // MIN * MIN + 1, MIN))
        if tk is not None and len(tk.tt):
            syn.load_minutes(st, tk)
        for r in rows:
            st.bar_event(r["t"], r["o"], r["h"], r["l"], r["c"], r["v"])
        st.close_session()
    return st


def dataset_run(ds, dsid, doc, kw, s, roots, on_engine, progress):
    pl = ds.plan(dsid)
    cal, _ = ds.calendar(dsid)
    alld = pl["days"]
    sel = [d for d in alld if (not s["from"] or str(d) >= s["from"]) and (not s["to"] or str(d) <= s["to"])]
    eng, cur = None, {}
    roots = [r for r in roots if r in pl["contracts"]]
    if not sel or not roots:
        raise ValueError("Aucune séance exploitable dans cette période")
    macro = ds.meta(dsid).get("macro_messages") or []
    for i, d in enumerate(sel):
        act = {r: pl["contracts"][r][d] for r in roots if d in pl["contracts"][r]}
        past = [x for x in alld if x < d][-30:]
        for r, c in act.items():
            if cur.get(r) != c:                   # changement d'échéance à plat : historique propre à la nouvelle
                st = warm_from_dataset(ds, dsid, r, c, past, doc, cal, s["view"])
                if eng is None:
                    cur[r] = c
                    cur.setdefault("_st", {})[r] = st
                else:
                    st.cfg = eng.cfg[r]
                    eng.states[r] = st
                    eng.seen[r], eng.seq[r] = set(), None
                    cur[r] = c
        if eng is None:
            eng = Engine(doc, cur["_st"], cal, macro=MacroBook(shift_macro([tuple(m) for m in macro], s)), block_auto=pl["block"], macro_known=bool(macro) or bool(ds.meta(dsid).get("fictive")), **kw)
            eng.command("start")
            if on_engine:
                on_engine(eng)
        ws = [cal.window(d, eng.cfg[r]) for r in act]
        for e in ds.events(dsid, act, min(w.start for w in ws) - 60 * MIN, max(w.end for w in ws), s["view"]):
            eng.process(e)
        eng.advance(max(w.end for w in ws) + 2 * MIN)
        if progress:
            progress((i + 1) / len(sel))
    return eng, sel


def run_spec(s: dict, progress=None) -> dict:
    t0 = time.perf_counter()
    eng, days = drive(s, progress=progress)
    ses = sum(sum(x.w.slots for x in st.sessions if x.day in set(days)) for st in eng.states.values()) / max(1, len(eng.states))
    M = summarize(eng.closed, eng.equity_curve, eng.start_equity, ses)
    sig = eng.signals
    ref: dict = {}
    for x in sig:
        if x.status in ("refusé", "annulé", "expiré"):
            k = x.reason.split(" : ")[0]
            ref[k] = ref.get(k, 0) + 1
    fun: dict = {}
    for f in eng.strat.funnel.values():
        for k, v in f.items():
            fun[k] = fun.get(k, 0) + v
    ec = eng.equity_curve
    step = max(1, len(ec) // 1500)
    orders = [o for o in eng.broker.orders.values() if o.role == "entry"]
    mac = [{"id": e.event_id, "family": e.family, "title": e.title, "kind": e.kind, "surprise": e.surprise(), "scheduled": e.scheduled, "received": e.received_at, "windows": {r: e.window(c, "strict") for r, c in eng.cfg.items() if r in e.instruments}} for e in eng.macro.events.values() if any(e.level(c) != "low" for c in eng.cfg.values())]
    return {"label": s["label"], "days": [str(d) for d in days], "metrics": M, "breakdown": breakdown(eng.closed), "equity": ec[::step] + (ec[-1:] if ec else []), "underwater": underwater(ec, eng.start_equity), "start_equity": eng.start_equity,
            "signals": len(sig), "refusals": ref, "funnel": fun, "first_block": max((k for k in fun if k != "signal"), key=lambda k: fun[k], default=None), "fill_rate": 100 * sum(o.status == "exécuté" for o in orders) / len(orders) if orders else None,
            "trades": [t.to_dict() | {"conditions": []} for t in eng.closed], "incomplete": eng.incomplete, "costs_assumed": [r for r, c in eng.cfg.items() if not c.costs_confirmed], "fictive": s["source"] == "synthetic", "config": eng.version, "exit_mode": s["exit_mode"] or eng.cfg[next(iter(eng.cfg))].exit_mode,
            "isolated": s["isolated"], "events": eng.n_events, "seconds": round(time.perf_counter() - t0, 2), "issues": {k: v.issues for k, v in eng.states.items()}, "reconcile": eng.reconcile(), "macro_events": mac,
            "signal_list": [{"id": x.signal_id, "inst": x.inst, "side": x.side, "t": x.t, "status": x.status, "reason": x.reason} for x in sig]}


# --- Plans d'expérience ------------------------------------------------------------------------
def plan_exits(base):
    """Étude 1 : mêmes signaux et mêmes entrées, trois portefeuilles isolés. Étude 2 : portefeuille réel."""
    L = [dict(base, label=f"Étude isolée · {n}", exit_mode=m, isolated=True, run_id="iso") for m, n in (("scalping", "scalping"), ("day", "day trading"), ("hybrid", "hybride"))]
    return L + [dict(base, label=f"Portefeuille · {n}", exit_mode=m) for m, n in (("scalping", "scalping"), ("day", "day trading"), ("hybrid", "hybride"))]


def plan_macro(base):
    """Deux lectures : signaux isolés (mêmes entrées possibles), puis portefeuille dont les occasions changent après un refus."""
    M = lambda v, f=False: with_values(base["doc"], macro_filter=v, macro_flat_before=f)
    iso = [dict(base, label=n, doc=M(v), isolated=True, run_id="iso") for v, n in (("off", "Signaux isolés · sans filtre"), ("strict", "Signaux isolés · filtre strict"))]
    return iso + [dict(base, label=n, doc=M(v, f)) for v, f, n in (("off", False, "Portefeuille · sans filtre"), ("calendar", False, "Portefeuille · calendrier seul"), ("strict", False, "Portefeuille · filtre strict"), ("strict", True, "Portefeuille · strict + clôture préventive"))] + \
        [dict(base, label="Portefeuille · strict, réception retardée de 3 min", doc=M("strict"), macro_delay_s=180), dict(base, label="Portefeuille · strict, publication retardée de 2 min", doc=M("strict"), macro_late_s=120)]


def macro_report(res: list[dict]) -> dict:
    """Apport du filtre : ordres refusés, pertes évitées, gains manqués, par famille d'annonce, surprise et actif."""
    off, on = res[0], res[1]
    kept = {t["signal_id"] for t in on["trades"]}
    ev = off["macro_events"]
    out, groups = [], {}
    for t in off["trades"]:
        if t["signal_id"] in kept:
            continue
        # annonces dont la fenêtre stricte contient l'entrée ; plusieurs annonces proches sont signalées
        L = [e for e in ev if (w := e["windows"].get(t["inst"])) and w[0] <= t["t_open"] < (w[1] or 1 << 62)]
        fam = L[0]["family"] if L else "autre"
        s = L[0]["surprise"] if L else None
        sg = "N/D" if s is None else "positive" if s > 0 else "négative" if s < 0 else "nulle"
        out.append({"signal_id": t["signal_id"], "inst": t["inst"], "side": t["side"], "t": t["t_open"], "net": t["net"], "family": fam, "sign": sg, "concurrent": len(L) > 1})
        g = groups.setdefault((fam, sg, t["inst"], t["mode"]), {"family": fam, "sign": sg, "inst": t["inst"], "mode": t["mode"], "refused": 0, "avoided": 0, "missed": 0})
        g["refused"] += 1
        g["avoided" if t["net"] < 0 else "missed"] += t["net"]
    inside = [t for t in on["trades"] if any((w := e["windows"].get(t["inst"])) and t["t_open"] < w[0] < (t["t_close"] or 0) for e in ev)]
    return {"refused": len(out), "avoided": sum(x["net"] for x in out if x["net"] < 0), "missed": sum(x["net"] for x in out if x["net"] > 0), "net_effect": -sum(x["net"] for x in out), "groups": sorted(groups.values(), key=lambda g: -g["refused"]), "events": len(ev),
            "held": {"n": len(inside), "net": sum(t["net"] for t in inside)}, "slippage": [off["metrics"]["slippage"], on["metrics"]["slippage"]], "drawdown": [off["metrics"]["drawdown"]["cents"], on["metrics"]["drawdown"]["cents"]], "net": [off["metrics"]["net"], on["metrics"]["net"]], "weak": len(out) < 10, "trades": out}


def plan_intrabar(base):
    return [dict(base, label="Confirmation à la clôture (stratégie A)", doc=with_values(base["doc"], strategy_a=True, strategy_a_intra=False, strategy_b=False)), dict(base, label="Variante intrabougie", doc=with_values(base["doc"], strategy_a=False, strategy_a_intra=True, strategy_b=False))]


def plan_ablation(base):
    names = {"level": "Niveau de la veille", "c15": "Clôture 15 min", "d3": "Pression D3", "rvol": "RVOL", "fp": "Footprint", "space": "Espace disponible"}
    return [dict(base, label="Stratégie complète"), dict(base, label="Référence VWAP + stop ATR", skip=list(SKIP_REF))] + [dict(base, label=f"Sans {n}", skip=[k]) for k, n in names.items()]


def plan_stress(base):
    d = base["doc"]
    def scaled(k):
        x = copy.deepcopy(d)
        for key in ("fee_side_cents", "slippage"):
            x["global"][key] = int(x["global"][key] * k)
            for r in ROOTS:
                if key in x["overrides"][r]:
                    x["overrides"][r][key] = int(x["overrides"][r][key] * k)
        return x
    return [dict(base, label=f"Coûts x{k}", doc=scaled(k)) for k in (1, 2, 3)] + [dict(base, label=f"Délai {ms} ms", doc=with_values(d, latency_ms=ms)) for ms in (50, 150, 500)]


def plan_neighbors(base):
    d, out = base["doc"], [dict(base, label="Réglage courant")]
    for k, f in (("slope_min", .8), ("slope_min", 1.2), ("zone_tol_atr", .8), ("zone_tol_atr", 1.2), ("d3_min", .8), ("d3_min", 1.2), ("rvol_min", .95), ("rvol_min", 1.05)):
        x = copy.deepcopy(d)
        x["global"][k] = round(x["global"][k] * f, 4)
        for r in ROOTS:
            if k in x["overrides"][r]:
                x["overrides"][r][k] = round(x["overrides"][r][k] * f, 4)
        out.append(dict(base, label=f"{k} x{f:g}", doc=validate(x)))
    return out


def plan_personal(base):
    return [dict(base, label="Seuils par actif"), dict(base, label="Seuils communs (valeurs MES), mêmes coûts", doc=common_doc(base["doc"]))]


def split_dates(days):
    a, b = int(len(days) * .6), int(len(days) * .8)
    return days[:a], days[a:b], days[b:]


GRID = [dict(slope_min=a, rvol_min=b, fp_ratio=c) for a in (.08, .10, .14) for b in (1.0, 1.15) for c in (2.5, 3.0)]


def plan_optimize(base, days):
    """Recherche limitée (12 variantes) sur le seul bloc de développement. Le test final reste scellé."""
    dev, _, _ = split_dates(days)
    return [dict(base, label=" ".join(f"{k}={v:g}" for k, v in g.items()), grid=g, doc=with_values(base["doc"], **g), **{"from": str(dev[0]), "to": str(dev[-1])}) for g in GRID]


def walk_forward(days, train=60, test=20, step=20):
    """Fenêtres glissantes avant le test final scellé ; liste vide si la profondeur manque."""
    pool = days[: int(len(days) * .8)]
    return [(pool[i:i + train], pool[i + train:i + train + test]) for i in range(0, len(pool) - train - test + 1, step)]


WF_GRID = [dict(slope_min=a, fp_ratio=c) for a in (.08, .12) for c in (2.5, 3.0)]


def robust_score(r: dict) -> float:
    """R net moyen, réduit quand l'échantillon est petit : favorise la stabilité plutôt qu'un coup isolé."""
    return (r["metrics"]["mean_r"] or 0) * min(1, r["metrics"]["trades"] / 10)


PLANS = {"single": lambda b: [b], "intrabar": plan_intrabar, "exits": plan_exits, "macro": plan_macro, "ablation": plan_ablation, "stress": plan_stress, "neighbors": plan_neighbors, "personal": plan_personal}


# --- Exemples pour le modèle statistique -------------------------------------------------------
def collect_examples(s, horizon: int, progress=None, gex=False):
    """Un exemple par instant admissible à cadence fixe (= horizon), y compris sans trade.

    gex=True ajoute les variables d'options connues à l'instant t ; sans chaîne exploitable, l'exemple n'en reçoit aucune.
    """
    chains = _chains(s) if gex else None
    from ..analysis.scanner import components, H, span
    from ..analysis.scoring import band_ticks, outcome, SCEN
    from ..analysis.model import feature_vector
    rows: dict = {r: [] for r in ROOTS}
    wait: list = []

    def hook(eng, tm, fresh):
        for w in list(wait):
            if tm >= w["end"]:
                wait.remove(w)
                st = eng.states[w["r"]]
                ses = st.cur or st.sessions[-1]
                seg = [x for x in ses.minutes if w["t"] <= x.start < w["end"]]
                if len(seg) == (w["end"] - w["t"]) // MIN and whole(seg) and ses.contract_id == w["c"]:      # ni interruption, ni changement d'échéance
                    m = seg[-1]
                    rows[w["r"]].append({"t": w["t"], "end": w["end"], "day": str(ses.day), "x": w["x"], "g": w["g"], "y": SCEN.index(outcome(w["p0"], w["b"], m.c))})
        for r in fresh:
            st = eng.states[r]
            n = span(st.cfg, horizon)
            if not st.cur or (tm - st.cur.w.start) // MIN % n or tm + n * MIN > st.cur.w.end:
                continue
            k = components(st, horizon)
            x = feature_vector(k)
            if x:
                wait.append({"g": chains(r, st, tm, k) if chains else None, "r": r, "t": tm, "end": tm + n * MIN, "x": x, "p0": k["p0"], "b": band_ticks(st.cfg[H[horizon]["band"]], k["atr"]), "c": st.contract_id})
    drive(dict(s, trading=False), on_engine=lambda e: e.hooks.append(hook), progress=progress)
    return rows


def _chains(s):
    """Fonction (actif, état, t, composantes) -> variables GEX disponibles à t, ou None."""
    from ..gex.core import demo_chain, compute, gex_features
    if s["source"] == "synthetic":
        memo: dict = {}

        def get(r, st, t):                             # une chaîne fictive par séance, publiée avant l'ouverture
            k = (r, st.cur.day)
            if k not in memo:
                memo[k] = demo_chain(r, st.sessions[-1].minutes[-1].c * st.spec.tick, st.cur.w.start, st.cur.day)
            return memo[k]
    else:
        from ..adapters.files import Datasets
        G = Datasets(F.VAR / "datasets").gex_chains(s["source"])
        get = lambda r, st, t: G.get(r)

    def f(r, st, t, k):
        ch = get(r, st, t)
        if ch is None:
            return None
        F_ = k["p0"] * st.spec.tick if ch.matched else ch.underlying
        return gex_features(compute(ch, t, F_, st.cfg.gex_flip_range), k, k["atr"] * st.spec.tick)
    return f
