"""Les fichiers fournis dans samples/ s'importent et donnent les résultats annoncés dans samples/LISEZMOI.md."""
from pathlib import Path
import pytest
from helpers import *
from test_50_complements import upload, imp
S = Path(__file__).resolve().parents[1] / "samples"


def test_petit_jeu_verifiable_a_la_main(client):
    """Petit jeu : VWAP, variance, delta, couverture et empilement égaux au calcul à la main."""
    a = imp(client, S / "petit/transactions.csv", "petit", fictive=True)
    assert a["report"]["errors"] == 0 and a["report"]["valid"] == 12
    a = imp(client, S / "petit/cotations.csv", "petit", fictive=True, dataset=a["dataset"]["id"])["dataset"]
    assert a["level"] == "A"
    client.post("/replay", json={"mode": "replay", "action": "load", "source": {"type": "dataset", "key": a["id"]}})
    client.app.state.hub.rts["replay"].t1 = at(DEMO_DAY, "09:40")
    client.post("/replay", json={"mode": "replay", "action": "seek", "t": at(DEMO_DAY, "09:33") + 200_000})
    r = client.get("/chart?inst=MES&mode=replay").json()["rows"]
    assert len(r) == 3
    v = [6900.40, (6900.40 * 1000 + 6900.50 * 120) / 1120]
    assert r[0][6] == pytest.approx(v[0]) and r[0][7] == pytest.approx(.0275 ** .5, abs=1e-4) and r[1][6] == pytest.approx(v[1], abs=1e-4)
    assert [x[9] for x in r] == [600, 40, 180] and r[2][8] == 820
    m = client.app.state.hub.rts["replay"].eng.states["MES"].cur.minutes
    assert m[1].D == .4 and m[1].cov == pytest.approx(83.333, abs=1e-3) and m[2].d3 is None                # couverture sous 90 % : D3 N/D
    f = client.get("/footprint?inst=MES&mode=replay").json()["bars"][2]
    assert [(x[0], x[1], x[2], x[4]) for x in f["rows"]] == [(6901.5, 0, 120, 2), (6901.25, 40, 90, 2), (6901.0, 30, 60, 2), (6900.75, 20, 0, 0)]


def test_autres_exemples(client):
    """Bougies, calendrier, séries et chaîne d'options fournis dans samples/ : tous importables."""
    a = imp(client, S / "petit/bougies.csv", "bougies", fictive=True)["dataset"]
    assert a["level"] == "C"
    r = client.post(f"/macro/import?token={upload(client, S / 'macro/calendrier-historique-fictif.csv')['token']}&dataset={a['id']}").json()
    assert r["ok"] and r["count"] == 2 and not r["errors"] and r["note"] == ""
    r = client.post(f"/macro/import-series?token={upload(client, S / 'macro/serie-fictive.csv')['token']}").json()
    assert r["imported"] == {"IMP_DEMO_PCE": 12} and not r["errors"]
    assert len(client.post(f"/macro/import-series?token={upload(client, S / 'macro/tableau-bea-fictif.csv')['token']}").json()["lines"]) == 2
    g = client.post(f"/gex/import?token={upload(client, S / 'options/chaine-MES-fictive.csv')['token']}&inst=MES&mode=demo&matched=true&fictive=true").json()["report"]
    assert g["valid"] == 210 and g["errors"] == 0 and g["matched"]
    x = client.get("/gex?inst=MES").json()
    assert x["snapshot"]["ok"] and x["status"] == "informatif" and "FICTIF" in x["reason"]


def test_flux_exemple():
    """Fichier de flux continu fourni : lu en entier, dans l'ordre, sans erreur."""
    from macroflow.market_local.tail import Tail
    t = Tail(S / "flux/flux-fictif.csv"); L = t.poll()
    assert len(L) > 500 and t.errors == 0 and {e[2] for e in L} == set(ROOTS) and [e[0] for e in L] == sorted(e[0] for e in L) and t.backlog == 0


def test_long_jeu_importable(client):
    """Jeu long de 13 séances : importé, rejoué, avec des trades."""
    p = S / "long/transactions-fictives.parquet"
    if not p.exists():
        pytest.skip("jeu long absent : python scripts/generer_exemples.py --long")
    a = imp(client, p, "long", fictive=True)["dataset"]
    a = imp(client, S / "long/cotations-fictives.parquet", "long", fictive=True, dataset=a["id"])["dataset"]
    assert a["level"] == "A" and set(a["capabilities"]) == set(ROOTS)
    s = client.post("/replay", json={"mode": "replay", "action": "load", "source": {"type": "dataset", "key": a["id"]}}).json()
    client.post("/bot/start", json={"mode": "replay"})
    s = client.post("/replay", json={"mode": "replay", "action": "seek", "t": at(DEMO_DAY, "10:30")}).json()
    assert client.get("/trades?mode=replay").json() and s["day"] == str(DEMO_DAY)
