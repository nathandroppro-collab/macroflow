"""Exports de plateformes et gros fichiers. Les fichiers sont fabriqués par le générateur fictif, dans la forme des exports de NinjaTrader et de Sierra Chart."""
import importlib.util, json, random
from datetime import date
from pathlib import Path
import numpy as np
from macroflow.adapters import bulk as BK, files as FL, formats as FM
from macroflow.instruments import expected_last_trade, month_of
from macroflow.timeutil import MIN, SEC

NMAX, ROOT = 12, Path(__file__).resolve().parents[1]
_s = importlib.util.spec_from_file_location("exemples", ROOT / "scripts" / "generer_exemples.py")
EX = importlib.util.module_from_spec(_s); _s.loader.exec_module(EX)
lignes, ninja, scid = (lambda root, n=NMAX: EX.lines(root, n)), EX.ninja, EX.scid


def envoyer(client, p):
    return client.post("/imports/validate", files={"file": (p.name, p.read_bytes(), "application/octet-stream")}).json()


def enregistrer(client, v, **k):
    c = {s: {"month": (x["last_trade"] or "")[:7], "last_trade": x["last_trade"]} for s, x in v["contracts"].items()}
    return client.post("/imports", json={"token": v["token"], "name": "Essai", "kind": v["kind"], "mapping": v["mapping"], "timezone": "UTC", "rights": True, "contracts": c, "signed_by_source": bool(v["format"]["signed"]), "calendar": {"name": "règles", "rules": True}, "source": "exemple", **k})


def test_symboles_et_echeances():
    """Contrat lu dans le nom du fichier, mois et troisième vendredi ; aucune date proposée pour l'or ni pour un symbole continu."""
    N = {"MES 03-26.Last.txt": "MES 03-26", "MESH26_FUT_CME.scid": "MESH26", "CME_MINI_MNQ1!, 1.csv": "MNQ1!", "export MGCJ6.csv": "MGCJ6", "MESSAGE.csv": "", "ESH26.scid": "", "a" * 32 + "-MNQ 06-26.Last.txt": "MNQ 06-26"}
    assert {n: FM.contract_of(Path(n)) for n in N} == N and all(FL.root_of(c) == c[:3] for c in N.values() if c)
    assert [month_of(s, 2026) for s in ("MESH26", "MES 03-26", "MNQU6", "MESZ9", "MGCJ26", "MES1!", "MES")] == ["2026-03", "2026-03", "2026-09", "2029-12", "2026-04", "", ""]
    assert [expected_last_trade(s, 2026) for s in ("MESH26", "MNQ 06-26", "MESU26", "MESZ26", "MGCJ26", "MES1!")] == [date(2026, 3, 20), date(2026, 6, 19), date(2026, 9, 18), date(2026, 12, 18), None, None]


