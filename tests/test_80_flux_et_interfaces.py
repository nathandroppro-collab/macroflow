"""Interfaces remplaçables, profil en fichiers, flux différé, publications rattachées, horloge et sécurité locale."""
import time
from datetime import date
from pathlib import Path
import pytest
from helpers import *
from test_50_complements import tail_line
from macroflow.adapters.base import MarketFeed, ExecutionGateway
from macroflow.config import read_files
from macroflow.engine.factory import run, scenario_engine
from macroflow.market_local.tail import Tail
from macroflow.timeutil import hm, iso
ROOT = Path(__file__).resolve().parents[1]
now = lambda: int(time.time() * SEC)


def test_interfaces_et_profil_en_fichiers(tmp_path):
    """Source et passerelle respectent leur interface ; les quatre fichiers de config/ donnent le profil initial."""
    e = engine(("MES",))
    assert isinstance(e.broker, ExecutionGateway) and isinstance(Tail(tmp_path / "x.csv"), MarketFeed)
    assert read_files(ROOT / "config") == default_doc()                         # les quatre fichiers livrés sont le profil initial


def test_calendrier_fournisseur_a_chicago():
    """Calendrier fourni à l'heure de Chicago : fermeture anticipée et jour férié convertis à New York."""
    c = MarketCalendar.from_dict({"name": "x", "timezone": "America/Chicago", "early_closes": {"2026-03-18": "12:00"}, "holidays": ["2026-03-19"]})
    w = c.window(date(2026, 3, 18), effective(default_doc(), "MES"))
    assert w.early and hm(w.end) == "13:00" and hm(w.last_entry) == "12:40" and hm(w.flat) == "12:55"      # 12:00 Chicago = 13:00 New York
    assert c.window(date(2026, 3, 19), effective(default_doc(), "MES")) is None


def paper(c, f, **kw):
    s = c.post("/replay", json={"mode": "paper", "action": "load", "source": {"type": "tail", "path": str(f), "key": "f", **kw}}).json()
    return s, c.app.state.hub.rts["paper"]


def test_flux_differe_etiquete(client, tmp_path):
    """Flux différé : étiquette, horloge décalée et automatisation bloquée sans référentiel."""
    f = tmp_path / "f.csv"
    ev = [e for e in F.scenario_events("rebond") if e[2] == "MES" and e[1] < 2][30000:30100]
    f.write_text("".join(tail_line(lambda t: now() - 900 * SEC, e, "MESM6") for e in ev))
    s, rt = paper(client, f, delay_s=900)
    assert s["badge"]["text"] == "FICHIER LOCAL · DIFFÉRÉ DE 15 MIN" and abs(s["now"] - (now() - 900 * SEC)) < 5 * SEC      # l'horloge suit les données
    assert next(m["status"] for m in client.get("/feeds/status").json()["market"] if m["mode"] == "paper") == "DIFFÉRÉ"
    assert s["insts"]["MES"]["state"] == "BLOQUÉ" and rt.eng.block_auto["MES"]                                            # sans référentiel : analyse seule
    assert client.post("/replay", json={"mode": "paper", "action": "load", "source": {"type": "tail", "path": str(tmp_path / "absent.csv")}}).status_code == 400


def test_saut_d_horloge(client, tmp_path):
    """Saut d'horloge du poste : flux bloqué jusqu'à la resynchronisation."""
    f = tmp_path / "f.csv"; f.write_text("type,event_time,received_at,instrument,sequence,trade_id,price,quantity,side\n")
    _, rt = paper(client, f, fictive=True)
    with rt.lock:
        rt._wall -= 30                                               # l'horloge murale avance d'un coup de trente secondes
        rt._poll_tail()
    assert all(s.status == "gap" for s in rt.eng.states.values()) and any("Saut d'horloge" in j["msg"] for j in rt.eng.journal)
    client.post("/feeds/reconnect?mode=paper")
    assert all(s.status == "ok" for s in rt.eng.states.values())


