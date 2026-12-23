"""Assertions 01 à 10 : calculs financiers vérifiables à la main."""
import copy
from datetime import date
import pytest
from helpers import *
from macroflow.indicators import core as I
from macroflow.calendars.market import Window
from macroflow.risk.manager import unit_risk_cents, size
from macroflow.portfolio.trade import split_lots
from macroflow.engine.factory import run, scenario_engine


def test_01_vwap_variance_remise_a_zero():
    v, var = I.vwap_of([(100, 100), (101, 200), (102, 700)])
    assert v == pytest.approx(101.60) and var == pytest.approx(.44)
    w, s = I.vwap_stats(1000, 100 * 100 + 101 * 200 + 102 * 700, 100**2 * 100 + 101**2 * 200 + 102**2 * 700)
    assert w == pytest.approx(101.60) and s**2 == pytest.approx(.44, abs=1e-12)
    assert I.vwap_of([]) == (None, None) and I.vwap_stats(0, 0, 0) == (None, None)
    st = state()
    for d in (date(2026, 3, 16), date(2026, 3, 17)):
        w = CAL.window(d, st.cfg)
        st.open_session(w)
        assert st.cur.W == 0                                     # remise à zéro à l'ouverture
        st.trade(w.start, w.start, 400 + d.day, 10, 1)
        b = st.close_minute()
        assert b.vwap == 400 + d.day


def test_02_delta_couverture_et_blocage_strict():
    d, D, cov = I.delta_stats(70, 30, 20)
    assert (d, D) == (40, .40) and cov == pytest.approx(83.3333, abs=1e-3)
    assert I.delta_stats(0, 0, 5)[1] is None
    e = engine(("MES",))
    t = at(DEMO_DAY, "10:00")
    for m in range(4):
        for side, q in ((1, 70), (-1, 30), (0, 20)):
            trade(e, "MES", e.states["MES"].last, t + m * MIN + 1 * SEC, q, side)
    e.advance(t + 4 * MIN + SEC)
    quote(e, "MES", e.states["MES"].last, t + 4 * MIN + SEC + 1)
    g = {x["key"]: x for x in e.gates("MES")}
    assert not g["coverage"]["ok"] and g["coverage"]["value"] == pytest.approx(83.3) and e.states["MES"].cur.minutes[-1].d3 is None


def test_03_rvol_sans_futur():
    assert I.rvol(1800, [1200] * 10) == pytest.approx(1.5)
    assert I.rvol(1800, [1200] * 9) is None and I.rvol(5, [0] * 12) is None
    st = state()
    days = CAL.trading_days(date(2026, 3, 17), -13)
    for d in days[:-1]:
        w = CAL.window(d, st.cfg)
        st.open_session(w)
        q = 1200 if d != days[-2] else 1200
        st.trade(w.start + 5, w.start + 5, 400, q, 1)
        st.close_session()
    a = st.clone(); w = CAL.window(days[-1], st.cfg)
    a.open_session(w); a.trade(w.start + 5, w.start + 5, 400, 1800, 1)
    r1 = a.close_minute().rvol
    # le volume du lendemain n'entre dans aucune référence
    b = st.clone(); b.open_session(w); b.trade(w.start + 5, w.start + 5, 400, 1800, 1); x = b.close_minute(); b.close_session()
    w2 = CAL.window(date(2026, 3, 18), st.cfg); b.open_session(w2); b.trade(w2.start + 5, w2.start + 5, 400, 99999, 1); b.close_minute()
    assert r1 == x.rvol == pytest.approx(1.5)


def test_04_atr_wilder_et_gap():
    w = I.Wilder(14); w.value = 2.0
    assert w.push(3) == pytest.approx(29 / 14)
    assert I.true_range(105, 104, 100) == 5 and I.true_range(98, 96, 100) == 4 and I.true_range(10, 8, None) == 2
    s = I.Wilder(14)
    for i in range(13):
        assert s.push(2) is None
    assert s.push(2) == 2


def test_05_profil_egalite():
    L = I.profile_levels({100: 10, 101: 20, 102: 40, 103: 20, 104: 10}, 1, 70)
    assert (L["poc"], L["val"], L["vah"]) == (102, 101, 103)
    # rangée vide incluse, puis égalité de POC départagée par le VWAP
    assert I.profile_levels({100: 10, 104: 1}, 1, 95)["vah"] == 104
    assert I.profile_levels({100: 10, 102: 10, 101: 1}, 1, 50, vwap=101.9)["poc"] == 102
    assert I.profile_levels({100: 10, 102: 10}, 1, 50, vwap=101)["poc"] == 100


