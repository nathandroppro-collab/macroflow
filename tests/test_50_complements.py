"""Vérifications au-delà des 40 assertions : import équivalent, versions, reprise, incidents, variantes."""
import json, time
from datetime import date, timedelta
import pytest
from helpers import *
from macroflow.adapters import synthetic as syn, export as EX, files as FL
from macroflow.adapters.scenarios import inject, SCENARIOS
from macroflow.engine.factory import run, scenario_engine, synth_history, ref_window
from macroflow.timeutil import iso, hm


def upload(c, path, name=None):
    with open(path, "rb") as f:
        return c.post("/imports/validate", files={"file": (name or path.name, f)}).json()


def imp(c, path, name, **kw):
    r = upload(c, path)
    assert not r["missing"], r
    x = c.post("/imports", json={"token": r["token"], "name": name, "kind": r["kind"], "mapping": r["mapping"], "rights": True, **kw})
    assert x.status_code == 200, x.text
    return x.json()


SYM = {r: f"{r}-DEMO" for r in ROOTS}


@pytest.fixture(scope="module")
def parquet_demo(tmp_path_factory):
    """Douze séances d'historique et la séance « rebond », écrites au schéma public d'import."""
    d = tmp_path_factory.mktemp("jeu")
    T, Q = [], []
    for day, tk in synth_history()[-12:]:
        t, _ = EX.rows(EX.session_events({"MES": tk["MES"]}, f"{day}:"), SYM)
        T += t
    ev = [e for e in F.scenario_events("rebond") if e[2] == "MES"]
    t, q = EX.rows(ev, SYM)
    EX.write(d / "transactions.parquet", EX.T_COLS, T + t)
    EX.write(d / "cotations.parquet", EX.Q_COLS, q)
    return d


def test_import_niveau_a_identique_au_moteur_direct(client, parquet_demo):
    """Exporter, importer puis rejouer donne exactement les mêmes décisions, exécutions et soldes."""
    a = imp(client, parquet_demo / "transactions.parquet", "aller", fictive=True)["dataset"]
    a = imp(client, parquet_demo / "cotations.parquet", "retour", fictive=True, dataset=a["id"])["dataset"]
    assert a["level"] == "A" and a["capabilities"]["MES"]["CVD"] == "exact"
    ds = client.app.state.hub.data
    assert ds.check_sides(a["id"])["MES"] > 99                        # codes d'agresseur cohérents avec les cotations
    s = client.post("/replay", json={"mode": "replay", "action": "load", "source": {"type": "dataset", "key": a["id"], "day": str(DEMO_DAY)}}).json()
    assert s["badge"]["text"] == "REPLAY DU 17/03/2026 · FICTIF"
    client.post("/bot/start", json={"mode": "replay"})
    s = client.post("/replay", json={"mode": "replay", "action": "seek", "t": s["t1"]}).json()
    got = client.get("/trades?mode=replay").json()
    # référence : mêmes douze séances, moteur direct
    doc = default_doc()
    st = InstrumentState(SPECS["MES"], effective(doc, "MES"), "MES-DEMO")
    for d, tk in synth_history()[-12:]:
        st.open_session(CAL.window(d, st.cfg)); syn.load_minutes(st, tk["MES"]); st.close_session()
    ev = [e for e in F.scenario_events("rebond") if e[2] == "MES"]
    e = Engine(doc, {"MES": st}, CAL, run_id="ref"); 
    i = next(k for k, x in enumerate(ev) if x[0] > at(DEMO_DAY, "09:30"))
    run(e, ev[:i], at(DEMO_DAY, "09:30")); e.command("start"); run(e, ev[i:])
    assert [(t["entries"], t["exits"], t["net"]) for t in got] == [([[a, SPECS["MES"].price(b), q] for a, b, q in t.entries], [[a, r, SPECS["MES"].price(p), q, w] for a, r, p, q, w in t.exits], t.net_cents()) for t in e.closed]
    assert got and s["equity"] == e.equity()


