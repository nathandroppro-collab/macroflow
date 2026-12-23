"""Petit jeu de référence construit à la main."""
from macroflow.config import default_doc, effective, with_values
from macroflow.instruments import SPECS, demo_contract, ROOTS
from macroflow.calendars.market import MarketCalendar
from macroflow.market_data.state import InstrumentState
from macroflow.engine.core import Engine
from macroflow.engine import factory as F
from macroflow.adapters.synthetic import DEMO_DAY
from macroflow.timeutil import MIN, SEC, at
from macroflow.portfolio.trade import Trade
from macroflow.strategies.rules import Signal

CAL = MarketCalendar.demo()
_seq = [0]
T0 = at(DEMO_DAY, "10:00")


def state(root="MES", **kw):
    d = with_values(default_doc(), **kw) if kw else default_doc()
    return InstrumentState(SPECS[root], effective(d, root), demo_contract(root).contract_id)


def engine(roots=ROOTS, start=T0, doc=None, **kw):
    """Moteur préchauffé, placé à `start`, cotations fraîches, bot démarré."""
    doc = doc or default_doc()
    st = F.warm_states(doc, roots=roots)
    kw.setdefault("run_id", "test")
    e = Engine(doc, st, CAL, **kw)
    w0 = start - 30 * MIN
    for m in range(30):                          # demi-heure plate et entièrement signée
        for r in roots:
            trade(e, r, st[r].last, w0 + m * MIN + 5 * SEC, 40, 1); trade(e, r, st[r].last, w0 + m * MIN + 6 * SEC, 40, -1)
    e.advance(start + 200_000)
    for r in roots:
        quote(e, r, st[r].last, start + 200_500)
    e.command("start")
    return e


def quote(e, r, bid, t, sp=1, sz=50):
    e.process((t, 0, r, t, None, bid, sz, bid + sp, sz))


def trade(e, r, p, t, q=5, side=1):
    _seq[0] += 1
    e.process((t, 1, r, t, None, p, q, side, f"t{_seq[0]}"))


def signal(e, r="MES", side=1, dist=12, strat="A", t=None, trig=None):
    """Signal minimal conforme, soumis au vrai contrôle du risque."""
    st = e.states[r]
    trig = trig if trig is not None else st.last + 3 * side
    return Signal(f"{e.run_id}:{r}:{strat}:{side}:{t or e.now}", r, strat, side, t or e.now, (t or e.now) - MIN, float(st.last), 2, "vah", trig, trig - side * dist, trig - side * (dist - 1), dist, None, [])


def enter(e, r="MES", side=1, dist=12, **kw):
    """Place puis déclenche une entrée ; renvoie le trade."""
    s = signal(e, r, side, dist, **kw)
    e._arbitrate([s], e.now)
    assert s.status == "ordre en attente", s.reason
    t = e.now + 200_000
    quote(e, r, s.trigger - (0 if side > 0 else 1), t)
    trade(e, r, s.trigger, t + 1000, side=side)
    quote(e, r, s.trigger - (0 if side > 0 else 1), t + 200_000)
    return e.trades["T:" + s.signal_id]
