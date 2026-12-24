"""Assertions 28 à 34 : bouton « Analyser maintenant », scores, probabilités."""
import time
from pathlib import Path
import numpy as np
import pytest
from helpers import *
from macroflow.engine.factory import run, scenario_engine
from macroflow.analysis.scoring import scores, outcome, impulse, pct_tenths, band_ticks
from macroflow.analysis.scanner import analyse, components, horizon_note
from macroflow.analysis import model as ML


def wait(c, i, n=1500):
    for _ in range(n):
        a = c.get(f"/analyses/{i}").json()
        if a["status"] != "en cours" and (not a["include_gex"] or all(r["gex_status"] != "en attente" for r in a["rows"])):
            return a
        time.sleep(.02)
    raise AssertionError("analyse non terminée")


def launch(c, **kw):
    return wait(c, c.post("/analyses", json=kw).json()["id"])


def test_28_un_clic(client, no_network):
    b = client.get("/state").json()
    client.app.state.hub.analysis.delay = lambda i, h: .15
    ids = [client.post("/analyses", json={}).json()["id"] for _ in range(2)]
    assert ids[0] == ids[1]                                          # double clic : un seul calcul
    a = wait(client, ids[0])
    assert {(r["inst"], r["horizon"]) for r in a["rows"]} == {(i, h) for i in ROOTS for h in (5, 30)}
    for r in a["rows"]:
        assert [k["key"] for k in r["indicators"]] == ["vwap", "profile", "cvd", "footprint", "rvol", "atr"] and r["available"] == 6
        assert sum(r["scores"].values()) == 100 and all(1 <= v <= 98 for v in r["scores"].values())
        assert all(any(m["prev"] is not None and m["delta"] is not None for m in k["metrics"]) for k in r["indicators"])      # précédente valeur comparable et variation, pour chacun des six
        assert r["p0_time"] <= a["t_ref"] and r["end_time"] == r["p0_time"] + r["horizon"] * MIN and all(m["time"] is None or m["time"] <= a["t_ref"] for k in r["indicators"] for m in k["metrics"])
    s = client.get("/state").json()
    assert not s["bot"]["running"] and s["orders"] == b["orders"] == [] and s["equity"] == b["equity"] and client.get("/orders").json() == [] and no_network == []


def test_29_scores_controles():
    assert scores(0, 1)["points"] == {"hausse": 16, "baisse": 16, "range": 68}
    z = scores(0, 0)
    assert z["gap_part"] < .10 and {z["dominant"], z["second"]} == {"hausse", "baisse"} and z["tie"]
    assert scores(.40, .50)["points"] == {"hausse": 66, "baisse": 14, "range": 20}       # exemple du cahier des charges
    for i in np.linspace(-1, 1, 41):
        for R in (0, .25, .5, .75, 1):
            a, b = scores(i, R), scores(-i, R)
            assert sum(a["points"].values()) == 100 and min(a["points"].values()) >= 1 and max(a["points"].values()) <= 98
            assert a["parts"]["hausse"] == pytest.approx(b["parts"]["baisse"]) and a["parts"]["range"] == pytest.approx(b["parts"]["range"])
    assert impulse(1, 1.5) == 1 and impulse(.4, 1) == pytest.approx(.4) and band_ticks(.5, 3.9) == 2 and band_ticks(.5, 4.2) == 3
    assert sum(round(x * 10) for x in pct_tenths([1 / 3] * 3)) == 1000


def test_30_resultat_et_futur(client):
    assert [outcome(100, .5, x) for x in (100.5, 99.5, 100.75, 99.25)] == ["range", "range", "hausse", "baisse"]
    t = at(DEMO_DAY, "10:00") + 200_000
    a, ev = scenario_engine("demo"); run(a, ev, t)
    b, _ = scenario_engine("demo"); run(b, [e if e[0] <= t else (*e[:5], e[5] + 80, *e[6:]) for e in ev], t)
    for r in ROOTS:
        assert analyse(a.states[r].freeze(), 5, t) == analyse(b.states[r].freeze(), 5, t)
    x = launch(client)
    client.post("/replay", json={"action": "seek", "t": x["t_ref"] + 6 * MIN})
    y = client.get("/analyses?limit=5").json()[0]
    for r0, r1 in zip(x["rows"], y["rows"]):
        assert r0["scores"] == r1["scores"] and r0["band"] == r1["band"]
        assert (r1["outcome"] is not None) == (r1["horizon"] == 5)
        if r1["outcome"]:
            assert r1["outcome"]["class"] == outcome(r0["p0"], r0["band"]["points"], r1["outcome"]["close"])


