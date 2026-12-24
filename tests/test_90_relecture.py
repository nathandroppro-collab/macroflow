"""Points ajoutés à la relecture du cahier des charges : horizons, liste macro, épuisement, exécutions, échéances, référentiel, sources."""
import json
from datetime import date, timedelta
import pytest
from helpers import *
from test_28_34_analyse import launch
from test_60_analyses_et_etudes import job
from macroflow.adapters.scenarios import macro_demo
from macroflow.backtest import runner as R
from macroflow.config import ConfigError
from macroflow.engine.factory import run, scenario_engine
from macroflow.indicators import core as I
from macroflow.instruments import Contract, eligibility, select_contract
from macroflow.macro_calendar.model import MacroBook
from macroflow.macro_releases import sources as MS
from macroflow.timeutil import hm


def test_horizons_reglables_dans_l_atelier(client):
    """La durée projetée se règle séparément des barres lues : échéance, titre, bande et résultat suivent ; les scores ne bougent pas."""
    a = launch(client)
    assert {r["minutes"] for r in a["rows"]} == {5, 30} and client.get("/state").json()["horizons"] == {"5": 5, "30": 30}
    client.post("/configs", json={"doc": with_values(default_doc(), horizon_scalp=3, horizon_day=45)})
    client.post("/replay", json={"action": "reset"}); b = launch(client)
    A, B = ({(r["inst"], r["horizon"]): r for r in x["rows"]} for x in (a, b))
    for k, r in B.items():
        n = 3 if k[1] == 5 else 45
        assert r["minutes"] == n and r["horizon_name"].endswith(f"{n} min") and r["end_time"] - r["p0_time"] == n * MIN and r["scores"] == A[k]["scores"] and r["band"] == A[k]["band"]
        assert r["spread"] == 1 and r["spread_max"] >= 1
    assert all("45 min" in x for x in b["notes"].values())
    s = client.post("/replay", json={"action": "seek", "t": b["t_ref"] + 4 * MIN}).json()
    o = client.get(f"/analyses?mode=demo").json()[0]["rows"]
    assert all(r["outcome"]["class"] for r in o if r["minutes"] == 3) and all(r["outcome"] is None for r in o if r["minutes"] == 45) and s
    q = client.get("/analysis-quality").json()["rows"]; assert {x["horizon"] for x in q} == {3}
    with pytest.raises(ConfigError):
        with_values(default_doc(), horizon_scalp=0)


def test_liste_macro_personnalisee_par_actif():
    """Une annonce secondaire ajoutée pour le MGC ne suspend que le MGC ; une annonce retirée du MNQ ne suspend plus que les deux autres."""
    d = with_values(with_values(default_doc(), "MGC", macro_add="stocks"), "MNQ", macro_skip="IPC mensuel")
    b = MacroBook(macro_demo()); b.advance(at(DEMO_DAY, "10:21"))
    f = lambda r, t: b.status(r, at(DEMO_DAY, t), effective(d, r))
    assert [f(r, "10:25")["blocked"] for r in ROOTS] == [True, False, True]
    b.advance(at(DEMO_DAY, "11:12"))
    assert [f(r, "11:12")["blocked"] for r in ROOTS] == [False, False, True] and "Stocks" in f("MGC", "11:12")["reason"]
    assert effective(d, "MGC").macro_add == "STOCKS"
    with pytest.raises(ConfigError):
        with_values(default_doc(), macro_add="<script>")


def test_liste_macro_appliquee_au_bot(client):
    """La fenêtre affichée au calendrier est celle de chaque actif, et le moteur bloque le seul actif concerné."""
    client.post("/configs", json={"doc": with_values(default_doc(), "MGC", macro_add="STOCKS")}); client.post("/replay", json={"action": "reset"})
    client.post("/bot/start", json={}); s = client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "11:12")}).json()
    assert [s["insts"][r]["macro"]["blocked"] for r in ROOTS] == [False, False, True]
    e = next(x for x in client.get("/macro/calendar").json()["events"] if x["event_id"] == "DEMO-STOCKS")
    assert e["windows"]["MES"] is None and hm(e["windows"]["MGC"]["start"]) == "11:10" and e["unit"] == "%" and e["source"]


def test_epuisement_du_footprint():
    """Rangée extrême presque vide face aux trois voisines, clôture en deçà : signalé au sommet comme au creux, jamais au score."""
    top = {103: [2, 5, 0], 102: [40, 30, 0], 101: [50, 40, 0], 100: [30, 45, 0], 99: [10, 40, 0]}
    assert I.exhaustion(top, 1, 25, 10, 101) == (True, False)                       # 2 <= 25 % de 40
    assert I.exhaustion(top, 1, 25, 10, 103) == (False, False)                      # clôture au sommet : l'élan n'est pas éteint
    assert I.exhaustion({**top, 103: [11, 5, 0]}, 1, 25, 10, 101) == (False, False)
    mir = {206 - p: [s, b, u] for p, (b, s, u) in top.items()}
    assert I.exhaustion(mir, 1, 25, 10, 105) == (False, True) and I.exhaustion({1: [1, 1, 0]}, 1, 25, 1, 1) == (False, False)
    a, ev = scenario_engine("demo"); a.command("start"); run(a, ev, at(DEMO_DAY, "10:30"))
    b, _ = scenario_engine("demo", with_values(default_doc(), exhaust_pct=90.0)); b.command("start"); run(b, ev, at(DEMO_DAY, "10:30"))
    n = lambda e: sum(m.ex_hi + m.ex_lo for s in e.states.values() for m in s.cur.minutes)
    assert n(b) > n(a) > 0 and [(s.signal_id, s.status) for s in a.signals] == [(s.signal_id, s.status) for s in b.signals]


