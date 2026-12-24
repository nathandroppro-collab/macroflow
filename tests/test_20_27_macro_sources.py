"""Assertions 20 à 27 : macro, réactions, sources gratuites, réseau et coûts."""
import json, re, time
from importlib import metadata
from pathlib import Path
import pytest
from helpers import *
from macroflow.engine.factory import run, scenario_engine
from macroflow.macro_releases import sources as MS
from macroflow.macro_calendar.model import MacroBook, MacroEvent, standardized
from macroflow.event_study.reaction import reaction
from macroflow.timeutil import hm, PARIS, NY
ROOT = Path(__file__).resolve().parents[1]
EX = Path(__file__).parent / "exemples"
CFG = effective(default_doc(), "MES")


def msgs(hh, kind="major", late=0, fam="CPI", eid="E1", **kw):
    t = at(DEMO_DAY, hh)
    out = [(at(DEMO_DAY, "07:00"), eid, "schedule", dict(family=fam, title=fam, kind=kind, unit="%", scheduled=t, **kw))]
    return out + ([(t + late * MIN + SEC, eid, "release", dict(value=.4, official_at=t + late * MIN))] if late is not None else [])


def test_20_annonce_semaine_de_decalage():
    t = at(DEMO_DAY, "08:30")
    assert hm(t) == "08:30" and hm(t, PARIS) == "13:30"            # cinq heures d'écart cette semaine-là
    b = MacroBook(msgs("08:30", late=2))
    S = lambda hh, s=0: (b.advance(at(DEMO_DAY, hh) + s * SEC), b.status("MGC", at(DEMO_DAY, hh) + s * SEC, effective(default_doc(), "MGC")))[1]
    assert not S("08:19", 59)["blocked"] and S("08:20")["blocked"]
    x = S("08:31")
    assert x["blocked"] and x["open_ended"]                          # retard : aucune reprise anticipée
    x = S("08:40", 30)
    assert x["blocked"] and hm(x["until"], sec=True) == "08:42:01" and not S("08:42", 1)["blocked"]
    # annonce de 10:00 avec une position MGC ouverte
    e = engine(("MGC",), start=at(DEMO_DAY, "09:45"), macro=MacroBook(msgs("10:00")), exit_mode="day", isolated=False)
    tr = enter(e, "MGC", dist=14)
    s0 = tr.stop
    t0 = e.now
    while e.now < at(DEMO_DAY, "10:02"):
        quote(e, "MGC", tr.trigger, e.now + SEC)
    assert e.macro_blocked["MGC"] and tr.open_qty and tr.stop == s0 and sum(o.rem for o in e._children(tr, "stop")) == tr.open_qty
    s = signal(e, "MGC", t=e.now); e._arbitrate([s], e.now)
    assert s.status == "refusé"


def test_21_consensus_surprise_revision():
    e = MacroEvent("x", "CPI", "CPI")
    T = at(DEMO_DAY, "08:30")
    e.apply(T - 9 * MIN, "schedule", dict(scheduled=T, unit="%", kind="major"))
    e.apply(T - 8 * MIN, "consensus", dict(value=.3))
    e.apply(T + SEC, "release", dict(value=.4, official_at=T))
    assert e.surprise() == pytest.approx(.1)
    e.apply(T + 2 * SEC, "consensus", dict(value=.9)); e.apply(T + 60 * MIN, "revision", dict(value=.5))
    assert e.surprise() == pytest.approx(.1) and e.first_value == .4 and e.value == .5 and len(e.versions) == 5
    # valeur attendue reçue dans le même message : pas un consensus préalable
    n = MacroEvent("y", "CPI", "CPI"); n.apply(T - MIN, "schedule", dict(scheduled=T)); n.apply(T + SEC, "consensus", dict(value=.3)); n.apply(T + SEC, "release", dict(value=.4, official_at=T))
    assert n.surprise() is None
    # heure effective inconnue : borne prudente sur l'horaire prévu
    u = MacroEvent("z", "CPI", "CPI"); u.apply(T - MIN, "schedule", dict(scheduled=T)); u.apply(T + SEC, "consensus", dict(value=.3)); u.apply(T + 5 * SEC, "release", dict(value=.4))
    assert u.surprise() is None
    assert standardized([.1] * 11, .1) is None and standardized([.1] * 12, .1) is None and standardized([.1, -.1] * 12, .1) == pytest.approx(.979, abs=1e-3)


