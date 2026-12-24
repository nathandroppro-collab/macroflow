"""Assertions 11 à 19 : causalité, reprise, risque partagé, import, déterminisme."""
import json
from datetime import date, timedelta
import pytest
from helpers import *
from macroflow.engine.factory import run, scenario_engine, SCENARIOS
from macroflow.instruments import Contract, select_contract
from macroflow.timeutil import hm, PARIS, NY
from macroflow.adapters import synthetic as syn


def sig(e, t):
    return [(j["t"], j["type"], j["inst"], j["msg"]) for j in e.journal if j["t"] <= t]


def test_11_causalite_frontieres_calendrier_echeances():
    t = at(DEMO_DAY, "10:25")
    a, ev = scenario_engine("demo"); a.command("start"); run(a, ev, t)
    b, _ = scenario_engine("demo"); b.command("start")
    fut = [e if e[0] <= t else (e[0], e[1], e[2], e[3], e[4], e[5] + 400, *e[6:]) for e in ev]
    run(b, fut)
    c, _ = scenario_engine("demo"); c.command("start"); run(c, [e for e in ev if e[0] <= t]); c.advance(t)
    assert sig(a, t) == sig(b, t) == sig(c, t) and len(sig(a, t)) > 8
    # bornes [début, fin[ : la transaction de 10:01:00.000 appartient à la minute suivante
    e = engine(("MES",)); s = e.states["MES"]; n = len(s.cur.minutes); p = s.last
    trade(e, "MES", p, T0 + MIN - 1, 7); trade(e, "MES", p + 9, T0 + MIN, 11); e.advance(T0 + 2 * MIN + SEC)
    assert s.cur.minutes[n].v == 7 and s.cur.minutes[n].h == p and s.cur.minutes[n + 1].v == 11
    for tf in (5, 15, 60):
        x = s.last_tf(tf)
        assert x is None or (x.end - s.cur.w.start) % (tf * MIN) == 0 and x.end <= e.now
    # jours fériés, clôture anticipée, semaines de décalage Europe / États-Unis
    cfg = effective(default_doc(), "MES")
    assert not CAL.is_open(date(2026, 1, 1)) and not CAL.is_open(date(2026, 4, 3)) and not CAL.is_open(date(2026, 11, 26))
    w = CAL.window(date(2026, 11, 27), cfg)
    assert w.early and hm(w.end) == "13:00" and hm(w.last_entry) == "12:40" and hm(w.flat) == "12:55"
    assert hm(at(date(2026, 3, 17), "09:30"), PARIS) == "14:30" and hm(at(date(2026, 4, 7), "09:30"), PARIS) == "15:30" and hm(at(date(2026, 10, 27), "09:30"), PARIS) == "14:30"
    # MGC : contrat livrable, passage forcé avant la première notification malgré le volume
    D = CAL.trading_days(date(2026, 3, 2), 60)
    j, m, x = (Contract(f"MGC{k}", "MGC", mo, lt, fn) for k, mo, lt, fn in (("J6", "2026-04", date(2026, 4, 28), date(2026, 3, 31)), ("M6", "2026-06", date(2026, 6, 26), date(2026, 5, 29)), ("Q6", "2026-08", date(2026, 8, 27), date(2026, 7, 31))))
    vol = {d: {"MGCJ6": 900, "MGCM6": 100} for d in D}
    r = select_contract(j, [j, m, x], date(2026, 3, 18), D, vol)
    assert r.contract is j
    r = select_contract(j, [j, m, x], date(2026, 3, 26), D, vol)
    assert r.contract is m and r.forced
    # deux séances de domination exigées, aucun retour en arrière, cas sans échéance
    v2 = {date(2026, 3, 9): {"MGCJ6": 5, "MGCM6": 1}, date(2026, 3, 10): {"MGCJ6": 1, "MGCM6": 5}}
    assert select_contract(j, [j, m], date(2026, 3, 11), D, v2).contract is j
    v2[date(2026, 3, 11)] = {"MGCJ6": 1, "MGCM6": 5}
    assert select_contract(j, [j, m], date(2026, 3, 12), D, v2).contract is m
    assert select_contract(m, [j, m], date(2026, 3, 13), D, {d: {"MGCJ6": 9, "MGCM6": 1} for d in D}).contract is m
    assert select_contract(j, [j], date(2026, 3, 30), D, vol).contract is None