def test_executions_identifiees_et_transactions_distinctes(client):
    """Chaque exécution porte un identifiant unique, rattaché à son ordre et à son trade ; la bande des transactions de marché en est séparée."""
    client.post("/bot/start", json={}); s = client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:12")}).json()
    X, O = client.get("/executions").json(), {o["order_id"]: o for o in client.get("/orders").json()}
    assert len(X) >= 3 and len({x["exec_id"] for x in X}) == len(X) and all(x["exec_id"].startswith(x["order_id"] + ":F") and x["trade_id"] and x["fee"] == 100 * x["qty"] for x in X)
    assert all(sum(x["qty"] for x in X if x["order_id"] == i) == sum(f[2] for f in o["fills"]) for i, o in O.items())
    p = s["positions"][0]
    assert p["fees"] == sum(x["fee"] for x in X if x["trade_id"] == p["trade_id"]) and p["risk_open"] >= 0 and p["notional"] == pytest.approx(p["qty"] * s["insts"]["MES"]["bid"] * 500, rel=1e-3)
    t = client.get("/tape?inst=MES&n=50").json(); big = client.get("/tape?inst=MES&n=50&least=20").json()["rows"]
    assert len(t["rows"]) == 50 and [r[0] for r in t["rows"]] == sorted((r[0] for r in t["rows"]), reverse=True) and t["rows"][0][0] <= s["now"] and {r[3] for r in t["rows"]} <= {1, -1, 0} and all(r[2] >= 20 for r in big)
    c = client.get("/exports/executions?fmt=csv").text; assert c.lstrip("\ufeff").startswith("execution;ordre;trade") and X[0]["exec_id"] in c
    b = client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:01")}).json(); client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:12")})
    assert b["positions"] == [] and client.get("/executions").json() == X                      # relecture : mêmes identifiants


def test_echeances_admissibles_listees():
    """Chaque échéance est listée avec ses jours restants et son motif ; la sélection n'en retient que d'admissibles."""
    days = [date(2026, 3, 2) + timedelta(i) for i in range(120) if (date(2026, 3, 2) + timedelta(i)).weekday() < 5]
    mk = lambda i, m, lt, fn=None: Contract(i, "MGC", m, lt, fn)
    a, b, c = mk("MGCJ6", "2026-04", date(2026, 4, 28), date(2026, 3, 31)), mk("MGCM6", "2026-06", date(2026, 6, 26), date(2026, 5, 29)), mk("MGCQ6", "2026-08", None)
    d = date(2026, 3, 26)
    assert eligibility(a, d, days) == (False, 3, "à moins de 5 jours de marché de sa date limite")
    ok, left, why = eligibility(b, d, days); assert ok and left > 40 and why == "admissible"
    assert eligibility(c, d, days)[0] is False and "dernière date" in eligibility(c, d, days)[2]
    assert eligibility(a, date(2026, 3, 3), days, current=b)[2] == "antérieure à l'échéance en cours"
    r = select_contract(a, [a, b, c], d, days, {}); assert r.contract is b and r.forced
    assert select_contract(b, [a, c], date(2026, 3, 3), days, {}).contract is None


def test_fiche_des_contrats(client):
    """Référentiel affiché : place, devise, incréments, valeurs, dates limites, séance, frais supposés, provenance, retard et droits."""
    F = {x["root"]: x for x in client.get("/instruments").json()}
    assert [(F[r]["tick"], F[r]["tick_usd"], F[r]["point_usd"], F[r]["venue"], F[r]["currency"], F[r]["qty_step"]) for r in ROOTS] == [(.25, 1.25, 5, "CME", "USD", 1), (.25, .5, 2, "CME", "USD", 1), (.1, 1, 10, "COMEX", "USD", 1)]
    assert F["MGC"]["first_notice"] and not F["MES"]["first_notice"] and all(x["contract"].endswith("-DEMO") and x["rights"] == "données fictives" and x["missing"] == [] and x["fee_side_usd"] == 1 and x["margin_usd"] == 3000 for x in F.values())
    assert F["MGC"]["session"] == ["08:20", "13:30"] and F["MGC"]["timezone"] == "America/New_York"