def test_22_fusion_annulation_report_conference():
    b = MacroBook(msgs("10:00", eid="A") + msgs("10:03", kind="high", eid="B", fam="ISM", late=0))
    b.advance(at(DEMO_DAY, "10:05"))
    s = b.status("MES", at(DEMO_DAY, "10:05"), CFG)
    assert s["blocked"] and len(s["events"]) == 2 and hm(s["until"], sec=True) == "10:10:01"
    b = MacroBook(msgs("11:00", late=None)); b.advance(at(DEMO_DAY, "10:55"))
    assert b.status("MES", at(DEMO_DAY, "10:55"), CFG)["blocked"]
    b.receive(at(DEMO_DAY, "10:56"), "E1", "cancel", {})
    assert not b.status("MES", at(DEMO_DAY, "10:56"), CFG)["blocked"]
    b = MacroBook(msgs("11:00", late=None)); b.advance(at(DEMO_DAY, "10:40")); b.receive(at(DEMO_DAY, "10:41"), "E1", "postpone", dict(scheduled=at(DEMO_DAY, "13:00")))
    assert not b.status("MES", at(DEMO_DAY, "11:00"), CFG)["blocked"] and b.status("MES", at(DEMO_DAY, "12:50"), CFG)["blocked"]
    f = MacroBook(msgs("14:00", kind="fomc", fam="FOMC", conference=True, conf_start=at(DEMO_DAY, "14:30"), conf_end_sched=at(DEMO_DAY, "15:15")))
    f.advance(at(DEMO_DAY, "15:32"))
    s = f.status("MES", at(DEMO_DAY, "15:32"), CFG)
    assert s["blocked"] and s["open_ended"] and "conférence" in s["reason"]
    f.receive(at(DEMO_DAY, "15:33"), "E1", "conference_end", {})
    assert hm(f.status("MES", at(DEMO_DAY, "15:34"), CFG)["until"]) == "15:48"
    # une intention annulée par une suspension ne revient jamais ; l'arrêt d'urgence reste disponible
    e = engine(("MES",), start=at(DEMO_DAY, "10:19"), macro=MacroBook(msgs("10:30")))
    s = signal(e); e._arbitrate([s], e.now)
    assert s.status == "ordre en attente"
    while e.now < at(DEMO_DAY, "10:20") + SEC:
        quote(e, "MES", e.states["MES"].last, e.now + SEC)
    assert s.status == "annulé" and not e.intents and not e.risk.s.reservations
    e.advance(at(DEMO_DAY, "10:45")); trade(e, "MES", s.trigger + 5, e.now + 1)
    assert not e.trades and e.command("kill")[0] and e.killed
    # clôture forcée prioritaire même pendant une suspension
    e, ev = scenario_engine("demo"); e.command("start"); run(e, ev)
    assert all(hm(t.t_close) <= "15:56" for t in e.closed)