def test_12_doublon_panne_partielle_arret_urgence():
    a, ev = scenario_engine("rebond"); a.command("start"); run(a, ev)
    b, _ = scenario_engine("rebond"); b.command("start"); run(b, [x for e in ev for x in ((e, e) if e[1] == 1 and e[4] % 7 == 0 else (e,))])
    assert b.states["MES"].issues["doublon"] > 100
    assert list(a.broker.orders) == list(b.broker.orders) and a.equity() == b.equity()
    # panne après exécution partielle
    e = engine(("MES",)); s = signal(e); e._arbitrate([s], e.now)
    t = e.now + 200_000
    quote(e, "MES", s.trigger, t, sz=1); trade(e, "MES", s.trigger, t + 10)
    quote(e, "MES", s.trigger, t + 200_000, sz=1)
    tr = next(iter(e.trades.values()))
    assert 0 < tr.entry_qty < s.qty
    snap = json.loads(json.dumps(e.snapshot()))
    n = Engine(default_doc(), F.warm_states(default_doc(), roots=("MES",)), CAL, run_id="test")
    assert n.restore(snap) == []
    t2 = n.trades[tr.trade_id]
    assert t2.entry_qty == tr.entry_qty == sum(o.rem for o in n._children(t2, "stop")) and n.reconcile() == []
    # double arrêt d'urgence : jamais de position inverse
    e.command("kill"); e.command("kill")
    for i in range(6):
        quote(e, "MES", s.trigger, e.now + 200_000, sz=1)
    assert not e.trades and tr.exit_qty == tr.entry_qty and sum(1 for o in e.broker.orders.values() if o.role == "exit") == 1


def test_12_rejet_d_un_ordre_invalide():
    """Un ordre invalide est rejeté avec son motif, n'atteint jamais le carnet et libère le risque réservé."""
    e = engine(("MES",)); b = e.broker
    kw = dict(inst="MES", role="entry", side=1, typ="stop", t_submit=0, t_active=0)
    for i, (d, why) in enumerate([(dict(qty=0, px=100), "quantité"), (dict(qty=1.5, px=100), "quantité"), (dict(qty=1, px=None), "prix"), (dict(qty=1, px=100.5), "prix"), (dict(qty=1, px=100, typ="iceberg"), "type"), (dict(qty=1, px=100, side=0), "sens")]):
        o = b.submit(**{**kw, "order_id": f"X{i}", **d})
        assert o.status == "rejeté" and why in o.reason and not o.live and o not in b.work["MES"]
    assert b.submit(**{**kw, "order_id": "X0", "qty": 5, "px": 100}).status == "rejeté"                 # même identifiant : même réponse
    s = Signal("S", "MES", "A", 1, 0, 0, 100.0, 2, "vah", 0, -10, -10, 10, None, [], qty=1, unit_cents=1450)
    e._place(s, 0, 4000)
    assert s.status == "refusé" and "rejeté" in s.reason and not e.intents and not e.risk.s.reservations and not e.active


def test_13_groupe_indices_et_limite_journaliere():
    e = engine()
    a, b, g = signal(e, "MES"), signal(e, "MNQ", dist=60), signal(e, "MGC", dist=14)
    e._arbitrate([a, b, g], e.now)
    assert sorted([a.status, b.status]) == ["ordre en attente", "refusé"] and g.status == "ordre en attente"
    lost = next(x for x in (a, b) if x.status == "refusé")
    assert "Groupe Indices US" in lost.reason
    assert sum(r["cents"] for r in e.risk.s.reservations.values()) <= 5_000_000 * .4 / 100
    e2, ev = scenario_engine("groupe"); e2.command("start"); run(e2, ev, at(DEMO_DAY, "10:12"))
    st = {s.inst: s for s in e2.signals}
    assert {"MES", "MNQ"} <= set(st) and any("Groupe" in s.reason for s in e2.signals)
    # perte journalière
    e = engine(); e.closed_net = -40_000; e.closed = []
    e.advance(e.now + MIN)
    assert e.risk.s.locked
    snap = json.loads(json.dumps(e.snapshot()))
    n = Engine(default_doc(), F.warm_states(default_doc()), CAL, run_id="test"); n.restore(snap); n.running = True
    n.advance(e.now + SEC)
    for r in ROOTS:
        for x in (e, n):
            quote(x, r, x.states[r].last, x.now + 1000)
            s = signal(x, r, dist=14, t=x.now); x._arbitrate([s], x.now)
            assert s.status == "refusé"
    assert n.risk.s.locked