def test_publication_et_reception_en_retard():
    """Réception retardée : heure officielle inchangée. Publication retardée : les deux glissent. Rien n'est connu avant."""
    m = macro_demo(); r = next(x for x in m if x[2] == "release" and x[1] == "DEMO-IPC")
    g = lambda **k: next(x for x in R.shift_macro(m, k) if x[2] == "release" and x[1] == "DEMO-IPC")
    a, b = g(macro_delay_s=180), g(macro_late_s=120)
    assert a[0] - r[0] == 180 * SEC and a[3]["official_at"] == r[3]["official_at"] and b[0] - r[0] == 120 * SEC == b[3]["official_at"] - r[3]["official_at"]
    assert R.shift_macro(m, {}) is m and [x for x in R.shift_macro(m, {"macro_late_s": 120}) if x[2] != "release"] == [x for x in m if x[2] != "release"]
    P = R.plan_macro(R.spec()); assert [x.get("macro_late_s") for x in P if "publication retardée" in x["label"]] == [120]


def test_bls_en_une_requete(tmp_path):
    """Toutes les séries du BLS tiennent en un appel ; une série vide est nommée, une série inconnue refusée."""
    from macroflow.storage.db import CommonDB
    calls, k = [], list(MS.SERIES)
    ser = lambda ids: json.dumps({"status": "REQUEST_SUCCEEDED", "message": [], "Results": {"series": [{"seriesID": i, "data": [{"year": "2026", "period": f"M{n:02d}", "periodName": "x", "value": str(100 + n), "footnotes": [{}]} for n in (2, 1)] if i != k[-1] else []} for i in ids]}}).encode()
    f = MS.Fetcher(tmp_path / "s", transport=lambda u, h, b=None: calls.append((u, h, b)) or (200, {}, ser(b["seriesid"])))
    db = CommonDB(tmp_path / "c.sqlite"); r = MS.sync(f, db, only=["bls_api"])[0]
    assert r["ok"] and len(calls) == 1 and calls[0][2]["seriesid"] == k and int(calls[0][2]["endyear"]) - int(calls[0][2]["startyear"]) == 6 and calls[0][1]["Content-Type"] == "application/json"
    assert r["message"].startswith(f"{2 * (len(k) - 1)} valeurs") and MS.SERIES[k[-1]][0] in r["message"] and [x["value"] for x in db.series_get(k[0])] == [101, 102]
    g = MS.Fetcher(tmp_path / "t", transport=lambda u, h, b=None: (200, {}, ser(["ZZZ"])))
    assert "série inattendue ZZZ" in MS.sync(g, db, only=["bls_api"])[0]["message"]


def test_etude_macro_complete(client):
    """Apport du filtre : glissement et drawdown avant et après, groupes par gestion, variante de publication en retard."""
    j = job(client, client.post("/backtests", json={"plan": "macro", "sessions": 6, "roots": ["MES", "MGC"]}))
    m = j["macro"]; assert [len(m[k]) for k in ("slippage", "drawdown", "net")] == [2, 2, 2] and m["net"][1] - m["net"][0] == m["net_effect"]
    assert any("publication retardée" in r["label"] for r in j["results"]) and all(set(r["breakdown"]["inst"]) <= {"MES", "MGC"} for r in j["results"])


# --- Laboratoire, résumé du matin, fichiers de la Réserve fédérale ------------------------------------------------
def fed_zip(p, name="H15", body=None, member=None):
    """Fichier minimal au format des pages H.15, G.17 et H.10, valeurs inventées pour le test."""
    import zipfile
    obs = lambda L: "".join(f'<frb:Obs OBS_STATUS="{s}" OBS_VALUE="{v}" TIME_PERIOD="{t}" />' for t, v, s in L)
    ser = lambda n, L: f'<kf:Series CURRENCY="NA" FREQ="9" SERIES_NAME="{n}" UNIT="x" UNIT_MULT="1"><frb:Annotations/>{obs(L)}</kf:Series>'
    x = body or ser("RIFSPFF_N.WW", [("2026-12-16", "9.99", "A")]) + ser("RIFSPFF_N.B", [("1999-01-04", "5.00", "A"), ("2026-12-21", "4.10", "A"), ("2026-12-22", "-9999", "ND"), ("2026-12-23", "4.20", "A")]) + ser("IP.B50001.S", [("2025-11-30", "100", "A"), ("2026-10-31", "101", "A"), ("2026-11-30", "102.01", "A")])
    with zipfile.ZipFile(p, "w") as z:
        z.writestr(member or f"{name}_data.xml", f"<message:Header><message:Name>H.15 Selected Interest Rates</message:Name><message:Prepared>2026-12-23T16:40:02</message:Prepared></message:Header>{x}")
        z.writestr("frb_common.xsd", "<x/>")
    return p


