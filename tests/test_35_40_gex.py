"""Assertions 35 à 40 : GEX facultatif, calculs, isolement et traçabilité."""
import copy, json, time
from dataclasses import replace
import numpy as np
import pytest
from helpers import *
from test_28_34_analyse import launch, wait, artificial
from macroflow.gex.core import Opt, Chain, compute, flip, assess, demo_chain, black76_gamma, exposure, YEAR
from macroflow.analysis import model as ML

DAY = 86400 * SEC
STRIP = ("gex", "gex_requested", "gex_status", "gex_used_in_model", "gex_reason")
core = lambda a: [{k: v for k, v in r.items() if k not in STRIP} for r in a["rows"]]


def test_35_desactive_par_defaut(client):
    sv = client.app.state.hub.analysis
    assert client.get("/profile").json()["include_gex"] is False
    a = launch(client)
    assert a["include_gex"] is False and sv.gex_reads == 0 and all(r["gex_status"] == "exclu" and r.get("gex") is None for r in a["rows"])
    client.post("/gex/demo")
    b = launch(client, include_gex=True)
    n = sv.gex_reads
    assert n > 0 and b["t_ref"] == a["t_ref"] and core(b) == core(a) and all(r["gex_status"] == "informatif" and r["gex"]["enriched"] is None for r in b["rows"])
    c = launch(client, include_gex=False)
    assert core(c) == core(a) and sv.gex_reads == n and all(r["gex_status"] == "exclu" for r in c["rows"])
    client.post("/profile", json={"include_gex": True, "show_gex_levels": False})
    p = client.get("/profile").json()
    assert p["include_gex"] is True and p["show_gex_levels"] is False           # mémorisé, calque indépendant