def test_publications_rattachees_au_calendrier(client, tmp_path):
    """Chiffre ou communiqué officiel rattaché à l'annonce prévue, sans heure officielle inventée."""
    hub = client.app.state.hub; t = now()
    ev = lambda uid, fam, kind, dt: {"uid": uid, "title": fam, "scheduled": t + dt * SEC, "precision": "minute", "family": fam, "kind": kind, "unit": "%"}
    hub.common.calendar_put("test", [ev("c", "CPI", "major", -120), ev("f", "FOMC", "fomc", -60), ev("z", "NFP", "major", 3600), {**ev("j", "GDP", "high", 100), "precision": "jour"}])
    hub.common.series_put("CUSR0000SA0", [{"period": "2026-09", "value": 330.0}, {"period": "2026-10", "value": 330.66}], "", "BLS")
    hub.common.q("UPDATE series SET received=?", time.time() - 86400)
    f = tmp_path / "f.csv"; f.write_text("type,event_time,received_at,instrument,sequence,trade_id,price,quantity,side\n")
    s, rt = paper(client, f)
    M = rt.eng.macro.events
    assert set(M) == {"c", "f", "z", "j"} and M["j"].precision == "jour" and s["macro_known"] and s["insts"]["MES"]["macro"]["open_ended"]      # publication attendue : suspension maintenue
    assert hub.link_releases() == 0                                       # le chiffre d'octobre est antérieur à l'annonce
    hub.common.series_put("CUSR0000SA0", [{"period": "2026-11", "value": 331.65}], "", "BLS")
    hub.common.news_put("fed_monetary", [{"id": "a", "title": "Federal Reserve issues FOMC statement", "link": "https://www.federalreserve.gov/x", "published": t - 55 * SEC, "summary": ""}])
    assert hub.link_releases() == 2
    assert M["c"].first_value == pytest.approx(.299, abs=1e-3) and M["c"].official_at is None and M["c"].received_at >= t and M["f"].official_at == t - 55 * SEC and M["f"].first_value is None
    assert M["c"].surprise() is None and hub.link_releases() == 0
    x = client.get("/state?mode=paper").json()["insts"]["MES"]["macro"]; assert x["open_ended"] and "heure de publication inconnue" in x["reason"]          # le PIB n'a pas d'heure : suspension jusqu'à vérification
    rt.command("macro", event_id="j", kind="manual_clear", data={"note": "vérifié sur bea.gov"}); assert not client.get("/state?mode=paper").json()["insts"]["MES"]["macro"]["open_ended"]


def test_securite_locale(client):
    """Hôte et origine étrangers refusés, champs inconnus rejetés, requête rejouée sans second effet."""
    assert client.get("/state", headers={"host": "exemple.org"}).status_code == 403                          # rebond DNS
    assert client.post("/bot/start", json={}, headers={"origin": "https://exemple.org"}).status_code == 403
    assert client.post("/bot/start", json={"mode": "live"}).status_code == 422 and client.post("/bot/start", json={"courtier": 1}).status_code == 422
    h = {"X-Request-Id": "r1"}
    a = client.post("/replay", json={"action": "step", "step": "bar"}, headers=h).json(); b = client.post("/replay", json={"action": "step", "step": "bar"}, headers=h).json()
    assert a["now"] == b["now"] == client.get("/state").json()["now"]                                      # requête rejouée : un seul effet
    assert client.get("/datasets/A..B/plan").status_code == 400
    for p in ("/../../etc/passwd", "/datasets/..%2F..%2Fetc/plan", "/assets/..%2F..%2F..%2FREADME.md"):
        r = client.get(p); assert r.status_code == 404 or r.text.startswith("<!doctype html>"), p
    r = client.post("/configs/validate", json={"doc": {"name": "x", "global": {"risk_trade_pct": 50, "inconnu": 1}, "overrides": {"MES": {"spread_max": 0}}}}).json()
    assert {e["key"] for e in r["errors"]} == {"risk_trade_pct", "inconnu", "spread_max"}
    d = default_doc(); d["global"]["w5_v"] = .9
    assert "totaliser 1" in client.post("/configs", json={"doc": d}).json()["errors"][0]["message"]
    assert client.post("/bot/comment", json={"trade_id": "x", "comment": "=1+1"}).status_code == 200


def test_etude_lue_pendant_son_calcul(client):
    """Une étude en cours est lue pendant que son calcul la modifie : aucune erreur, et la copie reçue ne bouge plus."""
    import threading
    J = client.app.state.hub.jobs
    j = J._new("single", "Concurrence", 1)
    stop = threading.Event()

    def ecrire():
        n = 0
        while not stop.is_set():
            n += 1
            j[f"cle{n % 400}"] = n
            j["results"].append(n)
            if n % 400 == 0:
                for k in [k for k in j if k.startswith("cle")]:
                    del j[k]
                del j["results"][:]
    th = threading.Thread(target=ecrire, daemon=True); th.start()
    try:
        for _ in range(60):
            assert client.get(f"/backtests/{j['id']}").status_code == 200 and client.get("/backtests").status_code == 200
    finally:
        stop.set(); th.join()
    c = J.get(j["id"]); n = len(c["results"]); j["results"].append(0); j["x"] = 1
    assert len(c["results"]) == n and "x" not in c


def test_test_final_ouvert_une_seule_fois_meme_en_parallele(client, monkeypatch):
    """Huit demandes simultanées d'ouverture du test final : une seule acceptée."""
    from concurrent.futures import ThreadPoolExecutor
    J = client.app.state.hub.jobs
    j = J._new("optimize", "Optimisation", 1)
    j.update(status="terminé", split={"sealed": True}, selected={"label": "x", "grid": {}}, base={"doc": default_doc()}, test_period={"from": "2026-01-01", "to": "2026-01-02"})
    n = []
    monkeypatch.setattr(J, "_pool", lambda: type("P", (), {"submit": lambda s, *a: n.append(1) or type("F", (), {"result": lambda s: {"label": "ok"}})()})())
    with ThreadPoolExecutor(8) as p:
        c = [r.status_code for r in p.map(lambda _: client.post(f"/backtests/{j['id']}/open-test"), range(8))]
    assert sorted(c) == [200] + [400] * 7 and len(n) == 1
    assert client.app.state.hub.common.job(j["id"])["split"]["sealed"] is False                                 # enregistré : un redémarrage ne referme pas le test