def test_fichier_xml_de_la_reserve_federale(client, tmp_path):
    """Séries reconnues par leur identifiant exact, valeurs absentes écartées, mois normalisés, import en deux temps, série retirée des manques."""
    from macroflow.economic_series.series import parse_fed
    p = fed_zip(tmp_path / "FRB_H15.zip"); t = parse_fed(p)
    a, b = t["lines"]
    assert a["id"] == "FED_RIFSPFF_N.B" and [(r["period"], r["value"]) for r in a["rows"]] == [("2026-12-21", 4.1), ("2026-12-23", 4.2)] and a["theme"] == "Fed"
    assert [r["period"] for r in b["rows"]] == ["2025-11", "2026-10", "2026-11"] and "2026-12-23" in t["unit"]
    miss = lambda: {x["label"] for x in client.get("/macro/series").json()["unavailable"]}
    assert "Production industrielle" in miss()
    v = client.post("/imports/validate", files={"file": ("FRB_h15_xml.zip", p.read_bytes())}).json(); assert v["kind"] == "fed"
    s = client.post(f"/macro/import-series?token={v['token']}").json(); assert s["kind"] == "fed" and [x["n"] for x in s["lines"]] == [2, 3] and s["lines"][0]["unit"] == "%"
    r = client.post(f"/macro/import-series?token={v['token']}&lines=2").json(); assert r["imported"] == {"FED_IP.B50001.S": 3}
    q = client.get("/macro/series?ids=FED_IP.B50001.S&how=mensuel").json(); assert q["data"]["FED_IP.B50001.S"] == [{"period": "2026-11", "value": 1.0}]
    m = next(x for x in q["available"] if x["id"] == "FED_IP.B50001.S"); assert m["theme"] == "activité" and q["applied"]["FED_IP.B50001.S"] == {"how": "mensuel", "points": False} and m["link"].endswith("/releases/g17/") and "Production industrielle" not in miss()
    for bad in (dict(member="../x.xml"), dict(body="<vide/>")):
        with pytest.raises(ValueError):
            parse_fed(fed_zip(tmp_path / "b.zip", **bad))
    (tmp_path / "c.zip").write_bytes(b"PK pas un zip")
    with pytest.raises(ValueError, match="illisible"):
        parse_fed(tmp_path / "c.zip")


def test_resume_du_matin_sans_invention(tmp_path):
    """Annonces du jour, créneaux par actif, variations nommées, révisions, manques déclarés. Aucune phrase sans donnée reçue."""
    from macroflow.macro_calendar.morning import morning
    from macroflow.storage.db import CommonDB
    db, day = CommonDB(tmp_path / "c.sqlite"), date(2026, 12, 10)
    cfg = lambda **k: {r: effective(with_values(default_doc(), **k), r) for r in ROOTS}
    now = at(day, "07:00"); v = morning(db, cfg(), now)
    assert v["sections"] == [] and v["missing"] == ["calendrier public", "séries du BLS", "taux du Trésor", "fourchette cible de la Fed", "message officiel récent"]
    ev = lambda u, t, d, h, **k: {"uid": u, "title": t, "scheduled": at(d, h), "precision": "minute", "status": "prévu", **k}
    db.calendar_put("BLS", [ev("a", "Consumer Price Index", day, "08:30"), ev("b", "Job Openings and Labor Turnover Survey", day, "10:00"), ev("c", "Producer Price Index", day + timedelta(1), "08:30"), ev("d", "Real Earnings", day, "10:00", status="annulé")])
    db.series_put("CUSR0000SA0", [{"period": "2026-10", "value": 200.0}, {"period": "2026-11", "value": 201.0}], "CPI, indice global CVS", "BLS")
    db.series_put("CES0000000001", [{"period": "2026-10", "value": 1000.0}, {"period": "2026-11", "value": 1050.0}], "Emploi non agricole, niveau", "BLS")
    db.series_put("CES0000000001", [{"period": "2026-10", "value": 990.0}], "Emploi non agricole, niveau", "BLS")
    v = morning(db, cfg(), now); f = lambda x: {s["title"]: s["lines"] for s in x["sections"]}; S = f(v)
    A = S["Annonces du jour"]; assert [x["text"].split(" : ")[1] for x in A] == ["Consumer Price Index", "Job Openings and Labor Turnover Survey", "Producer Price Index"] and "14:30 Paris" in A[0]["text"]
    assert "sinon suspension jusqu'à sa réception" in A[0]["detail"][0] and A[1]["detail"] == ["MES, MNQ, MGC : entrées suspendues dès 09:55, jusqu'à la réception du chiffre puis 5 min"]
    C = f(morning(db, cfg(macro_filter="calendar"), now))["Annonces du jour"]
    assert C[0]["detail"] == ["MES, MNQ, MGC : avant la première entrée, sans effet"] and C[1]["detail"] == ["MES, MNQ, MGC : entrées suspendues de 09:55 à 10:05"]
    assert f(morning(db, cfg(macro_filter="off"), now))["Annonces du jour"][1]["detail"] == []
    assert f(morning(db, cfg(macro_skip="JOLTS"), now))["Annonces du jour"][1]["detail"] == []
    L = [x["text"] for x in S["Dernières valeurs reçues"]]; assert "CPI global CVS : +0,5 % sur un mois en novembre 2026" in L and "Créations d'emplois non agricoles : +60 milliers sur un mois en novembre 2026" in L and len(L) == 2
    import time
    w = f(morning(db, cfg(), int(time.time() * 1e6)))["Révisions reçues depuis 35 jours"]
    assert [x["text"] for x in w] == ["Emploi non agricole, niveau, octobre 2026 : 1 000,0 puis 990,0, soit −10,0"] and w[0]["source"] == "BLS"
    assert v["missing"] == ["taux du Trésor", "fourchette cible de la Fed", "message officiel récent"]


