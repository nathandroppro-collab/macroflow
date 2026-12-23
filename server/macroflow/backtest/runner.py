"""Backtests déterministes. Une spécification = un dictionnaire sérialisable ; un seul moteur pour toutes les variantes."""
from __future__ import annotations
import time, copy
from datetime import timedelta, date
from ..config import effective, default_doc, validate, digest, with_values
from ..instruments import ROOTS, SPECS
from ..timeutil import MIN, at
from ..engine.core import Engine
from ..engine import factory as F
from ..market_data.state import InstrumentState, TFS
from ..macro.model import MacroBook
from ..adapters import synthetic as syn
from .metrics import summarize, breakdown

SKIP_REF = ("level", "c15", "d3", "rvol", "fp", "space")     # référence « VWAP + stop ATR »
WARM = 12


def spec(**kw) -> dict:
    s = {"label": "Test", "source": "synthetic", "seed": "demo", "sessions": 15, "doc": default_doc(), "exit_mode": None, "isolated": False, "skip": [], "roots": list(ROOTS), "from": None, "to": None, "warm": WARM, "record": False}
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
        full = F.CAL.trading_days(syn.DEMO_DAY - timedelta(1), -int(s["sessions"]))
        states = F.warm_states(doc, s["warm"], s["seed"], full[0], roots=roots)
        eng = Engine(doc, states, F.CAL, macro=MacroBook(syn.macro_messages(s["seed"], full)), **kw)
        eng.command("start")
        if on_engine:
            on_engine(eng)
        for i, d in enumerate(full):
            L = []
            for r in roots:
                st = states[r]
                w = F.CAL.window(d, eng.cfg[r])
                p = syn.next_open(r, st.last, s["seed"], st.sessions[-1].day)
                L.append(syn.to_events(syn.session_ticks(r, w, s["seed"], p, st), r, f"{d}:{r}:", seq0=(eng.seq[r] + 1) if eng.seq[r] is not None else 0))
            if d not in days:                    # séance hors sélection : préchauffage sans transaction
                eng.trading = False
            for e in syn.merge(L):
                eng.process(e)
            eng.advance(max(F.CAL.window(d, eng.cfg[r]).end for r in roots) + 2 * MIN)
            eng.trading = kw["trading"]
            if progress:
                progress((i + 1) / len(full))
    else:
        from ..adapters.files import Datasets
        ds = Datasets(F.VAR / "datasets")
        eng, days = dataset_run(ds, s["source"], doc, kw, s, roots, on_engine, progress)
    eng.finish()
    return eng, days


def warm_from_dataset(ds, dsid, root, contract, days, doc, cal):
    """Préchauffe un contrat avec ses propres séances passées. Aucune série ajustée entre échéances."""
    cfg = effective(doc, root)
    st = InstrumentState(SPECS[root], cfg, contract)
    for d in days:
        w = cal.window(d, cfg)
        if not w:
            continue
        tk = ds.ticks(dsid, root, contract, w.start, w.end) if "trades" in ds.meta(dsid)["files"] else None
        rows = [] if tk is not None else ds.bars(dsid, root, contract, w.start, w.end)
        if (tk is None or not len(tk.tt)) and not rows:
            continue
        st.open_session(w)
        if tk is not None:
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
                st = warm_from_dataset(ds, dsid, r, c, past, doc, cal)
                if eng is None:
                    cur[r] = c
                    cur.setdefault("_st", {})[r] = st
                else:
                    st.cfg = eng.cfg[r]
                    eng.states[r] = st
                    eng.seen[r], eng.seq[r] = set(), None
                    cur[r] = c
        if eng is None:
            eng = Engine(doc, cur["_st"], cal, macro=MacroBook([tuple(m) for m in macro]), block_auto=pl["block"], **kw)
            eng.command("start")
            if on_engine:
                on_engine(eng)
        ws = [cal.window(d, eng.cfg[r]) for r in act]
        for e in ds.events(dsid, act, min(w.start for w in ws) - 60 * MIN, max(w.end for w in ws)):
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
    return {"label": s["label"], "days": [str(d) for d in days], "metrics": M, "breakdown": breakdown(eng.closed), "equity": ec[::step] + (ec[-1:] if ec else []), "start_equity": eng.start_equity,
            "signals": len(sig), "refusals": ref, "funnel": fun, "first_block": max((k for k in fun if k != "signal"), key=lambda k: fun[k], default=None), "fill_rate": 100 * sum(o.status == "exécuté" for o in orders) / len(orders) if orders else None,
            "trades": [t.to_dict() | {"conditions": []} for t in eng.closed], "incomplete": eng.incomplete, "fictive": s["source"] == "synthetic", "config": eng.version, "exit_mode": s["exit_mode"] or eng.cfg[next(iter(eng.cfg))].exit_mode,
            "isolated": s["isolated"], "events": eng.n_events, "seconds": round(time.perf_counter() - t0, 2), "issues": {k: v.issues for k, v in eng.states.items()}, "reconcile": eng.reconcile()}


# --- Plans d'expérience ------------------------------------------------------------------------
def plan_exits(base):
    """Étude 1 : mêmes signaux et mêmes entrées, trois portefeuilles isolés. Étude 2 : portefeuille réel."""
    L = [dict(base, label=f"Étude isolée · {n}", exit_mode=m, isolated=True, run_id="iso") for m, n in (("scalping", "scalping"), ("day", "day trading"), ("hybrid", "hybride"))]
    return L + [dict(base, label=f"Portefeuille · {n}", exit_mode=m) for m, n in (("scalping", "scalping"), ("day", "day trading"), ("hybrid", "hybride"))]


def plan_macro(base):
    return [dict(base, label=n, doc=with_values(base["doc"], macro_filter=v, macro_flat_before=f)) for v, f, n in
            (("off", False, "Sans filtre d'annonces"), ("calendar", False, "Calendrier seul"), ("strict", False, "Filtre strict (réception)"), ("strict", True, "Strict + clôture préventive"))]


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
    return [dict(base, label="Seuils par actif"), dict(base, label="Configuration commune (valeurs MES)", doc=default_doc(common=True))]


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


PLANS = {"single": lambda b: [b], "exits": plan_exits, "macro": plan_macro, "ablation": plan_ablation, "stress": plan_stress, "neighbors": plan_neighbors, "personal": plan_personal}


# --- Exemples pour le modèle statistique -------------------------------------------------------
def collect_examples(s, horizon: int, progress=None):
    """Un exemple par instant admissible à cadence fixe (= horizon), y compris sans trade."""
    from ..analysis.scanner import components, H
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
                m = next((x for x in reversed(ses.minutes) if x.end == w["end"]), None)
                if m and not m.empty and ses.contract_id == w["c"]:
                    rows[w["r"]].append({"t": w["t"], "end": w["end"], "day": str(ses.day), "x": w["x"], "y": SCEN.index(outcome(w["p0"], w["b"], m.c))})
        for r in fresh:
            st = eng.states[r]
            if not st.cur or (tm - st.cur.w.start) // MIN % horizon or tm + horizon * MIN > st.cur.w.end:
                continue
            k = components(st, horizon)
            x = feature_vector(k)
            if x:
                wait.append({"r": r, "t": tm, "end": tm + horizon * MIN, "x": x, "p0": k["p0"], "b": band_ticks(st.cfg[H[horizon]["band"]], k["atr"]), "c": st.contract_id})
    drive(dict(s, trading=False), on_engine=lambda e: e.hooks.append(hook), progress=progress)
    return rows