def test_14_ohlcv_sans_footprint_et_source_retardee(client, tmp_path):
    rows = ["start_utc,end_utc,instrument_id,timeframe,open,high,low,close,volume,is_final"]
    from macroflow.timeutil import iso
    for d in CAL.trading_days(date(2026, 3, 17), -13):
        w = CAL.window(d, effective(default_doc(), "MES"))
        for i in range(w.slots):
            p = 6900 + (i % 9) * .25
            rows.append(f"{iso(w.start + i * MIN)},,MESM6,1,{p},{p + 1},{p - 1},{p + .25},{500 + i % 50},true")
    r = client.post("/imports/validate", files={"file": ("b.csv", "\n".join(rows))}).json()
    assert r["kind"] == "bars" and not r["missing"]
    d = client.post("/imports", json={"token": r["token"], "name": "barres", "kind": "bars", "mapping": r["mapping"], "calendar": {"rules": True}, "rights": True, "contracts": {"MESM6": {"month": "2026-06", "last_trade": "2026-06-18"}}}).json()["dataset"]
    assert d["level"] == "C" and d["capabilities"]["MES"]["Footprint"] == "indisponible"
    s = client.post("/replay", json={"mode": "replay", "action": "load", "source": {"type": "dataset", "key": d["id"]}}).json()
    assert s["badge"]["text"].startswith("REPLAY DU") and "DIRECT" not in s["badge"]["text"]
    s = client.post("/replay", json={"mode": "replay", "action": "seek", "t": s["t0"] + 60 * MIN}).json()
    fp = client.get("/footprint?inst=MES&mode=replay").json()
    assert fp["bars"] and all(b["rows"] is None for b in fp["bars"])
    g = {c["key"]: c for c in client.get("/conditions?inst=MES&mode=replay").json()["gates"]}
    assert not g["signed"]["ok"] and "transactions signées" in g["signed"]["action"]
    assert s["insts"]["MES"]["state"] == "BLOQUÉ" and s["insts"]["MES"]["vwap"]
    st = {m["mode"]: m["status"] for m in client.get("/feeds/status").json()["market"]}
    assert st["replay"] == "HISTORIQUE"
    assert client.post("/backtests", json={"source": d["id"]}).status_code == 400
    # retard : une cotation ancienne bloque l'entrée
    e = engine(("MES",)); e.advance(e.now + 4 * SEC)
    assert not {x["key"]: x for x in e.gates("MES")}["quote"]["ok"]


def test_15_meme_replay_a_toute_vitesse():
    a, ev = scenario_engine("demo"); a.command("start"); run(a, ev)
    b, _ = scenario_engine("demo"); b.command("start")
    i, t = 0, ev[0][0]
    while i < len(ev):                       # pas d'horloge irréguliers, comme une lecture accélérée
        t += (137_000, 9_100_000, 20_000_000)[i % 3]
        while i < len(ev) and ev[i][0] <= t:
            b.process(ev[i]); i += 1
        b.advance(t)
    k = lambda e: ([(s.signal_id, s.status) for s in e.signals], [(o.order_id, o.fills) for o in e.broker.orders.values()], [t.net_cents() for t in e.closed])
    assert k(a) == k(b) and a.closed and a.equity() == b.equity()
    assert a.equity() == a.start_equity + sum(t.net_cents() for t in a.closed) == a.start_equity + sum(j["data"]["net"] for j in a.journal if j["type"] == "TRADE")
    # rapprochement au centime depuis les seules exécutions du journal
    cash = -100 * sum(j["data"]["qty"] for j in a.journal if j["type"] == "EXEC")
    for j in a.journal:
        if j["type"] == "EXEC":
            o = a.broker.orders[j["data"]["order"]]
            cash -= o.side * j["data"]["px"] * j["data"]["qty"] * SPECS[j["inst"]].tick_cents
    assert cash == a.equity() - a.start_equity


def test_17_volumes_comptes_une_fois_et_navigateur_lent(client):
    e, ev = scenario_engine("rebond"); run(e, ev)
    w = e.states["MES"].sessions[-1]
    T = [x for x in ev if x[1] == 1 and x[2] == "MES" and w.w.start <= x[3] < w.w.end]
    assert w.W == sum(x[6] for x in T) and w.cvd == sum(x[6] * x[7] for x in T)
    # ingestion rapide de préchauffage = ingestion transaction par transaction
    cfg = effective(default_doc(), "MNQ"); wd = CAL.window(date(2026, 3, 16), cfg)
    tk = syn.session_ticks("MNQ", wd, "z", 100000)
    s1, s2 = state("MNQ"), state("MNQ")
    for s in (s1, s2):
        s.open_session(wd)
    syn.load_minutes(s1, tk)
    for t, p, q, sd in zip(tk.tt.tolist(), tk.tp.tolist(), tk.tq.tolist(), tk.ts.tolist()):
        s2.trade(t, t, p, q, sd)
    s1.close_session(); s2.close_session()
    f = lambda s: [(m.o, m.h, m.l, m.c, m.v, m.buy, m.sell, m.unk, m.vwap, m.sigma, m.cvd, m.stk_b, m.ab_cand, m.dh, m.dl, sorted(m.px.items())) for m in s.sessions[-1].minutes]
    assert f(s1) == f(s2)
    # un client qui ne lit pas ne freine pas le moteur
    client.post("/bot/start", json={})
    with client.websocket_connect("/stream?mode=demo") as ws:
        assert ws.receive_json()["ch"] == "snapshot"
        client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "14:30")}); client.post("/replay", json={"action": "play", "speed": 1000})
        for _ in range(900):
            if not client.get("/state").json()["playing"]:
                break
            import time; time.sleep(.05)
        s = client.get("/state").json()
    ref, ev = scenario_engine("demo"); run(ref, ev, at(DEMO_DAY, "10:00") + 100_001); ref.command("start"); i = next(i for i, x in enumerate(ev) if x[0] > at(DEMO_DAY, "10:00") + 100_001)
    run(ref, ev[i:])
    assert s["now"] >= s["t1"] and s["equity"] == ref.equity()


