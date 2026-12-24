"""Fourchette cible des Fed Funds et banques centrales en option. Formats des réponses réelles du 24/12/2026, valeurs inventées pour le test."""
import json
import pytest
from datetime import date, timedelta
from macroflow.macro_releases import sources as MS

OPT = {"ecb_press", "ecb_rates", "boe_news"}
row = lambda d, lo, hi, ef, **k: {"effectiveDate": d, "type": "EFFR", "percentRate": ef, "percentPercentile1": ef, "targetRateFrom": lo, "targetRateTo": hi, "volumeInBillions": 80, "revisionIndicator": "", **k}
NYF = [row("2026-03-19", 1.25, 1.5, 1.33), row("2026-03-18", 1.5, 1.75, 1.58), row("2026-03-17", 1.5, 1.75, 1.57)]
ECB = b"KEY,FREQ,REF_AREA,CURRENCY,PROVIDER_FM,INSTRUMENT_FM,PROVIDER_FM_ID,DATA_TYPE_FM,TIME_PERIOD,OBS_VALUE\r\nFM.D.U2.EUR.4F.KR.DFR.LEV,D,U2,EUR,4F,KR,DFR,LEV,2026-03-18,1.5\r\nFM.D.U2.EUR.4F.KR.DFR.LEV,D,U2,EUR,4F,KR,DFR,LEV,2026-03-17,1.75\r\nFM.D.U2.EUR.4F.KR.DFR.LEV,D,U2,EUR,4F,KR,DFR,LEV,2026-03-19,\r\n"
RSS = lambda t, d: f'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title><item><guid isPermaLink="false">{{A7}}</guid><link>https://www.bankofengland.co.uk/x</link><title>{t}</title><pubDate>{d}</pubDate></item></channel></rss>'.encode()


def fetcher(tmp, calls, nyf=None):
    def tr(url, h, b=None):
        calls.append((url, h))
        return 200, {}, json.dumps({"refRates": NYF if nyf is None else nyf}).encode() if "newyorkfed" in url else ECB if "data-api.ecb" in url else RSS("Décision fictive", "Thu, 19 Mar 2026 14:15:00 +0100") if "www.ecb" in url else RSS("Compte rendu fictif", "Thu, 19 Mar 2026 12:00:00 Z")
    return MS.Fetcher(tmp, transport=tr)


def test_fourchette_cible_decodee_et_verifiee():
    """Une réponse donne taux effectif et fourchette, triés par date. Une borne absente reste absente, une fourchette inversée est refusée."""
    d = MS.decode_nyfed(json.dumps({"refRates": [*NYF, {**row("2026-03-16", None, 1.75, 1.56)}, {**row("2026-03-16", 0, 9, 9), "type": "OBFR"}]}))
    assert [r["period"] for r in d["NYF_TARGET_HIGH"]] == ["2026-03-16", "2026-03-17", "2026-03-18", "2026-03-19"] and [r["value"] for r in d["NYF_TARGET_LOW"]] == [1.5, 1.5, 1.25] and d["NYF_EFFR"][-1] == {"period": "2026-03-19", "value": 1.33}
    for lo, hi in ((1.75, 1.5), (0, 5)):
        with pytest.raises(MS.SourceError, match="incohérente"):
            MS.decode_nyfed(json.dumps({"refRates": [row("2026-03-17", lo, hi, 1.6)]}))
    assert MS.decode_ecb(ECB) == [{"period": "2026-03-17", "value": 1.75}, {"period": "2026-03-18", "value": 1.5}]


def test_options_eteintes_puis_choisies(tmp_path):
    """Éteintes par défaut, la BCE et la Banque d'Angleterre ne sont jamais contactées. Allumées, elles le sont une fois par rythme autorisé."""
    from macroflow.storage.db import CommonDB
    calls, db = [], CommonDB(tmp_path / "c.sqlite"); f = fetcher(tmp_path / "s", calls)
    r = MS.sync(f, db, only={"nyfed_effr", *OPT}); assert [x["id"] for x in r] == ["nyfed_effr"] and r[0]["ok"] and len(calls) == 1
    for sid in OPT:
        with pytest.raises(MS.SourceError, match="activez-la"):
            f.get(sid)
    f.enabled = set(OPT); r = MS.sync(f, db, only=OPT); assert {x["id"] for x in r} == OPT and all(x["ok"] for x in r) and len(calls) == 4
    assert {MS.feed_name(n["feed"]) for n in db.news()} == {"BCE", "Banque d'Angleterre"} and all(n["published"] for n in db.news()) and db.series_get("ECB_DFR")[-1]["value"] == 1.5
    MS.sync(f, db, only=OPT); f.enabled = set(); MS.sync(f, db, only=OPT); assert len(calls) == 4 and all(h["User-Agent"] == "macroflow-local/2.3" for _, h in calls)
    assert {x["id"]: (x["optional"], x["enabled"]) for x in f.status()} == {x["id"]: (x["id"] in OPT, x["id"] not in OPT) for x in MS.REGISTRY}


