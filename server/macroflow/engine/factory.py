"""Préparation des états préchauffés et exécution de séances sur données fictives."""
from __future__ import annotations
import os, pickle, time
from datetime import timedelta
from pathlib import Path
from ..config import effective, digest, default_doc
from ..instruments import ROOTS, SPECS, demo_contract
from ..calendars.market import MarketCalendar
from ..market_data.state import InstrumentState
from ..macro.model import MacroBook
from ..adapters import synthetic as syn
from ..adapters.scenarios import SCENARIOS, build, macro_demo
from .core import Engine

VAR = Path(os.environ.get("MACROFLOW_VAR", Path(__file__).resolve().parents[3] / "var"))
CAL = MarketCalendar.demo()
IND = ("seance", "vwap", "profile", "cvd", "footprint", "rvol", "atr", "strategie")
_mem: dict = {}


def warm_states(doc, n=25, seed="demo", end_day=syn.DEMO_DAY, progress=None, roots=ROOTS) -> dict[str, InstrumentState]:
    """États à la veille de `end_day` après n séances fictives. Cache mémoire puis disque, clé = paramètres + graine."""
    key = f"{digest(doc, IND)}-{n}-{seed}-{end_day}-v7"
    if key not in _mem:
        f = VAR / "cache" / f"warm-{key}.pkl"
        if f.exists():
            try:
                _mem[key] = pickle.loads(f.read_bytes())      # cache local produit par ce programme
            except Exception:
                f.unlink()
        if key not in _mem:
            out = {}
            days = CAL.trading_days(end_day - timedelta(1), -n)
            for i, r in enumerate(ROOTS):
                cfg = effective(doc, r)
                st = InstrumentState(SPECS[r], cfg, demo_contract(r).contract_id)
                p = syn.BASE[r][0]
                for j, d in enumerate(days):
                    w = CAL.window(d, cfg)
                    tk = syn.session_ticks(r, w, seed, p, st)
                    st.open_session(w)
                    syn.load_minutes(st, tk)
                    st.close_session()
                    p = syn.next_open(r, st.last, seed, d)
                    if progress:
                        progress((i * len(days) + j + 1) / (3 * len(days)))
                out[r] = st
            _mem[key] = out
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_bytes(pickle.dumps(out, protocol=5))
            tmp.replace(f)
    return {r: _mem[key][r].clone(effective(doc, r)) for r in roots}


_ev: dict = {}


def scenario_events(key, doc, states):
    k = (key, digest(doc, ("seance", "profile")))
    if k not in _ev:
        if len(_ev) > 6:
            _ev.clear()
        _ev[k] = build(SCENARIOS[key], states, CAL, {r: effective(doc, r) for r in ROOTS})
    return _ev[k]


def scenario_engine(key="demo", doc=None, macro=True, late=0, **kw):
    doc = doc or default_doc()
    st = warm_states(doc)
    ev = scenario_events(key, doc, st)
    msgs = macro_demo("10:30", late) if macro else []
    kw.setdefault("run_id", key)
    eng = Engine(doc, st, CAL, macro=MacroBook(msgs), **kw)
    return eng, ev


def run(eng, ev, until=None):
    for e in ev:
        if until is not None and e[0] > until:
            eng.advance(until)
            return eng
        eng.process(e)
    if ev and until is None:
        eng.advance(ev[-1][0] + 1)
    elif until is not None:
        eng.advance(until)
    return eng