def test_laboratoire_bornes_drawdown_export(client):
    """Bornes des dates, version choisie, drawdown tracé égal au drawdown calculé, export complet."""
    p = client.get("/lab/period?sessions=8").json(); assert p["n"] == 8 and p["from"] == p["days"][0] and p["roots"] == list(ROOTS)
    c = client.post("/configs", json={"doc": with_values(default_doc("Sans vente"), allow_short=False), "activate": False}).json()
    b = {"plan": "single", "sessions": 8, "roots": ["MNQ"], "config_id": c["id"], "date_from": p["days"][2], "date_to": p["days"][6]}
    j = job(client, client.post("/backtests", json=b)); r = j["results"][0]
    assert r["days"] == p["days"][2:7] and all(t["inst"] == "MNQ" and t["side"] == 1 for t in r["trades"])
    assert min(y for _, y in r["underwater"]) == -r["metrics"]["drawdown"]["cents"] and all(y <= 0 for _, y in r["underwater"])
    d = client.get(f"/backtests/{j['id']}/export").json(); assert d["etude"]["results"][0]["metrics"]["net"] == r["metrics"]["net"]
    x = client.get(f"/backtests/{j['id']}/export?fmt=csv").text.strip().splitlines(); assert len(x) == 1 + len(r["trades"]) and x[0].lstrip("\ufeff").startswith("variante;trade")


def test_part_classee_sur_le_graphique(client):
    """La part du volume classée est calculée par le serveur, à la minute comme en barres agrégées."""
    for tf in (1, 5):
        L = client.get(f"/chart?inst=MES&tf={tf}").json()["rows"]
        assert all(len(r) == 21 for r in L)
        if tf == 1:
            M = {m.start: m for x in client.app.state.hub.rt("demo").eng.states["MES"].sessions for m in x.minutes} | {m.start: m for m in client.app.state.hub.rt("demo").eng.states["MES"].cur.minutes}
            assert [r[20] for r in L] == [round(100 * (M[r[0]].buy + M[r[0]].sell) / M[r[0]].v, 1) if M[r[0]].v else None for r in L]
        assert all(50 < r[20] <= 100 for r in L if r[5]) and any(r[20] < 100 for r in L if r[5])


def test_flux_autorisation_et_rattrapage(client):
    client.get("/state"); f = client.get("/feeds/status").json()["market"]
    assert {x["authorization"] for x in f} == {"données fictives"} and all(x["catchup"] == "sans objet" and x["lost"] == 0 for x in f)


def test_criteres_des_modeles_reglables_et_figes():
    """Les critères de l'atelier sont copiés dans la fiche du modèle ; les changer invalide un modèle déjà validé."""
    import numpy as np
    from macroflow.analysis import model as MD
    from macroflow.config import MODEL_FAMILIES, digest
    r = np.random.default_rng(3); T0_ = at(date(2026, 1, 5), "10:00"); L = []
    for d in range(30):
        for k in range(12):
            x = r.normal(size=len(MD.FEATURES)).tolist(); t = T0_ + d * 86400 * SEC + k * 5 * MIN
            L.append({"t": t, "end": t + 5 * MIN, "day": str(date(2026, 1, 5) + timedelta(d)), "x": x, "y": int(np.argmax([x[0] + r.gumbel(), -x[0] + r.gumbel(), r.gumbel()]))})
    kw = dict(inst="MES", horizon=5, origin={"fictive": False, "aggressor": "signé", "rights": True})
    a = MD.validate(L, doc=default_doc(), **kw); d = with_values(default_doc(), model_min_sessions=20, model_min_obs=100, model_max_ece=0.2); b = MD.validate(L, doc=d, **kw)
    assert a["criteria"] == MD.CRITERIA and "6 séances de test, 60 exigées" in a["reasons"] and "6 séances de test, 20 exigées" in b["reasons"] and b["criteria"]["max_ece"] == 0.2
    assert digest(d, MODEL_FAMILIES) != digest(default_doc(), MODEL_FAMILIES) == a["config"]


def test_couts_supposes_signales():
    """Tant que frais et marge ne sont pas déclarés vérifiés, chaque résultat le dit, actif par actif."""
    r = R.run_spec(R.spec(sessions=5, doc=with_values(default_doc(), "MNQ", costs_confirmed=True)))
    assert r["costs_assumed"] == ["MES", "MGC"] and default_doc()["name"] == "Bac à sable" and default_doc()["global"]["costs_confirmed"] is False


def test_depassements_de_delai_comptes(monkeypatch):
    from macroflow.telemetry.meter import Meter
    m = Meter()
    for v in (9_000, 10_001, 21_000):
        m.add("analyse_complete_ms", v)
    m.add("envoi_ms", 30_000)
    v = m.view(60); assert (v["analyse_complete_ms"]["over_10s"], v["analyse_complete_ms"]["over_20s"], v["analyse_complete_ms"]["n"]) == (2, 1, 3) and "over_10s" not in v["envoi_ms"]