def test_relecture_des_quinze_derniers_jours(tmp_path):
    """Premier appel : six ans. Ensuite, quinze jours : un taux corrigé par la source garde ses deux versions datées."""
    from macroflow.storage.db import CommonDB
    calls, db, box = [], CommonDB(tmp_path / "c.sqlite"), [NYF]; f = MS.Fetcher(tmp_path / "s", transport=lambda u, h, b=None: calls.append(u) or (200, {}, json.dumps({"refRates": box[0]}).encode()))
    MS.sync(f, db, only={"nyfed_effr"}); assert "-01-01&" in calls[0]
    box[0] = [row("2026-03-19", 1.25, 1.5, 1.34)]; f.st("nyfed_effr")["last_ok"] = None; r = MS.sync(f, db, only={"nyfed_effr"})[0]
    assert f"startDate={date(2026, 3, 19) - timedelta(15)}" in calls[1] and r["message"].startswith("1 ") and db.series_get("NYF_EFFR")[-1]["value"] == 1.34 and [(x["old"], x["value"]) for x in db.series_revisions(0)] == [(1.33, 1.34)]
    box[0] = []; f.st("nyfed_effr")["last_ok"] = None; r = MS.sync(f, db, only={"nyfed_effr"})[0]; assert not r["ok"] and "aucune valeur" in r["message"] and len(db.series_get("NYF_EFFR")) == 3


def test_fourchette_et_options_dans_l_application(client):
    """Séries affichées avec leur source et la mention exigée ; résumé du matin daté ; choix des options conservé."""
    hub = client.app.state.hub; hub.fetch.transport = fetcher(hub.fetch.dir, []).transport
    s = client.get("/macro/series").json(); assert s["notice"] is None and {"NYF_TARGET_LOW", "NYF_TARGET_HIGH", "NYF_EFFR"} <= {x["id"] for x in s["expected"]} and "ECB_DFR" not in {x["id"] for x in s["expected"]}
    assert not any("Fed Funds" in x["label"] for x in s["unavailable"])
    assert client.post("/feeds/test?sid=ecb_rates").json()["message"].startswith("Source en option") and client.post("/macro/sources/bls_api/enable").status_code == 422
    assert client.post("/macro/sources/ecb_rates/enable").json()["enabled"] == ["ecb_rates"] and hub.common.get("macro_options") == ["ecb_rates"] and client.post("/feeds/test?sid=ecb_rates").json()["ok"]
    assert "ECB_DFR" in {x["id"] for x in client.get("/macro/series").json()["expected"]} and client.post("/macro/sources/ecb_rates/enable?on=false").json()["enabled"] == []
    MS.sync(hub.fetch, hub.common, only={"nyfed_effr"}); s = client.get("/macro/series?ids=NYF_TARGET_LOW,NYF_TARGET_HIGH").json()
    a = {x["id"]: x for x in s["available"]}; assert a["NYF_TARGET_HIGH"]["source"] == "Fed de New York" and a["NYF_TARGET_HIGH"]["theme"] == "Fed" and "newyorkfed.org" in s["notice"] and [r["value"] for r in s["data"]["NYF_TARGET_LOW"]] == [1.5, 1.5, 1.25]
    m = client.get("/macro/morning").json(); L = [l for x in m["sections"] for l in x["lines"] if "Fourchette" in l["text"]]
    assert L[0]["text"] == "Fourchette cible des Fed Funds : 1,25 à 1,50 % au 19/03/2026, en vigueur depuis le 19/03/2026 ; taux effectif 1,33 % au 19/03/2026" and L[0]["source"] == "Fed de New York" and "fourchette cible de la Fed" not in m["missing"]