def test_23_reaction_resolution_et_futur():
    e, ev = scenario_engine("demo")
    for s in e.states.values():
        s.log_ticks = True
    T = at(DEMO_DAY, "10:30")
    run(e, ev, T + 40 * SEC)
    r = reaction(e.states["MES"], T, e.now)
    st = {p["s"]: p["status"] for p in r["points"]}
    assert st == {1: "ok", 5: "ok", 30: "ok", 60: "en attente", 300: "en attente", 900: "en attente", 3600: "en attente"} and r["ref_time"] < T
    first = [p for p in r["points"] if p["status"] == "ok"]
    i = next(i for i, x in enumerate(ev) if x[0] > T + 40 * SEC); run(e, ev[i:], T + 20 * MIN)
    again = reaction(e.states["MES"], T, e.now)["points"][:3]
    assert first == again and max(p["s"] for p in reaction(e.states["MES"], T, e.now)["points"] if p["status"] == "ok") == 900
    m = e.macro.events["DEMO-IPC"]
    assert m.official_at == T and m.received_at == T + 1_200_000
    st = state(); st.open_session(CAL.window(DEMO_DAY, st.cfg)); st.bar_event(st.cur.w.start, 1, 3, 1, 2, 50)
    x = reaction(st, T, T + 60 * MIN)
    assert not x["available"] and all(p["status"] == "N/D" for p in x["points"])
    # séance étendue en lecture seule : l'étude ne change pas la séance des indicateurs
    assert e.states["MES"].ext and e.states["MES"].cur.w.start == at(DEMO_DAY, "09:30")


def test_24_rapport_de_charge(tmp_path):
    import importlib.util
    sp = importlib.util.spec_from_file_location("charge", ROOT / "scripts" / "charge.py"); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    r = m.measure(seconds=1.5)
    assert [x["factor"] for x in r["runs"]] == [1, 5, 10]
    for x in r["runs"]:
        assert x["lost"] == 0 and x["n"] == x["sent"] and set(x["insts"]) == set(ROOTS) and x["p50"] <= x["p95"] <= x["p99"] <= x["max"] and x["queue_max"] >= 0
    assert r["fictive"] and "drift_ms" in r and "aucun flux de marché réel" in r["note"].lower()


def test_25_tout_hors_ligne(client, no_network):
    for m in ("demo", "paper"):
        assert client.get(f"/state?mode={m}").json()["fictive"]
    for k in ("rebond", "rejet", "plat"):
        s = client.post("/replay", json={"action": "load", "source": {"type": "scenario", "key": k}}).json()
        assert s["source"]["key"] == k
        client.post("/bot/start", json={}); client.post("/replay", json={"action": "seek", "t": s["now"] + 50 * MIN})
    client.post("/replay", json={"action": "load", "source": {"type": "scenario", "key": "demo"}})
    client.post("/bot/start", json={}); client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:45")})
    i = client.post("/analyses", json={}).json()["id"]
    for _ in range(200):
        a = client.get(f"/analyses/{i}").json()
        if a["status"] != "en cours":
            break
        time.sleep(.02)
    assert len(a["rows"]) == 6 and all(len(r["indicators"]) == 6 for r in a["rows"])
    assert client.get("/macro/calendar").json()["events"][0]["surprise"] == pytest.approx(.1)
    c = client.post("/compare-exits").json()
    assert c["same_entries"] and len(c["results"]) == 3
    assert client.get("/exports/journal?fmt=csv").text.count("\n") > 10 and client.get("/exports/trades?fmt=json").json()["donnees_fictives"] is True
    assert no_network == [] and client.get("/health").json()["network_contacted"] == []