def test_31_donnees_manquantes_et_mode_probabilites(client):
    e, ev = scenario_engine("incomplet"); run(e, ev, at(DEMO_DAY, "10:10") + 200_000)
    r = analyse(e.states["MGC"].freeze(), 5, e.now)
    assert r["scores"] is None and r["available"] == 4 and r["missing"] and next(k for k in r["indicators"] if k["key"] == "vwap")["available"]
    a = launch(client)
    for r in a["rows"]:
        assert r["scores"] and r["probabilities"] is None and "fictives" in r["probabilities_reason"]
    m, doc = artificial()
    kw = dict(doc=doc, day="2027-01-04", sessions_since=1, fictive=False, aggressor="signé")
    x = [.2, .1, .5, .3, 1, 1, 0, 1, 0, 0]
    p, why = ML.predict(m, x, **kw)
    assert p and sum(p["exact"].values()) == pytest.approx(1) and sum(round(v * 10) for v in p["pct"].values()) == 1000
    for ch, word in ((dict(sessions_since=31), "validité"), (dict(day=m["test_end"]), "antérieure"), (dict(doc=with_values(doc, d3_min=.2)), "paramètres modifiés"), (dict(fictive=True), "fictives"), (dict(aggressor="estimé"), "qualité")):
        q, why = ML.predict(m, x, **{**kw, **ch})
        assert q is None and word in why


def test_32_delai_global_de_vingt_secondes(client):
    sv = client.app.state.hub.analysis
    assert sv.LIMIT == 20.0
    sv.delay = lambda i, h: 21.0 if i == "MNQ" else 0
    client.get("/state")                                             # préparation à froid mesurée à part
    t = time.perf_counter()
    i = client.post("/analyses", json={}).json()["id"]
    time.sleep(1)
    mid = client.get(f"/analyses/{i}").json()
    assert {r["inst"] for r in mid["rows"]} == {"MES", "MGC"} and mid["status"] == "en cours"
    a = wait(client, i)
    assert time.perf_counter() - t < 20.9
    late = [r for r in a["rows"] if r["inst"] == "MNQ"]
    assert all(r["status"] == "en attente" and r["scores"] is None for r in late) and all(r["scores"] for r in a["rows"] if r["inst"] != "MNQ")
    sv.delay = None
    n = launch(client, instruments=["MNQ"])                          # relance de la seule ligne manquante
    assert all(r["scores"] for r in n["rows"])
    time.sleep(1.6)                                                  # la réponse tardive est arrivée entre-temps
    assert all(r["status"] == "en attente" for r in client.get(f"/analyses/{i}").json()["rows"] if r["inst"] == "MNQ")
    hot = []
    for _ in range(30):
        sv.cache.clear(); hot.append(launch(client)["total_ms"])
    assert sorted(hot)[28] < 10_000
    # annulation
    sv.delay = lambda i, h: 3
    i = client.post("/analyses", json={}).json()["id"]; client.post(f"/analyses/{i}/cancel")
    assert wait(client, i)["status"] == "annulée"


def artificial(signal=2.2, days=330, seed=3, extra=0.0, cols=10):
    """Données ARTIFICIELLES isolées, pour vérifier les calculs statistiques. Jamais visibles dans le cockpit."""
    r = np.random.default_rng(seed)
    D = [str(d) for d in CAL.trading_days(DEMO_DAY.replace(year=2025, month=1, day=6), days)]
    W = np.array([[signal, 0, signal, 0], [-signal, 0, -signal, 0], [0, 0, 0, 0]])
    rows = []
    for k, d in enumerate(D):
        t0 = at(DEMO_DAY.__class__.fromisoformat(d), "10:00")
        for j in range(20):
            x = np.r_[r.uniform(-1, 1, 4), r.uniform(.5, 1.5, 2), r.integers(0, 2, 4)].astype(float)
            g = r.normal()
            z = W @ x[:4] + extra * np.array([g, -g, 0])
            p = np.exp(z - z.max()); p /= p.sum()
            rows.append({"t": t0 + j * 10 * MIN, "end": t0 + (j * 10 + 5) * MIN, "day": d, "x": list(x[:cols]) + [g] * (extra != 0 or cols > 10), "y": int(r.choice(3, p=p)), "g": g})
    doc = default_doc()
    return ML.validate(rows, inst="MES", horizon=5, doc=doc, origin={"fictive": False, "aggressor": "signé", "rights": True}), doc


