"""GEX intégré de bout en bout, macro importée, analyse bloquée, canaux, études du laboratoire."""
import json, time
from dataclasses import replace
from datetime import date
import numpy as np
import pytest
from helpers import *
from test_28_34_analyse import launch, wait
from test_50_complements import upload, imp, SYM, parquet_demo          # noqa: F401
from macroflow.adapters import export as EX
from macroflow.analysis import model as ML
from macroflow.gex.core import demo_chain, as_of, compute
from macroflow.timeutil import iso


def job(c, r, s=160):
    assert r.status_code == 200, r.text
    i = r.json()["id"]
    for _ in range(int(s * 5)):
        j = c.get(f"/backtests/{i}").json()
        if j["status"] != "en cours":
            assert j["status"] == "terminé", j["error"]
            return j
        time.sleep(.2)
    raise AssertionError("tâche trop longue")


def fitted(horizon, gex, doc, seed=5):
    """Modèle ARTIFICIEL isolé, terminé avant la séance rejouée. Sert à vérifier le chemin, pas un marché."""
    r = np.random.default_rng(seed)
    rows = []
    for d in CAL.trading_days(date(2024, 9, 3), 330):
        for j in range(12):
            x = np.r_[r.uniform(-1, 1, 4), r.uniform(.5, 1.5, 2), r.integers(0, 2, 4)].astype(float); g = r.normal(0, 1, 6)
            z = np.array([1.5 * x[0] + .8 * g[0], -1.5 * x[0] - .8 * g[0], 0]); p = np.exp(z - z.max()); p /= p.sum()
            t = at(d, "10:00") + j * 30 * MIN
            rows.append({"t": t, "end": t + horizon * MIN, "day": str(d), "x": list(x) + (list(g * [.2, 8, 10, 10, .3, .1]) if gex else []), "y": int(r.choice(3, p=p))})
    return ML.validate(rows, inst="MES", horizon=horizon, doc=doc, origin={"fictive": False, "aggressor": "signé", "rights": True}, **(dict(name="gex", features=ML.FEATURES + ML.GEX_FEATURES) if gex else {}))


def test_gex_integre_de_bout_en_bout(client, parquet_demo):
    """Avec des données déclarées réelles, signées, à jour et deux modèles validés : trois colonnes, écarts en points, total 100 %."""
    a = imp(client, parquet_demo / "transactions.parquet", "reel", contracts={"MES-DEMO": {"month": "2026-06", "last_trade": "2026-06-18"}}, calendar={"rules": True})["dataset"]
    a = imp(client, parquet_demo / "cotations.parquet", "reel", dataset=a["id"])["dataset"]
    client.post("/replay", json={"mode": "replay", "action": "load", "source": {"type": "dataset", "key": a["id"], "day": str(DEMO_DAY)}})
    s = client.post("/replay", json={"mode": "replay", "action": "seek", "t": at(DEMO_DAY, "10:15") + 200_000}).json()
    hub = client.app.state.hub; doc = hub.rts["replay"].eng.doc
    r0 = launch(client, mode="replay")["rows"]
    assert all(r["probabilities"] is None and "aucun modèle" in r["probabilities_reason"] for r in r0)
    for g in (False, True):
        m = fitted(5, g, doc); assert m["eligible"], m["reasons"]
        hub.common.model_put(m)
    ch = demo_chain("MES", s["insts"]["MES"]["last"], s["now"], DEMO_DAY)
    ch.fictive = False
    ch.options = [replace(o, net_at=s["now"], vol_at=s["now"]) for o in ch.options]
    hub.analysis.chains["replay"] = {"MES": ch}
    R = {r["horizon"]: r for r in launch(client, mode="replay", include_gex=True)["rows"]}
    x = R[5]
    assert x["gex_status"] == "intégré" and x["gex_used_in_model"] and x["probabilities"], (x["gex_reason"], x["probabilities_reason"], x["quality"])
    p, q, d = x["probabilities"]["pct"], x["gex"]["enriched"]["pct"], x["gex"]["delta"]
    assert all(sum(round(v * 10) for v in z.values()) == 1000 for z in (p, q)) and all(d[k] == round(q[k] - p[k], 1) for k in p)
    assert R[30]["gex_status"] == "informatif" and R[30]["probabilities"] is None                # 5 min éligible, 30 min non
    off = {r["horizon"]: r for r in launch(client, mode="replay")["rows"]}
    assert off[5]["probabilities"] == x["probabilities"] and off[5]["scores"] == x["scores"] and off[5]["gex_status"] == "exclu"
    ch.options = [replace(o, vol_at=s["now"] - 120 * SEC) for o in ch.options]                      # volatilités vieilles de deux minutes
    x = launch(client, mode="replay", include_gex=True, horizons=[5])["rows"][0]
    assert x["gex_status"] == "informatif" and "volatilités" in x["gex_reason"] and x["gex"]["enriched"] is None
    # sans calendrier macro, le filtre strict ne prétend pas avoir vérifié la période
    g = {c["key"]: c for c in client.get("/conditions?inst=MES&mode=replay").json()["gates"]}
    assert not g["macro"]["ok"] and "aucun calendrier" in g["macro"]["value"]