def test_06_footprint_empilement():
    rows = {99: [0, 20, 0], 100: [60, 30, 0], 101: [90, 40, 0], 102: [120, 0, 0]}
    B, _ = I.imbalances(rows, 1, 3, 10)
    assert B == [100, 101, 102] and I.stacks(B, 1, 3) == [(100, 102, 3)]
    rows[100][1] = 0                                              # dénominateur central nul
    B, _ = I.imbalances(rows, 1, 3, 10)
    assert B == [100, 102] and I.stacks(B, 1, 3) == []
    assert I.imbalances({99: [0, 1, 0], 100: [9, 0, 0]}, 1, 3, 10)[0] == []    # volume dominant insuffisant


@pytest.mark.parametrize("side", [1, -1])
def test_07_valeur_des_ticks(side):
    for r, usd in (("MES", 10), ("MNQ", 4), ("MGC", 8)):
        sp = SPECS[r]
        t = Trade("x", r, side, "A", "day", "", "", 0, 0, 0, 1, 0, sp.tick_cents)
        t.entry_qty, t.entry_sum, t.exit_qty, t.exit_sum = 1, 1000, 1, 1000 + 8 * side
        assert t.gross_cents() == usd * 100
        assert sp.point_cents == round(sp.tick_cents / sp.tick)


def test_08_risque_unitaire_et_quantite():
    u = unit_risk_cents(SPECS["MES"], 8, 2, 100)
    assert u == 1450
    assert size(4000, u, 4, 10**9, 300000) == 2 and size(1400, u, 4, 10**9, 300000) == 0
    assert size(10**6, u, 4, 10**9, 300000) == 4 and size(10**6, u, 4, 650000, 300000) == 2 and size(10**6, u, 4, 10**9, None) == 0


def test_09_repartition_des_lots():
    c = effective(default_doc(), "MES")
    lots = split_lots("hybrid", 4, c)
    assert [q for *_, q in lots] == [2, 1, 1]
    assert sum(r * q for _, r, q in lots) / 4 == pytest.approx(2.25)
    assert split_lots("hybrid", 1, c) == [("tp1", 1.0, 1)] and [q for *_, q in split_lots("hybrid", 3, c)] == [1, 1, 1]
    for n in range(1, 60):
        L = split_lots("hybrid", n, c)
        assert sum(q for *_, q in L) == n and all(q > 0 for *_, q in L)
    # à travers le moteur : 4 contrats, objectifs tous touchés, brut = 2,25 x risque de prix
    e = engine(("MES",), exit_mode="hybrid", isolated=True)
    e._continuation = lambda *a: True
    tr = enter(e, dist=8)
    R, t = tr.r_ticks, e.now
    for k in (1, 2, 5):
        t += SEC
        quote(e, "MES", tr.target(k), t); trade(e, "MES", tr.target(k) + 1, t + 10, 50)
    assert tr.open_qty == 0 and tr.gross_cents() == pytest.approx(2.25 * R * 4 * 125)


def test_10_miroir_barre_inachevee_et_stop_suiveur():
    res = []
    for side in (1, -1):
        e = engine(("MES",), exit_mode="day", isolated=True)
        tr = enter(e, side=side, dist=10)
        t = e.now + SEC
        x = tr.target(3)
        quote(e, "MES", x - (0 if side > 0 else 1), t); trade(e, "MES", x + side, t + 10, 50, side)
        assert not e.trades
        res.append(tr.gross_cents())
        o = next(o for o in e.broker.orders.values() if o.role == "entry")
        assert o.fills[0][0] > o.t_submit                          # aucune exécution avant l'ordre
    assert res[0] == res[1] > 0
    # aucun signal sur barre inachevée : chaque signal est daté d'une clôture de minute
    e, ev = scenario_engine("rebond"); e.command("start"); run(e, ev)
    assert e.signals and all(s.t % MIN == 0 for s in e.signals)
    # stop suiveur monotone
    e, ev = scenario_engine("demo", exit_mode="day"); e.command("start"); run(e, ev)
    by = {}
    for j in e.journal:
        if "Stop suiveur" in j["msg"] and "px" in j["data"]:
            by.setdefault(j["data"]["trade"], []).append(j["data"]["px"])
    side = {t.trade_id: t.side for t in e.closed}
    assert by and all(all(side[k] * (b - a) > 0 for a, b in zip(v, v[1:])) for k, v in by.items())