def test_26_quota_429_conditions_et_decodeurs(tmp_path):
    clk = [1_800_000_000.0]
    calls = []
    ans = {"r": (200, {"etag": '"a"'}, (EX / "fed.xml").read_bytes())}

    def tr(url, h):
        calls.append((url, h)); return ans["r"]
    f = MS.Fetcher(tmp_path / "s", transport=tr, clock=lambda: clk[0])
    body, new = f.get("fed_monetary"); assert new and MS.decode_rss(body)[0]["title"].startswith("Federal Reserve")
    ans["r"] = (304, {}, b""); body, new = f.get("fed_monetary")
    assert not new and body and calls[-1][1]["If-None-Match"] == '"a"'
    ans["r"] = (429, {"retry-after": "900"}, b"")
    with pytest.raises(MS.QuotaExceeded):
        f.get("fed_monetary")
    n = len(calls)
    with pytest.raises(MS.QuotaExceeded, match="Prochain essai"):
        f.get("fed_monetary")
    assert len(calls) == n and f.cached("fed_monetary") and next(s for s in f.status() if s["id"] == "fed_monetary")["last_ok"]
    # conditions modifiées : arrêt net, sans autre domaine ni offre payante
    ans["r"] = (402, {}, b"")
    with pytest.raises(MS.TermsChanged):
        f.get("ust_nominal", "2026")
    n = len(calls)
    with pytest.raises(MS.TermsChanged):
        f.get("ust_nominal", "2026")
    assert len(calls) == n and next(s for s in f.status() if s["id"] == "ust_nominal")["status"] == "HORS LIGNE"
    with pytest.raises(MS.SourceError, match="non autorisé"):
        f.get("bls_api", url="https://example.com/x")
    # site du BLS : refus des programmes anonymes, contact facultatif transmis à lui seul
    ans["r"] = (403, {}, b"Access Denied")
    with pytest.raises(MS.TermsChanged, match="contact identifiable"):
        f.get("bls_ics")
    n = len(calls)
    with pytest.raises(MS.TermsChanged):
        f.get("bls_ics")
    assert len(calls) == n and all(h["User-Agent"] == "macroflow-local/2.3" for _, h in calls)
    for bad in ("a b@c.fr", "x\r\nCookie: 1", "(c)"):
        with pytest.raises(ValueError):
            f.set_contact(bad)
    f.set_contact("contact@exemple.fr"); clk[0] += 1e6
    ans["r"] = (200, {}, (EX / "calendrier.ics").read_bytes()); f.get("bls_ics")
    assert calls[-1][1]["User-Agent"] == "macroflow-local/2.3 (contact@exemple.fr)"
    ans["r"] = (200, {}, (EX / "fed.xml").read_bytes()); f.get("fed_monetary")
    assert calls[-1][1]["User-Agent"] == "macroflow-local/2.3" and "exemple.fr" not in json.dumps(f.status())
    f.set_contact("")
    # quota local
    ans["r"] = (200, {}, (EX / "bls.json").read_bytes())
    for _ in range(20):
        f.get("bls_api", "CUSR0000SA0")
    with pytest.raises(MS.QuotaExceeded):
        f.get("bls_api", "CUSR0000SA0")
    assert {u.split("/")[2] for u, _ in calls} <= MS.ALLOWED
    # décodeurs
    b = MS.decode_bls((EX / "bls.json").read_bytes())["CUSR0000SA0"]
    assert [r["period"] for r in b] == ["2025-02", "2026-01", "2026-02"] and b[-1]["preliminary"]
    assert MS.transform(b, "mensuel")[-1]["value"] == pytest.approx(.2) and MS.transform(b, "annuel")[-1]["value"] == pytest.approx(3.331, abs=1e-3)
    with pytest.raises(MS.QuotaExceeded):
        MS.decode_bls('{"status":"REQUEST_NOT_PROCESSED","message":["daily threshold reached"],"Results":{}}')
    t = MS.decode_treasury((EX / "tresor.xml").read_bytes())
    assert t[-1] == {"date": "2026-03-17", "BC_2YEAR": 3.55, "BC_10YEAR": 4.21}
    c = MS.decode_ics((EX / "calendrier.ics").read_bytes())
    assert hm(c[0]["scheduled"], NY) == "08:30" and MS.classify(c[1]["title"]) == ("NFP", "major")
    from macroflow.storage.db import CommonDB
    db = CommonDB(tmp_path / "c.sqlite")
    db.series_put("UST10Y", [{"period": r["date"], "value": r["BC_10YEAR"]} for r in t], "", ""); db.series_put("UST2Y", [{"period": r["date"], "value": r["BC_2YEAR"]} for r in t], "", "")
    assert MS.curve_metrics(db)["spread_10_2_bp"][-1]["value"] == pytest.approx(66)
    # le BLS répond « 200 » avec un refus de quota dans le corps : ni réussite affichée, ni nouvel appel avant le lendemain
    seen = []
    q = MS.Fetcher(tmp_path / "q", clock=lambda: clk[0], transport=lambda u, h, b=None: seen.append(u) or (200, {}, b'{"status":"REQUEST_NOT_PROCESSED","message":["daily threshold reached"],"Results":{}}'))
    r = [MS.sync(q, db, only=["bls_api"])[0] for _ in range(2)]; z = next(s for s in q.status() if s["id"] == "bls_api")
    assert not r[0]["ok"] and r[0]["message"] == "Quota quotidien du BLS atteint" and "Prochain essai" in r[1]["message"] and len(seen) == 1
    assert z["last_ok"] is None and z["status"] == "HORS LIGNE" and z["next_ok"] > clk[0]