def test_macro_csv_attachee_a_un_jeu(client, parquet_demo, tmp_path):
    """Calendrier historique attaché à un jeu : utilisé par ce replay et par lui seul."""
    a = imp(client, parquet_demo / "transactions.parquet", "macro", fictive=True)["dataset"]
    H = "event_id;family;title;scheduled;timezone;kind;unit;previous;consensus;consensus_at;value;official_at;received_at"
    f = tmp_path / "macro.csv"
    f.write_text("\n".join([H, "c1;CPI;CPI;2026-03-17T10:00;America/New_York;major;%;0,2;0,3;2026-03-16T12:00;0,4;2026-03-17T10:00:00;2026-03-17T10:00:02",
                            "c2;NFP;Emploi;2026-03-17T11:00;America/New_York;major;emplois;1;2;;3;;", "c3;X;Autre;2026-03-17T12:00;America/New_York;enorme;%;;;;;;", "c4;PPI;PPI;2026-03-17T13:00;America/New_York;high;%;0.1;;;0.2;;"]))
    r = client.post(f"/macro/import?token={upload(client, f)['token']}&dataset={a['id']}").json()
    assert r["ok"] and r["count"] == 2 and [e["line"] for e in r["errors"]] == [3, 4] and "sans heure de réception" in r["note"]
    client.post("/replay", json={"mode": "replay", "action": "load", "source": {"type": "dataset", "key": a["id"], "day": str(DEMO_DAY)}})
    client.post("/replay", json={"mode": "replay", "action": "seek", "t": at(DEMO_DAY, "10:05")})
    c = client.get("/macro/calendar?mode=replay").json()
    e = next(x for x in c["events"] if x["event_id"] == "c1")
    assert c["known"] and e["surprise"] == pytest.approx(.1) and c["status"]["MES"]["blocked"] and e["displayed_at"] >= e["received_at"]
    assert client.get("/macro/calendar").json()["events"][0]["event_id"].startswith("DEMO")          # la démo n'est pas contaminée


def test_series_importees(client, tmp_path):
    """Séries au modèle CSV et tableau au format du BEA ; lignes invalides citées."""
    f = tmp_path / "bea.csv"; f.write_text('"Table 2.8.7. Percent Change"\n"[Percent]"\nLine,,2026,2026\n,,"JAN","FEB"\n1,PCE,0.3,0.4\n26,PCE hors alimentation,0.2,---\n')
    t = upload(client, f)["token"]
    p = client.post(f"/macro/import-series?token={t}").json()
    assert p["kind"] == "bea" and [x["line"] for x in p["lines"]] == [1, 26] and p["lines"][0]["last"] == {"period": "2026-02", "value": .4}
    r = client.post(f"/macro/import-series?token={t}&lines=1&theme=inflation").json()
    i = next(iter(r["imported"]))
    s = client.get(f"/macro/series?ids={i}").json()
    assert next(x for x in s["available"] if x["id"] == i)["unit"] == "%" and [v["value"] for v in s["data"][i]] == [.3, .4]