def test_36_chaines_absente_ancienne_incomplete(client):
    hub = client.app.state.hub
    rt = hub.rt("demo"); t = rt.eng.now
    F_ = {i: rt.eng.states[i].last * SPECS[i].tick for i in ROOTS}
    old = demo_chain("MNQ", F_["MNQ"], t - 3600 * SEC, DEMO_DAY)
    part = demo_chain("MGC", F_["MGC"], t, DEMO_DAY); part.options = part.options[: len(part.options) // 3]
    hub.analysis.chains["demo"] = {"MNQ": old, "MGC": part}
    t0 = time.perf_counter()
    a = launch(client, include_gex=True)
    assert time.perf_counter() - t0 < 20 and all(r["scores"] for r in a["rows"])
    st = {r["inst"]: r for r in a["rows"] if r["horizon"] == 5}
    assert st["MES"]["gex_status"] == "indisponible" and "aucune chaîne" in st["MES"]["gex_reason"]
    assert "volatilités" in st["MNQ"]["gex_reason"] and "3600 s" in st["MNQ"]["gex_reason"] and "couverture" in st["MGC"]["gex_reason"]
    assert len({r["gex_reason"] for r in st.values()}) == 3 and all(r["gex"]["enriched"] is None and r["gex"]["delta"] is None for r in a["rows"])
    assert client.get("/health").json()["cost_eur"] == 0


def one(**kw):
    o = dict(option_id="a", kind="C", strike=100, expiry=T0 + 5 * DAY, multiplier=5, style="american", oi=100, gamma=.02, gamma_unit="per_point", net=-20, vol_at=T0, oi_at=T0 - DAY, net_at=T0)
    return Opt(**{**o, **kw})


def test_37_exposition_brute_et_nette():
    c = Chain("c", "MES", "MES-DEMO", [one()], 100, T0, T0)
    r = compute(c, T0, 100)
    assert r["gross"] == pytest.approx(1000) and r["net"] == pytest.approx(-200)
    c.options = [one(net=None)]
    r = compute(c, T0, 100)
    assert r["gross"] == pytest.approx(1000) and r["net"] is None and r["regime"] is None and r["flip"]["nearest"] is None and "signe" in r["flip"]["reason"]
    c.options = [one(kind="P", net=30)]                               # put acheté : gamma positif
    assert compute(c, T0, 100)["net"] == pytest.approx(300)
    c.options = [one(), one(), one(option_id="b", expiry=T0 - 1), one(option_id="d", gamma_unit="?"), one(option_id="e", oi=float("nan"))]
    r = compute(c, T0, 100)
    assert r["n"] == 1 and r["gross"] == pytest.approx(1000) and r["excluded"] == {"doublon": 1, "expirée": 1, "option américaine sans gamma fiable": 1, "données invalides": 1}
    g, h = black76_gamma(100, 100, .1, .2), 1e-3
    from math import erf, log, sqrt, exp
    N = lambda x: .5 * (1 + erf(x / sqrt(2)))

    def call(F):
        d = (log(F / 100) + .5 * .04 * .1) / (.2 * sqrt(.1)); return F * N(d) - 100 * N(d - .2 * sqrt(.1))
    assert g == pytest.approx((call(100 + .05) - 2 * call(100) + call(100 - .05)) / .05**2, rel=1e-3)      # dérivée seconde numérique


def eu(i, K, net, d=5, iv=.2):
    return Opt(i, "C", K, T0 + d * DAY, 5, "european", 100, iv, 0.0, net=net, vol_at=T0, oi_at=T0 - DAY, net_at=T0)


def test_38_gamma_flip_et_temps(client):
    C = lambda *o: Chain("c", "MES", "MES-DEMO", list(o), 100, T0, T0)
    r = flip(C(eu("a", 98, -50), eu("b", 102, 50)), T0, 100, 5, .25)
    assert len(r["roots"]) == 1 and abs(r["nearest"] - 100) < 1
    f = lambda x: sum(exposure(black76_gamma(x, k, 5 / 365, .2), n, 5, x, True) for k, n in ((98, -50), (102, 50)))
    assert f(r["nearest"] - .25) * f(r["nearest"] + .25) < 0                    # racine à un tick près
    m = flip(C(eu("a", 96, 50, iv=.1), eu("b", 100, -60, iv=.1), eu("c", 104, 50, iv=.1)), T0, 100, 5, .25)
    assert len(m["roots"]) == 2 and m["nearest"] in m["roots"]
    z = flip(C(eu("a", 98, 50), eu("b", 102, 50)), T0, 100, 5, .25)
    assert z["roots"] == [] and z["nearest"] is None and "aucun changement" in z["reason"]
    assert "non recalculables" in flip(C(one()), T0, 100)["reason"]
    # recalculer ne rajeunit pas une entrée, et une publication postérieure reste invisible
    c = C(eu("a", 98, -50), eu("b", 102, 50))
    cfg = effective(default_doc(), "MES")
    s = compute(c, T0 + 300 * SEC, 101)
    assert s["ages_at"]["vol"] == T0 and "300 s" in assess(replace(c, oi_universe=200), T0 + 300 * SEC, cfg, s, True, "")[1]
    c.options.append(replace(eu("n", 100, 500), oi_at=T0 + 60 * SEC))
    assert compute(c, T0, 100)["n"] == 2 and compute(c, T0 + 61 * SEC, 100)["n"] == 3
    a = launch(client)
    client.app.state.hub.analysis.chains["demo"] = {"MES": replace(demo_chain("MES", 6900, a["t_ref"], DEMO_DAY), received_at=a["t_ref"] + MIN)}
    b = launch(client, instruments=["MES"], include_gex=True)
    assert all(r["gex_status"] == "indisponible" and "après l'instant" in r["gex_reason"] for r in b["rows"])


def pair(extra, seed=5):
    """Deux modèles sur les mêmes fenêtres artificielles : sans puis avec la variable supplémentaire."""
    r = np.random.default_rng(seed)
    rows = []
    for d in CAL.trading_days(DEMO_DAY.replace(year=2025, month=1, day=6), 330):
        for j in range(20):
            x = np.r_[r.uniform(-1, 1, 4), r.uniform(.5, 1.5, 2), r.integers(0, 2, 4)].astype(float); g = r.normal()
            z = np.array([1.8 * x[0] + extra * g, -1.8 * x[0] - extra * g, 0]); p = np.exp(z - z.max()); p /= p.sum()
            t = at(d, "10:00") + j * 10 * MIN
            rows.append({"t": t, "end": t + 5 * MIN, "day": str(d), "x": list(x), "g": g, "y": int(r.choice(3, p=p))})
    kw = dict(inst="MES", horizon=5, doc=default_doc(), origin={"fictive": False, "aggressor": "signé", "rights": True})
    return ML.validate(rows, **kw), ML.validate([{**q, "x": q["x"] + [q["g"]]} for q in rows], name="gex", features=ML.FEATURES + ("gex_test",), **kw)


def test_39_selection_des_modeles(client):
    b, e = pair(1.2)
    assert b["eligible"] and e["eligible"] and ML.compare(b, e)[0]
    b2, e2 = pair(0.0)
    ok, why = ML.compare(b2, e2)
    assert not ok and why == "Apport du GEX non démontré"
    assert ML.compare({**b, "eligible": False}, e) == (False, "modèle à six indicateurs non validé")
    assert not ML.compare(b, {**e, "horizon": 30})[0]                            # 5 min ne vaut pas 30 min
    x = [.3, 0, .1, 0, 1, 1, 0, 1, 0, 0]
    kw = dict(doc=default_doc(), day="2027-01-04", sessions_since=1, fictive=False, aggressor="signé")
    p, q = ML.predict(b, x, **kw)[0], ML.predict(e, x + [1.0], **kw)[0]
    assert all(sum(round(v * 10) for v in z["pct"].values()) == 1000 for z in (p, q))
    assert round(sum(q["pct"][s] - p["pct"][s] for s in ML.SCEN), 6) == 0 and q["pct"]["hausse"] > p["pct"]["hausse"]
    c = client.app.state.hub.common; c.model_put(b); c.model_put(e)
    client.post("/gex/demo")
    for r in launch(client, include_gex=True)["rows"]:
        assert r["probabilities"] is None and r["gex_status"] == "informatif" and not r["gex_used_in_model"]


def test_40_desactivation_pendant_une_analyse_lente(client):
    hub = client.app.state.hub
    client.post("/bot/start", json={}); client.post("/gex/demo")
    client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:22")})
    s0 = client.get("/state").json(); g0 = client.get("/conditions?inst=MES").json()["gates"]
    hub.analysis.gex_delay = .4
    i = client.post("/analyses", json={"include_gex": True}).json()["id"]
    time.sleep(.15)
    r = client.post(f"/analyses/{i}/gex", json={"include_gex": False}).json()
    assert all(x["gex_status"] == "exclu" for x in r["rows"])
    time.sleep(1.8)
    r = client.get(f"/analyses/{i}").json()
    assert r["include_gex"] is False and all(x["gex"] is None if "gex" in x else True for x in r["rows"])
    hub.analysis.gex_delay = None
    client.post(f"/analyses/{i}/gex", json={"include_gex": True})
    for _ in range(100):
        r = client.get(f"/analyses/{i}").json()
        if all(x["gex_status"] != "en attente" for x in r["rows"]):
            break
        time.sleep(.02)
    assert all(x["gex_status"] == "informatif" for x in r["rows"])
    a = launch(client, include_gex=True)
    s1 = client.get("/state").json()
    assert (s1["orders"], s1["positions"], s1["risk"]) == (s0["orders"], s0["positions"], s0["risk"]) and s1["insts"]["MES"]["macro"]["blocked"]
    assert client.get("/conditions?inst=MES").json()["gates"] == g0
    csv = client.get("/analyses/export?fmt=csv").text
    assert "gex_statut" in csv.splitlines()[0] and "informatif" in csv
    J = client.get("/analyses/export?fmt=json").json()
    x = next(q for q in J if q["id"] == a["id"])["rows"][0]
    assert x["gex_requested"] and x["gex_status"] == "informatif" and x["gex_used_in_model"] is False and x["gex"]["ages"] and x["gex"]["coverage"] is not None


def test_bac_a_sable_isole(client):
    """Une hypothèse manuelle donne un net et un Flip supposés, sans changer ni la chaîne, ni les niveaux, ni l'analyse, ni les ordres."""
    from macroflow.gex.core import sandbox, Chain, Opt
    t = at(DEMO_DAY, "10:00")
    c = Chain("T", "MES", "MES-DEMO", [Opt("a", "C", 100, t + 86400 * SEC, 5, oi=100, gamma=.02, gamma_unit="per_point", iv=None, oi_at=t, vol_at=t)], 100.0, t, t)
    x = sandbox(c, t, 100.0, 5, .25, -.2, 1)
    assert round(x["gross"], 6) == 1000 and round(x["net"], 6) == -200 and x["used"] is False and x["label"] == "HYPOTHÈSE MANUELLE" and c.options[0].net is None      # la chaîne d'origine garde un signe inconnu
    assert client.post("/gex/sandbox", json={"inst": "MES", "call_share": 1, "put_share": -1}).status_code == 400          # aucune chaîne chargée
    client.post("/gex/demo"); g = lambda: client.get("/gex?inst=MES").json()
    aid = launch(client, include_gex=True)["id"]
    A, G, S = client.get(f"/analyses/{aid}").json(), g(), client.get("/state").json()
    b = client.post("/gex/sandbox", json={"inst": "MES", "call_share": 1, "put_share": -1}).json()
    assert b["ok"] and b["net"] != G["snapshot"]["net"] and b["flip"]["curve"]
    B = client.get(f"/analyses/{aid}").json(); A.pop("elapsed_ms"), B.pop("elapsed_ms")
    assert g() == G and B == A and client.get("/state").json()["orders"] == S["orders"]
    assert client.post("/gex/sandbox", json={"inst": "MES", "call_share": 2, "put_share": 0}).status_code == 422