def test_18_coupure_rattrapage():
    e, ev = scenario_engine("coupure"); e.command("start")
    a, b = at(DEMO_DAY, "10:09") + 30 * SEC, at(DEMO_DAY, "10:12") + 20 * SEC
    run(e, ev, a + SEC)
    tr = next(iter(e.trades.values()))
    assert e.states["MES"].status == "disconnected" and sum(o.rem for o in e._children(tr, "stop")) == tr.open_qty
    assert not {g["key"]: g for g in e.gates("MES")}["feed"]["ok"]
    i = next(i for i, x in enumerate(ev) if x[0] > a + SEC)
    run(e, ev[i:], b + 10 * SEC)
    assert e.states["MES"].status == "ok" and not [s for s in e.signals if a < s.t < b]
    assert len(e.states["MES"].cur.minutes) == 42                 # minutes manquantes reconstruites
    assert not any(m.tradable for m in e.states["MES"].cur.minutes if m.end > a and m.end < b)
    run(e, ev[next(i for i, x in enumerate(ev) if x[0] > b + 10 * SEC):])
    ids = [o.order_id for o in e.broker.orders.values()]
    assert len(ids) == len(set(ids)) and e.reconcile() == [] and not [o for o in e.broker.orders.values() if o.role == "entry" and a < o.t_submit < b]
    # trou de séquence sans resynchronisation : entrées bloquées
    e = engine(("MES",)); e.process((e.now + 1, 0, "MES", e.now + 1, 10, 27600, 5, 27601, 5)); e.process((e.now + 2, 0, "MES", e.now + 2, 15, 27600, 5, 27601, 5))
    assert e.states["MES"].status == "gap" and e.states["MES"].issues["trou de séquence"] == 4


def test_19_demo_sans_cle_ni_direct(client):
    h = client.get("/health").json()
    assert h["cost_eur"] == 0 and not h["real_trading"] and h["network_contacted"] == []
    s = client.get("/state").json()
    assert set(s["insts"]) == set(ROOTS) and s["badge"]["text"] == "DÉMO FICTIVE" and all(i["contract"].endswith("-DEMO") for i in s["insts"].values())
    f = client.get("/feeds/status").json()
    assert not any("DIRECT" in x["status"] for x in f["market"] + f["macro"])
    assert {x["kind"] for x in f["macro"] if x["id"].startswith("ust")} == {"QUOTIDIEN"}
    p = client.get("/state?mode=paper").json()
    assert "SYNTHÉTIQUE" in p["badge"]["text"]


@pytest.mark.parametrize("key,check", [
    ("rebond", lambda e: any(s.status == "exécuté" and s.side > 0 for s in e.signals)), ("rejet", lambda e: any(s.status == "exécuté" and s.side < 0 and s.inst == "MGC" for s in e.signals)),
    ("plat", lambda e: not any(s.status == "exécuté" for s in e.signals)), ("spread", lambda e: any("Spread" in s.reason for s in e.signals)), ("perimee", lambda e: any("cotation" in s.reason for s in e.signals)),
    ("gap_stop", lambda e: any(t.exit_reason == "stop" and t.r_net < -1.5 for t in e.closed)), ("absorption", lambda e: any(m.ab_cand > 0 and not n.ab_conf for a in [e.states["MES"].sessions[-1].minutes[:60]] for m, n in zip(a, a[1:]))),
    ("groupe", lambda e: any("Groupe" in s.reason for s in e.signals)), ("fausse_cassure", lambda e: not any(s.status == "exécuté" and s.strat == "B" for s in e.signals) and any("B : " in j["msg"] for j in e.journal))])
def test_scenarios_nommes(key, check):
    """Chaque scénario passe par le vrai moteur ; le générateur n'écrit aucune décision."""
    d = with_values(default_doc(), **SCENARIOS[key].config) if SCENARIOS[key].config else default_doc()
    e, ev = scenario_engine(key, d); e.command("start"); run(e, ev)
    assert check(e) and e.reconcile() == [] and not e.trades