def test_imports_locaux_identifies(client, tmp_path):
    """Une série importée porte le statut IMPORT, jamais celui d'un flux ou d'une publication reçue."""
    p = fed_zip(tmp_path / "f.zip"); t = client.post("/imports/validate", files={"file": ("FRB_h15_xml.zip", p.read_bytes())}).json()["token"]; client.post(f"/macro/import-series?token={t}&lines=1,2")
    I_ = client.get("/feeds/status").json()["imports"]
    assert [(x["what"], x["status"], x["detail"]) for x in I_] == [("Série économique", "IMPORT", "2 séries, dernière date 2026-12-23")] and "Réserve fédérale" in I_[0]["source"]


def test_apport_macro_mesure_actif_par_actif():
    """Chaque entrée est jugée sur la fenêtre de son propre actif, marges et liste personnelle comprises."""
    t0 = at(DEMO_DAY, "10:12"); W = {"MES": (t0 - 5 * MIN, t0 + 5 * MIN, ""), "MGC": (t0 + 60 * MIN, t0 + 70 * MIN, "")}
    T = lambda i, net, inst: {"signal_id": i, "inst": inst, "side": 1, "mode": "hybrid", "t_open": t0, "t_close": t0 + 90 * MIN, "net": net}
    M = {"slippage": 0, "drawdown": {"cents": 0}, "net": 0}; ev = [{"windows": W, "family": "CPI", "surprise": .1}]
    r = R.macro_report([{"trades": [T("a", -500, "MES"), T("b", 300, "MGC"), T("c", 100, "MGC")], "macro_events": ev, "metrics": M}, {"trades": [T("c", 100, "MGC")], "macro_events": ev, "metrics": M}])
    assert (r["refused"], r["avoided"], r["missed"], r["net_effect"], r["held"]) == (2, -500, 300, 200, {"n": 1, "net": 100})
    assert {(g["inst"], g["family"], g["sign"]) for g in r["groups"]} == {("MES", "CPI", "positive"), ("MGC", "autre", "N/D")}


def test_alertes_de_la_liste_personnelle():
    """Une annonce secondaire ajoutée au filtre d'un actif déclenche aussi les alertes à T-30, T-10, T-1 et à la réception."""
    def alerts(doc):
        e, ev = scenario_engine("demo", doc); run(e, ev, at(DEMO_DAY, "11:20")); return [j["data"]["minutes"] for j in e.journal if j["type"] == "ALERTE" and "Stocks" in j["msg"]]
    assert alerts(default_doc()) == [] and alerts(with_values(default_doc(), "MGC", macro_add="STOCKS"))[:4] == [30, 10, 1, 0]


def test_deux_copies_sur_le_meme_poste(tmp_path):
    """Une copie dont le fichier d'état est périmé ne prend pas une autre copie, active sur le même port, pour elle-même."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from macroflow.__main__ import running

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(json.dumps({"name": "MACROFLOW", "pid": 4242} if self.server.new else {"name": "MACROFLOW"}).encode())

        def log_message(self, *a):
            pass
    s = HTTPServer(("127.0.0.1", 0), H); s.new = True; threading.Thread(target=s.serve_forever, daemon=True).start()
    f = tmp_path / "macroflow.pid"; port = s.server_address[1]
    try:
        f.write_text(f"4242 {port}"); assert running(f) == port
        f.write_text(f"4243 {port}"); assert running(f) is None
        s.new = False; assert running(f) == port                                 # ancienne version, sans identifiant de processus : prudence
        f.write_text("illisible"); assert running(f) is None and running(tmp_path / "absent") is None
    finally:
        s.shutdown()


def test_arret_pendant_une_etude(tmp_path):
    """Fermeture brutale puis arrêt propre pendant un calcul : aucun processus orphelin, étude marquée « interrompu », réponse rapide."""
    import os, socket, subprocess, sys, time, urllib.request
    from pathlib import Path
    import psutil
    root = Path(__file__).resolve().parents[1]
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]

    def call(path, body=None):
        q = urllib.request.Request(f"http://127.0.0.1:{port}{path}", None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(q, timeout=20).read())

    def start():
        p = subprocess.Popen([sys.executable, "-m", "macroflow", "--no-browser", "--port", str(port)], env={**os.environ, "MACROFLOW_VAR": str(tmp_path), "PYTHONPATH": str(root / "server")}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        until(lambda: call("/health"), 60)
        return p

    def until(f, s):
        for _ in range(int(s * 10)):
            try:
                if r := f():
                    return r
            except OSError:
                pass
            time.sleep(.1)
        raise AssertionError("attente dépassée")

    def study(p):
        i = call("/backtests", {"plan": "exits", "sessions": 60})["id"]
        me = lambda: [c for c in psutil.Process(p.pid).children(recursive=True) if "spawn_main" in " ".join(c.cmdline())]
        return i, until(lambda: len(me()) >= 2 and me(), 40)
    p = start(); i, kids = study(p); psutil.Process(p.pid).children(recursive=True) and [c.kill() for c in psutil.Process(p.pid).children() if "macroflow" in " ".join(c.cmdline())]; p.kill(); p.wait(10)
    until(lambda: not any(c.is_running() and c.status() != psutil.STATUS_ZOMBIE for c in kids), 15)
    p = start(); assert {x["id"]: x["status"] for x in call("/backtests")}[i] == "interrompu" and "Relancez" in call(f"/backtests/{i}")["error"]
    j, kids = study(p); t = time.time(); call("/shutdown", {}); p.wait(12); assert time.time() - t < 12
    until(lambda: not any(c.is_running() and c.status() != psutil.STATUS_ZOMBIE for c in kids), 10)


def test_test_final_repris_apres_un_arret(tmp_path, monkeypatch):
    """Un test final ouvert puis coupé reprend avec le même réglage : il ne reste ni bloqué « en cours », ni rouvrable à un autre choix."""
    from macroflow.api.jobs import Jobs
    from macroflow.storage.db import CommonDB
    db = CommonDB(tmp_path / "c.sqlite"); db.job_put("J-1", "optimize", {"id": "J-1", "kind": "optimize", "title": "x", "status": "terminé", "done": 1, "total": 1, "created": 1.0, "split": {"sealed": False}, "test": "en cours", "selected": {"label": "a", "grid": {}}})
    seen = []; monkeypatch.setattr(Jobs, "_final", lambda s, i, job: seen.append(i)); J = Jobs(db)
    assert J.get("J-1")["test"] == "en cours" and J.get("J-1") and seen == ["J-1"]
    with pytest.raises(ValueError, match="déjà été ouvert"):
        J.open_test("J-1")
    assert J.list()[0]["status"] == "terminé" and J.get("absent") is None
    db.job_put("J-2", "single", {"id": "J-2", "kind": "single", "title": "y", "status": "terminé"}); assert Jobs(db).list()[0]["status"] == "archivé"


def test_bande_des_transactions_bornee(client):
    """La lecture des transactions reste courte même après des millions d'échanges : elle ne retarde pas le moteur."""
    client.get("/state"); st = client.app.state.hub.rt("demo").eng.states["MES"]
    old, st.tlog = st.tlog, [(1, 100, 1, 1)] * 400_000 + [(2, 100, 500, 1)] + [(3, 100, 1, -1)] * 60_000
    try:
        assert client.get("/tape?inst=MES&least=400").json()["rows"] == [] and len(client.get("/tape?inst=MES").json()["rows"]) == 120
    finally:
        st.tlog = old