def test_33_entrainement_calibration_selection(client):
    m, _ = artificial()
    assert m["eligible"], m["reasons"]
    assert m["dev_end"] < m["test_start"] <= m["test_end"] and m["sessions"] == [198, 66, 66] and m["n"][2] >= 300
    assert m["brier"] < m["brier_ref"] and m["logloss"] < m["logloss_ref"] and all(m["reliability"][c]["ece"] <= .08 for c in ML.SCEN)
    P = np.array([[.5, .3, .2], [.1, .1, .8]])
    assert ML.brier(P, np.array([0, 2])) == pytest.approx((.25 + .09 + .04 + .01 + .01 + .04) / 2) and ML.log_loss(P, np.array([0, 2])) == pytest.approx(-(np.log(.5) + np.log(.8)) / 2)
    # le modèle retrouve les coefficients simulés
    W = np.array(m["coef"]) / np.array(m["std"] + [1])
    assert W[0][0] - W[2][0] == pytest.approx(2.2, abs=.35)
    # entrées sans information : refusé car non meilleur que la référence
    n, _ = artificial(signal=0.0)
    assert not n["eligible"] and any("référence" in r for r in n["reasons"])
    s, _ = artificial(days=60)
    assert not s["eligible"] and any("60 exigées" in r for r in s["reasons"])
    # purge : une fenêtre à cheval sur la frontière est écartée
    a, b, c = ML.split_days([f"j{i:03d}" for i in range(100)])
    assert (len(a), len(b), len(c)) == (60, 20, 20) and a[-1] < b[0] < c[0]
    # un modèle artificiel, même éligible, ne débloque rien dans le cockpit fictif
    client.app.state.hub.common.model_put(m)
    assert all(r["probabilities"] is None for r in launch(client)["rows"])


def test_34_parametres_horizons_et_verrou(client):
    t = at(DEMO_DAY, "10:06") + 200_000
    base = {}

    def res(h=5, inst="MES", **kw):
        d = with_values(default_doc(), inst, **kw) if kw else default_doc()
        e, ev = scenario_engine("rebond", d); run(e, ev, t)
        st = e.states[inst].freeze()
        return components(st, h), {c["key"]: c for c in analyse(st, h, t)["indicators"]}, e
    k0, c0, _ = res()
    for key, val, card, comp in (("slope_min", .9, "vwap", "V"), ("value_area_pct", 50.0, "profile", "P"), ("d3_min", .8, "cvd", "C"), ("fp_ratio", 6.0, "footprint", "F"), ("rvol_min", 3.0, "rvol", "act"), ("atr_period", 50, "atr", "vol")):
        k1, c1, _ = res(**{key: val})
        assert c1[card] != c0[card], key
        assert k1[comp] != k0[comp] or comp == "P" and k1["levels"] != k0["levels"], key
    # annonce bloquante prioritaire malgré une hausse nette
    e, ev = scenario_engine("demo"); e.command("start"); run(e, ev, at(DEMO_DAY, "10:22"))
    g = e.gates("MES"); r = analyse(e.states["MES"].freeze(), 30, e.now, gates=g, macro=e.macro.status("MES", e.now, e.cfg["MES"]))
    assert r["dominant"] == "hausse" and r["gap_points"] > 30 and not r["permission"]["allowed"] and any("Calendrier" in x for x in r["permission"]["reasons"])
    # conflit entre horizons, jamais additionné
    e, ev = scenario_engine("contradictoire"); run(e, ev, at(DEMO_DAY, "10:08") + 200_000)
    R = [analyse(e.states["MNQ"].freeze(), h, e.now) for h in (5, 30)]
    assert R[0]["dominant"] != R[1]["dominant"] and "à court terme" in horizon_note(R) and "sur 30 min" in horizon_note(R)
    # fin de séance : seul l'horizon 30 min devient indisponible
    e, ev = scenario_engine("plat"); run(e, ev, at(DEMO_DAY, "15:40") + 200_000)
    a, b = (analyse(e.states["MES"].freeze(), h, e.now) for h in (5, 30))
    assert a["status"] == "ok" and b["status"] == "hors_seance" and b["scores"] is None and b["indicators"]