def test_versions_observee_et_corrigee(client, tmp_path):
    """Transactions corrigées ou annulées : vue observée et vue corrigée conservées séparément."""
    L = ["event_time_utc,instrument_id,trade_id,price,quantity,aggressor_side,flags", "2026-03-17T14:30:01Z,MESH6,a,6900.00,3,BUY,", "2026-03-17T14:30:02Z,MESH6,b,6900.25,4,SELL,", "2026-03-17T14:30:02Z,MESH6,c,6900.25,4,SELL,",
         "2026-03-17T14:30:09Z,MESH6,a,6900.00,5,BUY,CORRECTION", "2026-03-17T14:30:12Z,MESH6,b,6900.25,4,SELL,CANCEL", "2026-03-17T14:30:13Z,MESH6,c,6900.25,4,SELL,", "2026-03-17T14:30:14Z,MESH6,d,6900.10,4,SELL,", "2026-03-17T14:30:15Z,SPY,e,690,1,BUY,", "2026-03-17T14:30:16Z,MESH6,f,6900,0,BUY,"]
    p = tmp_path / "t.csv"; p.write_text("\n".join(L))
    r = upload(client, p)
    x = client.post("/imports", json={"token": r["token"], "name": "v", "kind": "trades", "mapping": r["mapping"]}).json()
    rep = x["report"]
    assert rep["errors"] == 3 and [e["line"] for e in rep["error_lines"]] == [8, 9, 10] and "hors incrément" in rep["error_lines"][0]["message"] and "ETF" in rep["error_lines"][1]["message"]
    assert rep["warnings"]["doublon écarté (trade_id)"] == 1
    ds, i = client.app.state.hub.data, x["dataset"]["id"]
    q = lambda v: sorted((z["tid"].split("#")[0], z["qty"]) for z in ds.table(i, "trades", f"WHERE view IN {FL.VIEWS[v]}").to_pylist())
    assert q("observed") == [("a", 3), ("b", 4), ("c", 4)] and q("corrected") == [("a", 5), ("c", 4)]     # deux transactions identiques b et c restent distinctes


def test_agresseurs_estimes_et_codes_inverses():
    """Niveau B : côtés estimés contre les cotations antérieures ; des codes acheteur et vendeur inversés sont détectés."""
    import numpy as np
    tt = np.array([10, 20, 30, 40, 9_000_000]); tp = np.array([101, 100, 100, 99, 101])
    e = FL.classify_by_quotes(tt, tp, np.array([5, 25]), np.array([100, 99]), np.array([101, 101]), 2_000_000)
    assert e.tolist() == [1, -1, 0, -1, 0]                               # à l'ask, au bid, entre les deux, au bid, cotation trop ancienne


def test_changement_d_echeance_dans_un_jeu(client, tmp_path):
    """Volume dominant deux séances de suite : passage à plat, historique propre à la nouvelle échéance."""
    days = CAL.trading_days(date(2026, 3, 11), -13)
    L = ["start_utc,instrument_id,open,high,low,close,volume"]
    cfg = effective(default_doc(), "MNQ")
    for k, d in enumerate(days):
        w = CAL.window(d, cfg)
        for m in range(0, 390):
            for sym, base, v in (("MNQH6", 25000, 100 if k < 9 else 10), ("MNQM6", 25200, 5 if k < 9 else 90)):
                L.append(f"{iso(w.start + m * MIN)},{sym},{base},{base + 5},{base - 5},{base + (m % 7) * .25},{v}")
    p = tmp_path / "b.csv"; p.write_text("\n".join(L))
    c = {"MNQH6": {"month": "2026-03", "last_trade": "2026-03-20"}, "MNQM6": {"month": "2026-06", "last_trade": "2026-06-18"}}
    d = imp(client, p, "roll", contracts=c, calendar={"rules": True})["dataset"]
    pl = client.get(f"/datasets/{d['id']}/plan").json()
    v = [pl["contracts"]["MNQ"][str(x)] for x in days]
    assert v == ["MNQH6"] * 11 + ["MNQM6"] * 2 and pl["rolls"][-1]["reason"].startswith("Deux séances") and pl["block"] == {}
    s = client.post("/replay", json={"mode": "replay", "action": "load", "source": {"type": "dataset", "key": d["id"]}}).json()
    assert s["insts"]["MNQ"]["contract"] == "MNQM6" and all(x.contract_id == "MNQM6" for x in client.app.state.hub.rts["replay"].eng.states["MNQ"].sessions)
    # calendrier absent ou référentiel incomplet : automatisation bloquée
    e = imp(client, p, "sans calendrier")["dataset"]
    assert "Calendrier" in client.get(f"/datasets/{e['id']}/plan").json()["block"]["MNQ"]