# Extraits exacts des fichiers téléchargés sur le site du BEA le 24/12/2026 (domaine public américain).
BEA_111 = """Table 1.1.1. Percent Change From Preceding Period in Real Gross Domestic Product\r
[Percent] Seasonally adjusted at annual rates\r
"Last Revised on: December 23, 2026 - Next Release Date January 28, 2027"\r
Line,,2024,2024,2024,2024,2025,2025,2025,2025,2026,2026,2026\r
Line,,Q1,Q2,Q3,Q4,Q1,Q2,Q3,Q4,Q1,Q2,Q3\r
1,"        Gross domestic product",1.4,3.6,3.2,2.4,0.1,4.0,3.9,0.2,2.5,2.2,4.3\r
2,Personal consumption expenditures,1.8,3.9,3.7,4.3,0.6,2.1,3.7,1.9,0.7,3.8,3.9\r
14,"    Change in private inventories",---,---,---,---,---,---,---,---,---,---,---\r
,Addendum:,,,,,,,,,,,\r
27,"    Gross domestic product, current dollars",4.7,6.3,4.7,5.0,3.3,6.2,7.4,3.7,5.8,8.5,6.3\r
"""
BEA_284 = """"Table 2.8.4. Price Indexes for Personal Consumption Expenditures by Major Type of Product, Monthly"\r
"[Index numbers, 2017=100; seasonally adjusted]"\r
"Last Revised on: December 23, 2026 - Next Release Date January 28, 2027"\r
Line,,2025,2025,2026,2026\r
Line,,NOV,DEC,OCT,NOV\r
1,"        Personal consumption expenditures (PCE)",128.045,128.455,132.773,132.847\r
25,"    PCE excluding food and energy4",127.363,127.765,131.387,131.710\r
"""


def test_vrais_tableaux_du_bea():
    """Les trimestres et les mois du fichier réel gardent leur date ; les séries connues sont reconnues ; un en-tête illisible est refusé."""
    from macroflow.economic_series.series import parse_bea
    g = parse_bea(BEA_111); a, b, c = g["lines"]
    assert [r["period"] for r in a["rows"]] == ["2024-01", "2024-04", "2024-07", "2024-10", "2025-01", "2025-04", "2025-07", "2025-10", "2026-01", "2026-04", "2026-07"] and a["rows"][-1]["value"] == 4.3
    assert (a["id"], b["id"], "id" in c, g["unit"]) == ("BEA_A191RL", "BEA_DPCERL", False, "% (rythme annuel, CVS)") and c["label"] == "Gross domestic product, current dollars"
    p = parse_bea(BEA_284); assert [x["id"] for x in p["lines"]] == ["BEA_DPCERG", "BEA_DPCCRG"] and p["lines"][1]["rows"][-1] == {"period": "2026-11", "value": 131.71} and p["unit"] == "indice 2017=100 (CVS)"
    assert "id" not in parse_bea(BEA_284.replace("2017=100", "2022=100"))["lines"][0]                  # autre base : jamais raccordée à la série connue
    with pytest.raises(ValueError, match="périodes"):
        parse_bea(BEA_111.replace("Q1,Q2,Q3,Q4,Q1,Q2,Q3,Q4,Q1,Q2,Q3", "a,b,c,d,a,b,c,d,a,b,c"))


