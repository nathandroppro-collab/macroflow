"""Mêmes demandes posées à deux façons de faire tourner le serveur, et mise de côté de ce qui dépend de l'heure ou d'un tirage d'identifiant."""
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
MIN = 60_000_000
LIBRES = {"run", "id", "created", "at", "analysis_id", "exported", "seconds", "cache", "first_ms", "total_ms", "elapsed_ms", "ms", "uptime_s", "started", "imported", "received", "clock"}


TIRE = re.compile(r"\b(demo-demo|essai|IMP)-[0-9a-f]{6}\b")


def neutre(x):
    """Copie sans les champs libres ni les identifiants tirés au sort."""
    if isinstance(x, dict):
        return {k: neutre(v) for k, v in x.items() if k not in LIBRES}
    if isinstance(x, (list, tuple)):
        return [neutre(v) for v in x]
    return TIRE.sub(r"\1", x) if isinstance(x, str) else x


async def derouler(appel, attendre):
    """appel(méthode, chemin, corps=None, fichier=None) -> (statut, réponse)."""
    out = []

    async def note(nom, *a, **k):
        s, r = await appel(*a, **k)
        out.append([nom, s, neutre(r)])
        return r

    async def suivre(chemin):
        while (r := (await appel("GET", chemin))[1])["status"] == "en cours":
            await attendre(.02)
        return r
    s = await note("état", "GET", "/state?mode=demo")
    await note("bot", "POST", "/bot/start", {"mode": "demo"})
    await note("une bougie", "POST", "/replay", {"mode": "demo", "action": "step", "step": "bar"})
    i = (await appel("POST", "/analyses", {"mode": "demo"}))[1]["id"]
    out.append(["analyse", 200, neutre((await suivre(f"/analyses/{i}"))["rows"])])
    await note("avance", "POST", "/replay", {"mode": "demo", "action": "seek", "t": s["now"] + 45 * MIN})
    for u in ("/chart?inst=MES&mode=demo", "/chart?inst=MNQ&tf=5&mode=demo", "/footprint?inst=MGC&mode=demo", "/conditions?inst=MES&mode=demo", "/journal?mode=demo", "/trades?mode=demo", "/executions?mode=demo", "/equity?mode=demo"):
        await note(u.split("?")[0], "GET", u)
    await note("options fictives", "POST", "/gex/demo", {"mode": "demo", "inst": "MES"})
    await note("options", "GET", "/gex?mode=demo&inst=MES")
    ds = None
    for kind, f in (("trades", "transactions.csv"), ("quotes", "cotations.csv")):
        v = (await appel("POST", "/imports/validate", fichier=ROOT / "samples" / "petit" / f))[1]
        r = (await appel("POST", "/imports", {"token": v["token"], "name": "Essai", "kind": kind, "mapping": v["mapping"], "timezone": "UTC", "rights": True, "fictive": True, "source": "exemple", "dataset": ds}))[1]
        ds = r["dataset"]["id"]
        out.append([f"import {kind}", 200, neutre({**r["report"], "niveau": r["dataset"]["level"]})])
    await note("séances", "GET", f"/datasets/{ds}/plan")
    await note("jeu chargé", "POST", "/replay", {"mode": "replay", "action": "load", "source": {"type": "dataset", "key": ds}})
    i = (await appel("POST", "/backtests", {"plan": "single", "sessions": 5}))[1]["id"]
    j = await suivre(f"/backtests/{i}")
    out.append(["étude", 200, [j["status"], j["done"], [neutre([r["label"], r["metrics"], r["trades"]]) for r in j["results"]]]])
    return out