def test_lecture_par_blocs_identique(tmp_path):
    """Fichiers truffés d'erreurs, de doublons, de fuseaux mêlés et de trous de numérotation : même rapport, mêmes données, au nombre près, que ligne par ligne."""
    import pyarrow.parquet as pq
    R, n = random.Random(4), 9000
    T = lambda i: f"2026-03-0{2 + i * 4 // n}T{14 + (i * 4 % n) * 6 // n:02d}:{R.randrange(60):02d}:{R.randrange(60):02d}.{R.randrange(10**6):06d}"
    L = ["event_time_utc,received_at_utc,instrument_id,price,quantity,aggressor_side,trade_id,sequence"]
    for i in range(n):
        t, x, con = T(i), R.random(), R.choice(["MESH6", "MNQH6", "MGCJ6"])
        px, q, s, tid, z, rc, sq = f"{R.randrange(20000, 30000) * (.1 if con[:3] == 'MGC' else .25):.2f}", str(R.randrange(1, 9)), R.choice(["BUY", "SELL", "UNKNOWN", "buy", "", " Sell"]), f"T{i}", "Z", t + "Z", str(i)
        if x < .01: px = R.choice(["6900.13", "-5", "abc", "", "6 900,25", "1e3"])
        elif x < .02: q = R.choice(["0", "-1", "2.5", "3.0", "x", ""])
        elif x < .03: s = R.choice(["A", "acheteur"])
        elif x < .04: con = R.choice(["ESH6", "", "SPY", " MESH6 "])
        elif x < .05: t, z = R.choice(["2026-13-01T00:00:00", "2026-02-30T10:00:00", "2024-02-29T15:00:00", "", "hier", "2026-03-02 15:30"]), ""
        elif x < .06: tid = f"T{max(0, i - R.randrange(1, 2000))}"
        elif x < .07: rc = R.choice(["", "2026-03-01T00:00:00Z", "non"])
        elif x < .08: sq = R.choice(["", "x", "12.0"])
        elif x < .09: z = "+01:00"
        elif x < .10: tid = ""
        L.append(",".join([t + z if t else "", rc, con, px if "," not in px else f'"{px}"', q, s, tid, sq]))
    a = tmp_path / "t.csv"; a.write_text("\n".join(L) + "\n", "utf-8"); H = L[0].split(",")
    Q = ["ts;contrat;bid;bsz;ask;asz"]
    for i in range(n):
        b = R.randrange(20000, 30000) * .25
        Q.append(";".join([T(i).replace("T", " "), "MESH6" if R.random() < .98 else "NQH6", f"{b:.2f}" if R.random() < .99 else "x", str(R.randrange(0, 60)), f"{b + .25 * R.choice([1, 1, 1, 2, 0]):.2f}", str(R.randrange(1, 60))]))
    c = tmp_path / "q.csv"; c.write_text("\n".join(Q) + "\n", "utf-8")
    X = lignes("MES", 2); d = ninja(tmp_path / "MES 03-26.Last.txt", X); e = scid(tmp_path / "MESH26_FUT_CME.scid", X)
    d.write_text("20260231 101010 0000000;6900;6900;6900.25;1\nxx;1;2;3;4\n20260302 101010;6900;6900.25;6900;1\n" + d.read_text())
    J = [(a, "trades", {k: k for k in H}, "UTC", None), (a, "trades", {k: k for k in H if k not in ("received_at_utc", "trade_id", "sequence", "aggressor_side")}, "UTC", 1_772_600_000 * SEC),
         (c, "quotes", {"event_time_utc": "ts", "instrument_id": "contrat", "best_bid": "bid", "bid_size": "bsz", "best_ask": "ask", "ask_size": "asz"}, "America/Chicago", None), (d, "trades", FL.preview(d)["mapping"], "America/New_York", None), (e, "trades", FL.preview(e)["mapping"], "UTC", None)]
    for p, kind, m, tz, since in J:
        cols, r = FL.parse(p, kind, m, tz, since=since); q = BK.run(p, kind, m, tz, tmp_path / "o.parquet", since); jr, jq = r.pop("joined", None), q.pop("joined", None)
        assert json.dumps(r, sort_keys=True) == json.dumps(q, sort_keys=True), p.name
        assert r["valid"] > 1000 and (r["errors"] or p in (e,)) and cols == pq.read_table(tmp_path / "o.parquet").to_pydict(), p.name
        assert (jr is None) == (jq is None) == (p not in (d, e)) and (jr is None or jr.pop("cols") == pq.read_table(jq.pop("cols")).to_pydict() and jr == jq and jr["rows"] > 1000)