def flat(kind="M", base=100.0):
    """Fichier complet au format réel du BEA : valeurs entre guillemets, milliers séparés par une virgule."""
    if kind == "M":
        rows = [("DPCERG", f"{y}M{m:02d}", f"{base + (y - 2017) * 2 + (m - 6.5) * .01:.3f}") for y in range(2017, 2027) for m in range(1, 13)] + [("DPCERC", "2026M11", "22,632,764"), ("XXXXXX", "2026M11", "1")]
    else:
        rows = [("A191RL", "2026Q2", "2.2"), ("A191RL", "2026Q3", "4.3"), ("DPCERC", "2026Q3", "22,327,469"), ("DPCERL", "2025Q1", "-0.6")]
    return ("%SeriesCode,Period,Value\r\n" + "".join(f'{c},{p},"{v}"\r\n' for c, p, v in rows)).encode()


def test_fichiers_complets_du_bea(client, tmp_path):
    """Import des fichiers complets : rythmes jamais mélangés, base contrôlée, séries retirées des manques, variations adaptées au type de série."""
    from macroflow.economic_series.series import parse_bea_flat
    def put(name, b, lines=""):
        v = client.post("/imports/validate", files={"file": (name, b)}).json(); assert v["kind"] == "bea_flat"
        return client.post(f"/macro/import-series?token={v['token']}&lines={lines}").json()
    s = put("NipaDataM.txt", flat("M")); assert [x["label"] for x in s["lines"]] == ["PCE, indice des prix CVS", "Consommation des ménages, valeur CVS"] and s["lines"][1]["last"]["value"] == 22632764
    assert put("NipaDataM.txt", flat("M"), "1,2")["imported"] == {"BEA_DPCERG": 120, "BEA_DPCERC": 1}
    assert set(put("NipaDataQ.txt", flat("Q"), "1,2,3")["imported"]) == {"BEA_A191RL", "BEA_DPCERL"}                  # la moyenne trimestrielle de DPCERC est écartée
    q = client.get("/macro/series?ids=BEA_DPCERG,BEA_A191RL,BEA_DPCERC&how=annuel").json()
    assert q["applied"]["BEA_DPCERG"] == {"how": "annuel", "points": False} and q["applied"]["BEA_A191RL"]["how"] == "niveau" and q["data"]["BEA_A191RL"][-1] == {**q["data"]["BEA_A191RL"][-1], "period": "2026-07", "value": 4.3}
    assert q["data"]["BEA_DPCERC"][-1]["value"] == 22632764 and not {"PCE et Core PCE", "PIB réel annualisé"} & {x["label"] for x in q["unavailable"]}
    L = [l["text"] for s in client.get("/macro/morning").json()["sections"] for l in s["lines"]]
    assert "PIB réel : +4,3 % en rythme annuel au 3e trimestre 2026" in L and any(x.startswith("PCE : +1,7 % sur un an en décembre 2026") for x in L)
    (tmp_path / "b.txt").write_bytes(flat("M", 90.0)); assert [x["id"] for x in parse_bea_flat(tmp_path / "b.txt")["lines"]] == ["BEA_DPCERC"]                  # indice dont la base a changé : refusé
    for bad in (b"%SeriesCode,Period,Value\r\nA191RL,2025,1\r\n", b"%SeriesCode,Period,Value\r\nXX,2025M01,1\r\n"):
        (tmp_path / "c.txt").write_bytes(bad)
        with pytest.raises(ValueError):
            parse_bea_flat(tmp_path / "c.txt")


def test_un_taux_varie_en_points(client):
    """Le chômage passe de 4,0 à 4,2 % : +0,2 point, pas +5 %. Un indice garde sa variation en pourcentage."""
    db = client.app.state.hub.common; db.series_put("LNS14000000", [{"period": "2026-10", "value": 4.0}, {"period": "2026-11", "value": 4.2}], "Taux de chômage", "BLS"); db.series_put("CUSR0000SA0", [{"period": "2026-10", "value": 200.0}, {"period": "2026-11", "value": 201.0}], "CPI", "BLS")
    q = client.get("/macro/series?ids=LNS14000000,CUSR0000SA0&how=mensuel").json()
    assert q["data"]["LNS14000000"] == [{"period": "2026-11", "value": 0.2}] and q["applied"]["LNS14000000"] == {"how": "mensuel", "points": True} and q["data"]["CUSR0000SA0"][0]["value"] == 0.5 and not q["applied"]["CUSR0000SA0"]["points"]
