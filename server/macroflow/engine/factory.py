"""Préparation des états préchauffés et exécution de séances sur données fictives."""
from __future__ import annotations
import os, pickle, time
from datetime import timedelta
from pathlib import Path
from ..config import effective, digest, default_doc
from ..instruments import ROOTS, SPECS, demo_contract
from ..calendars.market import MarketCalendar
from ..market_data.state import InstrumentState
from ..macro_calendar.model import MacroBook
from ..adapters import synthetic as syn
from ..adapters.scenarios import SCENARIOS, build, macro_demo
from .core import Engine

VAR = Path(os.environ.get("MACROFLOW_VAR", Path(__file__).resolve().parents[3] / "var"))
CAL = MarketCalendar.demo()
IND = ("seance", "vwap", "profile", "cvd", "footprint", "rvol", "atr", "strategie")
CACHE = "v11"                                          # à changer si le générateur ou le format des états préchauffés change
_mem: dict = {}


_ref = {r: effective(default_doc(), r) for r in ROOTS}


def ref_window(root, day):
    """Fenêtre de génération des données fictives : toujours celle du profil initial."""
    return CAL.window(day, _ref[root])


def synth_history(n=25, seed="demo", end_day=syn.DEMO_DAY, progress=None):
    """Transactions fictives des n séances précédant end_day. Mêmes données quels que soient les réglages."""
    key = ("hist", n, seed, end_day)
    if key not in _mem:
        days = CAL.trading_days(end_day - timedelta(1), -n)
        out = []
        for i, (d, tk) in enumerate(syn.history(seed, days, ref_window)):
            out.append((d, {r: x.trades_only() for r, x in tk.items()}))
            if progress:
                progress((i + 1) / n)
        _mem[key] = out
    return _mem[key]


def _keep(f, x):
    """Écriture d'un seul tenant : un arrêt brutal ne laisse jamais un cache à moitié écrit."""
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_bytes(pickle.dumps(x, protocol=5))
    tmp.replace(f)


def last_session():
    """Séance fictive qui précède la démo, départ de tous les scénarios. Relue sur disque, elle évite de regénérer 25 séances à chaque démarrage."""
    f = VAR / "cache" / f"veille-{CACHE}.pkl"
    if ("hist", 25, "demo", syn.DEMO_DAY) not in _mem and f.exists():
        try:
            return pickle.loads(f.read_bytes())               # cache local produit par ce programme
        except Exception:
            f.unlink()
    x = synth_history()[-1][1]
    if not f.exists():
        _keep(f, x)
    return x


def warm_key(doc, n, seed, end_day):
    return f"{digest(doc, IND)}-{n}-{seed}-{end_day}-{CACHE}"


def warm_status(doc, n=25, seed="demo", end_day=syn.DEMO_DAY):
    """« mémoire », « disque » ou « à calculer » : état du cache avant préparation."""
    k = warm_key(doc, n, seed, end_day)
    return "mémoire" if k in _mem else "disque" if (VAR / "cache" / f"warm-{k}.pkl").exists() else "à calculer"


def warm_states(doc, n=25, seed="demo", end_day=syn.DEMO_DAY, progress=None, roots=ROOTS) -> dict[str, InstrumentState]:
    """États à la veille de `end_day` après n séances fictives. Cache mémoire puis disque, clé = réglages + graine."""
    key = warm_key(doc, n, seed, end_day)
    if key not in _mem:
        f = VAR / "cache" / f"warm-{key}.pkl"
        if f.exists():
            try:
                _mem[key] = pickle.loads(f.read_bytes())      # cache local produit par ce programme
            except Exception:
                f.unlink()
        if key not in _mem:
            hist = synth_history(n, seed, end_day, (lambda p: progress(p * .4)) if progress else None)
            out = {r: InstrumentState(SPECS[r], effective(doc, r), demo_contract(r).contract_id) for r in ROOTS}
            for i, (d, tk) in enumerate(hist):
                for r, st in out.items():
                    st.open_session(CAL.window(d, st.cfg))
                    syn.load_minutes(st, tk[r])
                    st.close_session()
                if progress:
                    progress(.4 + .6 * (i + 1) / n)
            _mem[key] = out
            _keep(f, out)
            for old in sorted(f.parent.glob("warm-*.pkl"), key=lambda p: p.stat().st_mtime)[:-12]:
                old.unlink(missing_ok=True)
        for k in [k for k in _mem if isinstance(k, str)][:-6]:
            _mem.pop(k)
    return {r: _mem[key][r].clone(effective(doc, r)) for r in roots}


_ev: dict = {}


def scenario_events(key):
    if key not in _ev:
        if len(_ev) > 6:
            _ev.clear()
        _ev[key] = build(SCENARIOS[key], last_session(), ref_window)
    return _ev[key]


def scenario_engine(key="demo", doc=None, macro=True, late=0, **kw):
    doc = doc or default_doc()
    st = warm_states(doc)
    ev = scenario_events(key)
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