def test_export_ninjatrader_de_bout_en_bout(client, tmp_path):
    """Format reconnu, contrat et échéance proposés, mauvais fuseau refusé avant tout enregistrement, puis mêmes barres que la source. Le sens étant déduit, le bot attend."""
    L = lignes("MES"); v = envoyer(client, ninja(tmp_path / "MES 06-26.Last.txt", L))
    assert v["format"]["id"] == "nt-replay" and v["format"]["signed"] is False and v["mapping"]["instrument_id"] == "=MES 06-26" and not v["missing"] and v["contracts"] == {"MES 06-26": {"last_trade": "2026-06-19"}}
    r = enregistrer(client, v); assert not r.json()["ok"] and r.json()["timezone"]["suggestion"] == "America/New_York" and client.get("/datasets").json() == []
    r = enregistrer(client, v, timezone="America/New_York").json(); m = r["dataset"]; assert r["report"]["valid"] == len(L) and r["report"]["timezone"]["ok"] and r["report"]["joined"]["rows"] > 5000 and not r["report"]["joined"]["sized"]
    assert m["level"] == "B" and m["capabilities"]["MES"]["CVD"] == "estimé" and m["capabilities"]["MES"]["Exécution simulée"] == "à la transaction"
    client.post("/replay", json={"mode": "replay", "action": "load", "source": {"type": "dataset", "key": m["id"]}}); s = client.get("/state?mode=replay").json(); client.post("/replay", json={"mode": "replay", "action": "seek", "t": s["now"] + 40 * MIN})
    k = L[-1][0] - 400 * MIN; k = [x for x in L if x[0] > k]; C = {b[0]: b for b in client.get("/chart?inst=MES&mode=replay").json()["rows"]}; t0 = k[0][0] // MIN * MIN
    for i in range(20):
        x = [y for y in k if t0 + i * MIN <= y[0] < t0 + (i + 1) * MIN]; p = [y[1] for y in x]
        assert C[t0 + i * MIN][1:6] == [p[0], max(p), min(p), p[-1], sum(y[4] for y in x)]
    g = {x["key"]: x for x in client.get("/conditions?inst=MES&mode=replay").json()["gates"]}; assert not g["signed"]["ok"] and g["signed"]["value"] == "estimés" and g["quote"]["ok"] and g["warm"]["ok"]


def test_fichier_sierra_puis_bot(client, tmp_path):
    """Fichier .scid à prix en centièmes : heures UTC, sens lu dans les volumes au bid et à l'ask. Source déclarée signée : niveau A et bot simulé actif."""
    L = lignes("MNQ"); v = envoyer(client, scid(tmp_path / "MNQM26_FUT_CME.scid", L)); assert v["format"]["id"] == "scid" and any("0,01" in x for x in v["format"]["notes"]) and v["contracts"] == {"MNQM26": {"last_trade": "2026-06-19"}}
    m = enregistrer(client, v, signed_by_source=True).json(); assert m["report"]["valid"] == len(L) and m["report"]["signed_pct"] > 95 and m["dataset"]["level"] == "A"
    ds = m["dataset"]["id"]; p = client.get(f"/datasets/{ds}/plan").json(); assert not p["block"] and p["agreement"]["MNQ"] > 95 and len(p["days"]) == NMAX
    c = envoyer(client, ROOT / "samples/macro/calendrier-historique-fictif.csv"); assert client.post(f"/macro/import?token={c['token']}&dataset={ds}", json={}).json()["ok"]
    for d in p["days"][-2:]:
        client.post("/replay", json={"mode": "replay", "action": "load", "source": {"type": "dataset", "key": ds, "day": d}}); client.post("/bot/start", json={"mode": "replay"}); s = client.get("/state?mode=replay").json()
        client.post("/replay", json={"mode": "replay", "action": "seek", "t": s["now"] + 60 * MIN}); g = {x["key"]: x["ok"] for x in client.get("/conditions?inst=MNQ&mode=replay").json()["gates"]}; assert all(g.values()), g
    assert any(x["msg"].startswith("Ordre d'entrée stop soumis") for x in client.get("/journal?mode=replay").json())


def test_controle_du_fuseau():
    """Cotation presque continue : la pause de 17 h à 18 h trahit un mauvais fuseau et désigne le bon. Fichier trop court : aucun avis."""
    t0 = 1_772_427_600 * SEC                               # lundi 2 mars 2026, 00:00 à New York, 05:00 UTC
    t = np.arange(t0 - 6 * 3600 * SEC, t0 + 4 * 86400 * SEC + 17 * 3600 * SEC, 20 * SEC); h = ((t - t0) // (3600 * SEC)) % 24; t = t[h != 17]
    for z, dec in (("America/New_York", -5), ("America/Chicago", -6), ("Europe/Paris", 1)):
        c = FL.Clock(); c.add(t + dec * 3600 * SEC, np.ones(len(t), np.int64)); r = c.check(); assert r["ok"] is False and r["suggestion"] == z and "17 h" in r["text"], z       # heures locales lues comme si elles étaient en UTC
    c = FL.Clock(); c.add(t, np.ones(len(t), np.int64)); assert c.check()["ok"] and "pause" in c.check()["text"]
    c = FL.Clock(); c.add(t[:50], np.ones(50, np.int64)); assert c.check()["ok"] is None