def test_reglages_a_chaud(client):
    """Seuil de décision au cycle suivant ; réglage structurel recalculé ; passé et trade ouvert intacts."""
    client.post("/replay", json={"action": "load", "source": {"type": "scenario", "key": "rebond"}})
    client.post("/bot/start", json={}); s = client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:06") + 30 * SEC}).json()
    assert s["positions"]
    before = client.get("/journal").json(); hub = client.app.state.hub; eng = hub.rts["demo"].eng
    tr = next(iter(eng.trades.values())); r0 = dict(tr.rules); n0 = len(eng.states["MES"].cur.minutes)
    d = with_values(default_doc("Autre"), profile_row_ticks=10, scalp_time_min=1, hyb_tp3_r=9.0, atr_period=7)
    c = client.post("/configs", json={"doc": d}).json()
    assert client.get("/state").json()["config"] != c["version"]                    # pas avant la clôture en cours
    s = client.post("/replay", json={"action": "step", "step": "bar"}).json()
    assert s["config"] == c["version"] and s["positions"][0]["trade_id"] == tr.trade_id and tr.rules == r0 and r0["scalp_time_min"] == 8
    st = eng.states["MES"]
    assert len(st.cur.minutes) == n0 + 1 and st.prev_levels["k"] == 10 and st.atr[5].n == 7 and st.cur.minutes[-1].W > 0
    after = client.get("/journal").json()
    assert after[: len(before)] == before and any("recalculés" in j["msg"] for j in after)
    # les agrégats recalculés sont identiques à un chargement direct avec ces réglages
    e, ev = scenario_engine("rebond", d, trading=False); run(e, [x for x in ev if x[0] < s["now"]], s["now"])
    f = lambda q: [(m.vwap, m.cvd, m.rvol, m.stk_b, m.ab_cand) for m in q.cur.minutes]
    assert f(e.states["MES"]) == f(st) and e.states["MES"].atr[5].value == st.atr[5].value
    # retour arrière : relecture déterministe, commandes et réglages compris
    t = s["now"]; eq = s["equity"]
    client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:01")}); s2 = client.post("/replay", json={"action": "seek", "t": t}).json()
    assert s2["config"] != c["version"] and s2["positions"] and t                  # une commande postérieure au point de retour n'est pas rejouée


def test_retour_arriere_puis_relecture_identiques(client):
    """Retour arrière puis relecture : mêmes décisions, exécutions et soldes."""
    client.post("/replay", json={"action": "load", "source": {"type": "scenario", "key": "demo"}}); client.post("/bot/start", json={})
    T = at(DEMO_DAY, "10:12") + 7 * SEC
    a = client.post("/replay", json={"action": "seek", "t": T + 4 * MIN}).json()
    b = client.post("/replay", json={"action": "seek", "t": T}).json()
    assert b["now"] == T and b["now"] < a["now"]
    c = client.post("/replay", json={"action": "seek", "t": T + 4 * MIN}).json()
    k = ("equity", "positions", "orders", "journal_n", "risk")
    assert [a[x] for x in k] == [c[x] for x in k]


def test_arret_du_programme_et_reprise(tmp_path):
    """Arrêt du serveur en position, puis redémarrage : heure, position, protection et journal retrouvés."""
    from fastapi.testclient import TestClient
    from macroflow.api.app import create_app
    with TestClient(create_app(tmp_path)) as c:
        c.post("/bot/start", json={}); a = c.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:08")}).json()
        assert a["positions"]
    with TestClient(create_app(tmp_path)) as c:
        b = c.get("/state").json()
        assert b["run"] == a["run"] and b["now"] == a["now"] and b["positions"] == a["positions"] and b["orders"] == a["orders"] and b["bot"] == a["bot"] and not b["playing"]
        assert any("Reprise vérifiée" in j["msg"] for j in c.get("/journal").json())