def test_allocations_chomage_par_fichier(client, tmp_path):
    """CSV « une date, une colonne par série » : allocations chômage reconnues, case vide jamais remplacée, ligne illisible citée, série retirée des indisponibles."""
    f = tmp_path / "ICSA.csv"; f.write_text("observation_date,ICSA,AUTRE\n2026-12-05,221000,1.5\n2026-12-12,.,1.6\n2026-12-19,224000,\n")
    t = upload(client, f)["token"]; p = client.post(f"/macro/import-series?token={t}").json(); assert p["kind"] == "columns" and [(x["label"][:18], x["n"], x["unit"]) for x in p["lines"]] == [("Demandes initiales", 2, "demandes par semaine"), ("AUTRE", 2, "unité non indiquée")]
    assert any("allocations" in x["label"] for x in client.get("/macro/series").json()["unavailable"]) and client.post(f"/macro/import-series?token={t}&lines=1").json()["imported"] == {"ICSA": 2}
    s = client.get("/macro/series?ids=ICSA").json(); assert [(x["period"], x["value"]) for x in s["data"]["ICSA"]] == [("2026-12-05", 221000), ("2026-12-19", 224000)] and not any("allocations" in x["label"] for x in s["unavailable"])
    f.write_text("observation_date,ICSA\n2026-12-05,221000\nhier,3\n"); r = client.post(f"/macro/import-series?token={upload(client, f)['token']}"); assert r.status_code == 400 and r.json()["error"].startswith("ligne 3")


def test_actualisation_impossible(client):
    """Flux interrompu ou donnée périmée : aucun nouveau score, l'ancien résultat reste daté."""
    client.post("/replay", json={"action": "load", "source": {"type": "scenario", "key": "coupure"}})
    client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:08")}); a = launch(client)
    client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:10")}); b = launch(client)
    r = {x["inst"]: x for x in b["rows"] if x["horizon"] == 5}
    assert r["MES"]["status"] == "bloqué" and r["MES"]["scores"] is None and "flux déconnecté" in r["MES"]["text"] and len(r["MES"]["indicators"]) == 6
    old = next(x for x in a["rows"] if x["inst"] == "MES" and x["horizon"] == 5)
    assert r["MES"]["previous"]["scores"] == old["scores"] and r["MES"]["previous"]["t_ref"] == a["t_ref"]
    assert r["MNQ"]["status"] == "ok" and r["MGC"]["scores"]


def test_canaux_separes_et_analyse_en_direct(client):
    """Canaux market, macro, risk et health distincts ; progression de l'analyse sur son propre canal."""
    hub = client.app.state.hub
    with client.websocket_connect("/stream?mode=demo&channels=risk") as ws:
        assert ws.receive_json()["ch"] == "snapshot"
        client.post("/bot/start", json={})
        m = ws.receive_json()
        assert m["ch"] == "risk" and m["d"]["bot"]["running"] and any("démarré" in j["msg"] for j in m["journal"])
        client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:05")})
        got = [ws.receive_json()["ch"]]
        assert set(got) == {"risk"}
    hub.analysis.delay = lambda i, h: .05
    i = client.post("/analyses", json={}).json()["id"]
    n = []
    with client.websocket_connect(f"/stream/analysis?id={i}") as ws:
        while not n or n[-1]["status"] == "en cours":
            n.append(ws.receive_json())
    assert n[-1]["status"] == "terminée" and len(n[-1]["rows"]) == 6 and [x["stage"] for x in n] == sorted(x["stage"] for x in n)
    with client.websocket_connect("/stream?mode=demo") as ws:
        ws.receive_json()
        client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:21")})
        seen = set()
        while not {"macro", "market", "risk"} <= seen:
            seen.add(ws.receive_json()["ch"])
        ws.send_json({"type": "ping", "c0": 1}); 
        while ws.receive_json()["ch"] != "pong":
            pass


def test_gex_releves_successifs_et_cadences(client):
    """Relevés d'options successifs : chaque instant n'utilise que ce qui était disponible ; cadences des strikes et des niveaux."""
    t = at(DEMO_DAY, "10:00")
    c = demo_chain("MES", 6900, t, DEMO_DAY)
    c.options += [replace(o, vol_at=t + 60 * SEC, iv=o.iv * 1.5) for o in c.options]
    assert len(as_of(c, t).options) == len(c.options) and compute(c, t, 6900)["excluded"] == {"publiée après l'instant étudié": 210}
    a, b = compute(c, t, 6900), compute(c, t + 61 * SEC, 6900)
    assert a["n"] == b["n"] == 210 and b["excluded"] == {} and b["ages_at"]["vol"] == t + 60 * SEC and a["gross"] != b["gross"]
    client.post("/gex/demo")
    g = client.get("/gex?inst=MES").json(); n0 = g["now"]
    client.post("/replay", json={"action": "seek", "t": n0 + 6 * SEC}); h = client.get("/gex?inst=MES").json()["snapshot"]
    assert h["t"] == n0 + 6 * SEC and h["levels_t"] == n0                          # expositions à 5 s, niveaux à 10 s
    client.post("/replay", json={"action": "seek", "t": n0 + 11 * SEC}); g = client.get("/gex?inst=MES").json()
    assert g["snapshot"]["levels_t"] == n0 + 11 * SEC and [x["t"] for x in g["history"]] == [n0, n0 + 11 * SEC]
    assert g["snapshot"]["cats"]["dte0"]["gross"] + g["snapshot"]["cats"]["other"]["gross"] == pytest.approx(g["snapshot"]["gross"]) and set(g["snapshot"]["flip"]["sensitivity"]) == {"vol_-10%", "vol_+10%"}