def test_27_audit_dependances_domaines_couts():
    src = [p for d in ("server", "web/src", "scripts", "config") for p in (ROOT / d).rglob("*") if p.suffix in (".py", ".ts", ".tsx", ".json", ".ps1", ".css", ".mjs")] + [ROOT / "web/index.html", ROOT / "web/package.json", ROOT / "requirements.txt"]
    txt = {p: p.read_text("utf-8", "replace") for p in src}
    hosts = {h for t in txt.values() for h in re.findall(r"https?://([a-z0-9.\-]+)", t)}
    info = {"www.bea.gov", "apps.bea.gov", "data.bls.gov", "www.census.gov", "www.dol.gov", "fred.stlouisfed.org", "www.cmegroup.com", "www.newyorkfed.org", "data.ecb.europa.eu", "www.boj.or.jp", "www.w3.org", "schemas.microsoft.com", "127.0.0.1", "www.python.org", "nodejs.org", "pypi.org"}      # liens de consultation, espaces de noms XML et index des paquets libres
    web = {"cdn.jsdelivr.net", "files.pythonhosted.org", "github.com", "docs.python.org", "www.sqlite.org"}      # assemblage de la version navigateur, à la demande et sous empreinte SHA-256 ; lien d'installation
    assert hosts <= MS.ALLOWED | info | web, hosts - MS.ALLOWED - info - web
    assert not [str(p) for p, t in txt.items() if p.name != "page_navigateur.py" and re.search("|".join(web - {"github.com"}), t)] and not [str(p) for p, t in txt.items() if "server" in p.parts and "github.com" in t]
    paid = re.compile(r"\b(stripe|paypal|databento|polygon\.io|ibkr|ib_insync|tradovate|rithmic|openai|anthropic|alpaca|quandl|sentry|segment\.io)\b", re.I)
    assert not [(str(p), paid.search(t).group()) for p, t in txt.items() if paid.search(t)]
    assert not [str(p) for p, t in txt.items() if re.search(r"(api[_-]?key|secret|password)\s*[=:]\s*[\"'][^\"']+[\"']", t, re.I)]
    assert all(s["cost"] == 0 for s in MS.REGISTRY)
    # aucune ressource distante dans l'interface construite
    dist = ROOT / "web/dist"
    if dist.exists():
        for p in [dist / "index.html", *dist.glob("assets/*.css")]:
            assert not re.search(r"(src|href)=\"https?:|url\(['\"]?https?:", p.read_text("utf-8"))
    # licences libres
    ok = re.compile(r"MIT|BSD|Apache|PSF|Python Software|MPL|ISC|OFL|Zlib|CC0", re.I)
    for line in (ROOT / "requirements.txt").read_text().splitlines():
        name = re.split(r"[=<>; \[]", line.strip())[0]
        if name and not name.startswith("#") and name != "colorama":
            m = metadata.metadata(name)
            lic = " ".join(filter(None, [m.get("License-Expression"), m.get("License"), *(c for c in m.get_all("Classifier") or [] if "License" in c)]))
            assert ok.search(lic), (name, lic[:80])
    # frais simulés comptés dans le résultat
    e, ev = scenario_engine("rebond"); e.command("start"); run(e, ev)
    t = e.closed[0]
    assert t.fees == 2 * t.entry_qty * 100 and t.net_cents() == t.gross_cents() - t.fees