def test_lancement_port_occupe_et_arret(tmp_path):
    """Port pris par un autre programme, seconde ouverture, réinitialisation refusée en marche, arrêt propre."""
    import os, socket, subprocess, sys
    env = {**os.environ, "MACROFLOW_VAR": str(tmp_path), "PYTHONPATH": str(ROOT / "server"), "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    cmd = lambda *a: [sys.executable, "-m", "macroflow", "--no-browser", *a]
    go = lambda *a: subprocess.run(cmd(*a), env=env, capture_output=True, text=True, encoding="utf-8", timeout=60)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); s.listen(); port = s.getsockname()[1]
        p = subprocess.Popen(cmd("--port", str(port)), env=env, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            assert "est occupé par un autre programme" in p.stdout.readline() and "MACROFLOW : http://127.0.0.1:" in p.stdout.readline()
            r = go(); assert r.returncode == 0 and "tourne déjà" in r.stdout
            r = go("--reset-demo"); assert r.returncode == 1 and "Arrêtez d'abord" in r.stdout
            r = go("--stop"); assert r.returncode == 0 and "est arrêté" in r.stdout
            assert p.wait(15) == 0
        finally:
            p.kill(); p.stdout.close()
    assert not list(tmp_path.glob("*-wal")) and not (tmp_path / "macroflow.pid").exists() and list(tmp_path.glob("demo.sqlite"))
    assert "ne tourne pas" in go("--stop").stdout and go("--reset-demo").returncode == 0 and not list(tmp_path.glob("demo.sqlite"))


def test_prochain_signal_absent_ne_bouge_pas(client):
    """Sans autre signal avant la fin, l'heure, le capital et le journal restent exactement ceux de départ."""
    client.post("/replay", json={"action": "load", "source": {"type": "scenario", "key": "plat"}}); client.post("/bot/start", json={})
    a = client.post("/replay", json={"action": "step", "step": "bar"}).json(); J = client.get("/journal").json()
    b = client.post("/replay", json={"action": "step", "step": "signal"}).json()
    assert "Aucun autre signal" in b["message"] and b["now"] == a["now"] and b["equity"] == a["equity"] and client.get("/journal").json() == J


def test_messages_d_import_en_francais(client, tmp_path):
    """Chaque ligne refusée cite le champ, la valeur reçue et le format attendu, sans message technique en anglais."""
    from macroflow.adapters import files as FL
    from macroflow.api.app import parse_chain, read_macro_csv
    H = "event_time_utc,received_at_utc,instrument_id,price,quantity,aggressor_side,trade_id\n"
    f = tmp_path / "t.csv"
    f.write_text(H + "17/03/2026 14h30,,MES-DEMO,6900.25,3,BUY,1\n2026-03-17T14:30:00Z,,MES-DEMO,abc,3,BUY,2\n2026-03-17T14:30:00Z,,MES-DEMO,6900.30,3,BUY,3\n2026-03-17T14:30:00Z,,ESM6,6900.25,3,BUY,4\n2026-03-17T14:30:00Z,,MES-DEMO,,3,BUY,5\n,,MES-DEMO,6900.25,3,BUY,6\n2026-03-17T14:30:00Z,,MES-DEMO,\"6 900,25\",3,BUY,7\n", "utf-8")
    _, r = FL.parse(f, "trades", FL.preview(f)["mapping"], "UTC")
    M = {e["line"]: e["message"] for e in r["error_lines"]}
    assert r["valid"] == 1 and list(M) == [2, 3, 4, 5, 6, 7]
    for n, w in {2: "event_time_utc : date « 17/03/2026 14h30 » illisible, format attendu", 3: "price : « abc » n'est pas un nombre", 4: "hors incrément de 0.25", 5: "« ESM6 » non pris en charge", 6: "price : valeur absente", 7: "event_time_utc : date absente"}.items():
        assert w in M[n], M[n]
    g = tmp_path / "g.csv"
    g.write_text("option_id,kind,strike,expiry,timezone,multiplier,style,open_interest\na,C,abc,2026-03-20T16:00,America/New_York,5,european,1\nb,C,6900,2026-03-20T16:00,Mars/Phobos,5,european,1\n", "utf-8")
    assert [e["message"] for e in parse_chain(g, "MES", "x", False, True, None)[1]["error_lines"]] == ["strike : « abc » n'est pas un nombre", "fuseau « Mars/Phobos » inconnu, exemple : America/New_York"]
    m = tmp_path / "m.csv"; m.write_text("event_id;title;scheduled;consensus;consensus_at\nx;CPI;demain;0,3;2026-03-16T12:00\ny;CPI;2026-03-17T08:30;abc;2026-03-16T12:00\n", "utf-8")
    assert ["scheduled : date « demain » illisible" in e["message"] or "consensus : « abc »" in e["message"] for e in read_macro_csv(m)[2]] == [True, True]
    assert client.post("/imports", json={"token": "absent.csv", "kind": "trades", "mapping": {}, "timezone": "UTC", "name": "x"}).status_code == 400