def test_derive_des_modeles():
    """Un modèle dont les prévisions réalisées se dégradent est suspendu."""
    m = {"brier": .5}
    good, bad = ({"hausse": .8, "baisse": .1, "range": .1}, "hausse"), ({"hausse": .8, "baisse": .1, "range": .1}, "baisse")
    assert ML.realized_drift(m, [bad] * 29) == "" and ML.realized_drift(m, [good] * 40) == "" and "dérive" in ML.realized_drift(m, [bad] * 40)


def test_etude_macro_et_reactions(client):
    """Étude avec et sans filtre macro ; réactions regroupées par famille d'annonce et signe de surprise."""
    j = job(client, client.post("/backtests", json={"plan": "macro", "sessions": 6, "roots": ["MES"]}))
    m = j["macro"]
    assert m["net_effect"] == -(m["avoided"] + m["missed"]) and m["refused"] == len(m["trades"]) and sum(g["refused"] for g in m["groups"]) == m["refused"] and m["weak"] == (m["refused"] < 10)
    off, on = j["results"][0], j["results"][1]
    assert off["metrics"]["net"] - on["metrics"]["net"] == m["avoided"] + m["missed"]                # effet isolé rapproché au centime
    s = job(client, client.post("/backtests", json={"plan": "study", "sessions": 10}))["results"]
    assert s["events"] >= 1 and s["fictive"] and all(r["weak"] == (r["n"] < 10) and r["h"] in (1, 5, 30, 60, 300, 900, 3600) for r in s["rows"])


def test_validation_glissante_et_test_final_scelle(client):
    """Validation glissante placée avant le test final ; profondeur insuffisante signalée."""
    r = client.post("/backtests", json={"plan": "walkforward", "sessions": 20})
    assert r.status_code == 400 and "Profondeur insuffisante" in r.json()["error"] and "100" in r.json()["error"]
    j = job(client, client.post("/backtests", json={"plan": "walkforward", "sessions": 13, "roots": ["MES"], "train": 5, "test": 5}))
    w = j["windows"]
    assert len(w) == 1 and w[0]["train"]["to"] < w[0]["test"]["from"] and j["results"][0]["days"][0] == w[0]["test"]["from"] and j["variants_tried"] == 4


def test_optimisation_puis_ouverture_unique(client):
    """Optimisation sur développement et validation ; test final ouvert une seule fois."""
    j = job(client, client.post("/backtests", json={"plan": "optimize", "sessions": 10, "roots": ["MES"]}))
    s = j["split"]
    assert s["sealed"] and s["dev"][1] < s["val"][0] and s["val"][1] < s["test"][0] and j["variants_tried"] == 12 and j.get("test") is None
    assert all(r["days"][-1] <= s["dev"][1] for r in j["results"]) and all(s["val"][0] <= r["days"][0] and r["days"][-1] <= s["val"][1] for r in j["validation"])
    assert client.post(f"/backtests/{j['id']}/open-test", json={}).json()["ok"]
    assert client.post(f"/backtests/{j['id']}/open-test", json={}).status_code == 400
    for _ in range(300):
        t = client.get(f"/backtests/{j['id']}").json()
        if isinstance(t["test"], dict):
            break
        time.sleep(.2)
    assert t["test"]["days"][0] == s["test"][0] and t["split"]["sealed"] is False and t["test_opened_at"]


def test_modele_enrichi_sur_donnees_fictives(client):
    """La chaîne complète tourne, puis refuse : une démonstration ne valide aucune probabilité."""
    j = job(client, client.post("/models/validate", json={"sessions": 12, "include_gex": True, "instruments": ["MES"], "horizons": [30]}))
    assert {r["name"] for r in j["results"]} == {"base", "gex"} and not any(r["eligible"] for r in j["results"]) and all(any("fictives" in x for x in r["reasons"]) for r in j["results"] if r["brier"])
    assert j["comparisons"][0]["ok"] is False and len({tuple(r["n"]) for r in j["results"]}) == 1