def test_variante_intrabougie():
    """Distincte, désactivée par défaut, déterministe et sans donnée postérieure à la transaction reçue."""
    assert default_doc()["global"]["strategy_a_intra"] is False
    d = with_values(default_doc(), strategy_a_intra=True, strategy_a=False)
    e, ev = scenario_engine("rebond", d); e.command("start"); run(e, ev)
    S = [s for s in e.signals if s.strat == "A·intra"]
    assert S and any(s.t % MIN for s in S)
    c, _ = scenario_engine("rebond"); c.command("start"); run(c, ev)
    assert S[0].t < next(s for s in c.signals if s.status == "exécuté").t + MIN
    t = S[0].t
    f, _ = scenario_engine("rebond", d); f.command("start"); run(f, [x if x[0] <= t else (*x[:5], x[5] + 99, *x[6:]) for x in ev])
    assert next(s for s in f.signals if s.strat == "A·intra").to_dict()["conds"][:6] == S[0].to_dict()["conds"][:6] and [s.t for s in f.signals][0] == t
    assert e.reconcile() == []


def test_ancrages_evenement_et_pivot():
    """VWAP ancré sur une heure, une annonce ou un pivot, jamais avant la confirmation de ce pivot."""
    d = with_values(default_doc(), anchor_1="event", anchor_2="pivot_low")
    e, ev = scenario_engine("demo", d); run(e, ev, at(DEMO_DAY, "10:20"))
    st = e.states["MES"]
    assert st.anchor_time(1) is None                                     # aucune annonce encore reçue
    p = st.anchor_time(2); lows = [m.l for m in st.cur.minutes]; i = (p - st.cur.w.start) // MIN
    assert i <= len(lows) - 3 and all(lows[i] < lows[j] for j in (i - 2, i - 1)) and all(lows[i] <= lows[j] for j in (i + 1, i + 2))
    run(e, ev[next(k for k, x in enumerate(ev) if x[0] > at(DEMO_DAY, "10:20")):], at(DEMO_DAY, "10:35"))
    t = e.states["MES"].anchor_time(1)
    assert hm(t) == "10:31"
    ms = [m for m in e.states["MES"].cur.minutes if m.start >= t]
    assert e.states["MES"].anchored(t)[0] == pytest.approx(sum(m.pv for m in ms) / sum(m.v for m in ms))


def test_alertes_locales():
    """Alertes à 30, 10 et 1 minute, puis à la réception du chiffre."""
    e, ev = scenario_engine("demo"); run(e, ev, at(DEMO_DAY, "10:31"))
    A = [(hm(j["t"]), j["data"]["minutes"]) for j in e.journal if j["type"] == "ALERTE" and j["data"]["event"] == "DEMO-IPC"]
    assert A == [("10:00", 30), ("10:20", 10), ("10:29", 1), ("10:30", 0)]


@pytest.mark.parametrize("kind,expect", [("coupure", "disconnected"), ("trou", "gap"), ("spread", None), ("fige", None), ("saut", None)])
def test_incidents_simules(client, kind, expect):
    """Coupure, messages perdus, spread élargi, cotations figées et saut de prix : effet attendu, protections conservées."""
    client.post("/bot/start", json={}); client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:07")})
    r = client.post("/bot/incident", json={"inst": "MES", "incident": kind, "seconds": 60, "ticks": 6})
    assert r.status_code == 200, r.text
    s = client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:07") + 40 * SEC}).json()
    m = s["insts"]["MES"]
    if expect:
        assert m["feed"] == expect and all(p["protected"] == p["qty"] for p in s["positions"])
    if kind == "spread":
        assert m["spread"] == 7
    if kind == "fige":
        assert s["now"] - m["quote_time"] > 30 * SEC
    e = client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:10")}).json()
    assert e["insts"]["MES"]["feed"] == "ok" and client.app.state.hub.rts["demo"].eng.reconcile() == []
    t = client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:12")}).json()                 # l'incident survit à un retour arrière
    b = client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:10")}).json()
    assert b["equity"] == e["equity"] and b["insts"]["MES"]["last"] == e["insts"]["MES"]["last"] and t


def test_mode_assiste_et_observation(client):
    """Observation : aucun ordre. Assisté : confirmation obligatoire, proposition périmée refusée."""
    client.post("/replay", json={"action": "load", "source": {"type": "scenario", "key": "rebond"}})
    client.post("/bot/start", json={}); client.post("/bot/policy", json={"policy": "assisted"})
    s = client.post("/replay", json={"action": "step", "step": "signal"}).json()
    assert len(s["proposals"]) == 1 and not s["orders"]
    i = s["proposals"][0]["signal_id"]
    assert client.post("/bot/confirm", json={"signal_id": i}).json()["ok"]
    s = client.get("/state").json(); assert [o["role"] for o in s["orders"]] == ["entry"] and not s["proposals"]
    assert not client.post("/bot/confirm", json={"signal_id": i}).json()["ok"]          # une seule fois
    client.post("/replay", json={"action": "reset"}); client.post("/bot/start", json={}); client.post("/bot/policy", json={"policy": "assisted"})
    s = client.post("/replay", json={"action": "step", "step": "signal"}).json(); i = s["proposals"][0]["signal_id"]
    s = client.post("/replay", json={"action": "seek", "t": s["now"] + 3 * MIN}).json()
    assert not s["proposals"] and "périmée" in client.post("/bot/confirm", json={"signal_id": i}).json()["message"]
    client.post("/replay", json={"action": "reset"}); client.post("/bot/start", json={}); client.post("/bot/policy", json={"policy": "observation"})
    s = client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:30")}).json()
    assert client.get("/orders").json() == [] and any(x["status"] == "observé" for x in client.get("/signals").json())


def test_strategie_b_et_actif_non_negocie():
    """Stratégie B sur cassure et nouveau test ; un actif désactivé est analysé sans être négocié."""
    d = with_values(default_doc(), strategy_b=True)
    e, ev = scenario_engine("cassure", d); e.command("start"); run(e, ev)
    s = next(s for s in e.signals if s.strat == "B")
    assert s.status == "exécuté" and e.closed[0].strategy == "B" and sum(x.strat == "B" and x.side > 0 for x in e.signals) == 1
    d = with_values(d, "MES", enabled=False)
    e, ev = scenario_engine("cassure", d); e.command("start"); run(e, ev)
    assert not e.closed and any("Actif négocié" in s.reason for s in e.signals)


def tail_line(k, e, sym):
    sp = SPECS[e[2]]
    if e[1] == 1:
        return f"T,{iso(k(e[3]))},,{sym},,{e[8]},{e[5] * sp.tick:.2f},{e[6]},{EX.SIDE[e[7]]}\n"
    return f"Q,{iso(k(e[3]))},,{sym},,{e[5] * sp.tick:.2f},{e[6]},{e[7] * sp.tick:.2f},{e[8]}\n"


def test_fichier_continu_et_reprise(tmp_path):
    """Lecture d'un fichier qui grandit, sans doublon, puis reprise au point de contrôle."""
    from fastapi.testclient import TestClient
    from macroflow.api.app import create_app
    f = tmp_path / "flux.csv"
    ev = [e for e in F.scenario_events("rebond") if e[2] == "MES" and e[1] < 2][30000:30600]
    now = lambda: int(time.time() * SEC)
    f.write_text("type,event_time,received_at,instrument,sequence,trade_id,price,quantity,side\n" + "".join(tail_line(lambda t: now() - 5 * SEC, e, "MES-DEMO") for e in ev[:100]))
    with TestClient(create_app(tmp_path / "v")) as c:
        s = c.post("/replay", json={"mode": "paper", "action": "load", "source": {"type": "tail", "path": str(f), "key": "test", "fictive": True}}).json()
        assert "NON VÉRIFIÉ" in s["badge"]["text"] and "DIRECT" not in s["badge"]["text"].replace("EN DIRECT", "")
        c.post("/replay", json={"mode": "paper", "action": "play"})
        with f.open("a") as h:
            for e in ev[100:300]:
                h.write(tail_line(lambda t: now(), e, "MES-DEMO"))
            h.write(tail_line(lambda t: now(), next(e for e in ev[100:300] if e[1] == 1), "MES-DEMO"))      # doublon
        time.sleep(1)
        rt = c.app.state.hub.rts["paper"]
        T = [e for e in ev[:300] if e[1] == 1]
        assert rt.eng.states["MES"].issues.get("doublon") == 1 and rt.eng.states["MES"].last == T[-1][5] and rt.tail.errors == 0
        assert c.get("/latency").json()["w60"]["evenement_serveur:MES"]["n"] >= 200
        assert c.post("/replay", json={"mode": "paper", "action": "seek", "t": 1}).status_code == 400
        c.post("/bot/start", json={"mode": "paper"})
    with TestClient(create_app(tmp_path / "v")) as c:
        rt = c.app.state.hub.rt("paper")
        assert rt.src["type"] == "tail" and rt.tail.checkpoint == f.stat().st_size and rt.eng.paused and rt.eng.states["MES"].last == T[-1][5]
        assert len(rt.eng.seen["MES"]) == len(T)
