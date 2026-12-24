"""Contrôle rapide d'un serveur MACROFLOW en marche : l'analyse, le bot simulé, un export. Bibliothèque standard seulement.

    python scripts/controle.py [--port 8230]          serveur déjà lancé ; attend jusqu'à trois minutes
    python scripts/controle.py --junit resultats.xml  résume des tests pytest

Sur les machines de GitHub, le résultat est aussi écrit en annotations de l'exécution.
"""
from __future__ import annotations
import argparse, json, os, platform, sys, time, urllib.error, urllib.request
import xml.etree.ElementTree as ET

CI = os.environ.get("GITHUB_ACTIONS") == "true"
OK: list[str] = []


def say(kind, title, text):
    """Annotation lisible depuis l'API de GitHub, sinon simple ligne."""
    esc = lambda s: str(s).replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    print(f"::{kind} title={esc(title).replace(':', '%3A').replace(',', '%2C')}::{esc(text)}" if CI else f"{title} : {text}", flush=True)


def check(name, cond, detail=""):
    if not cond:
        say("error", "Contrôle", f"{name} : ÉCHEC {detail}")
        sys.exit(1)
    OK.append(name)
    print(f"ok  {name}{' : ' + detail if detail else ''}", flush=True)


def server(port):
    base = f"http://127.0.0.1:{port}"

    def call(path, body=None):
        q = urllib.request.Request(base + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(q, timeout=30) as r:
            return r.read()
    get = lambda p: json.loads(call(p))
    t0 = time.time()
    while True:
        try:
            h = get("/health"); break
        except (OSError, urllib.error.URLError):
            if time.time() - t0 > 180:
                check("serveur joignable", False, f"aucune réponse sur {base} en 180 s")
            time.sleep(.5)
    check("serveur local", h["status"] == "ok" and h["real_trading"] is False and h["cost_eur"] == 0, f"version {h['version']}, Python {h['python']}, {h['os']}")
    check("interface servie", b"<div id=\"root\">" in call("/"))
    s = get("/state")
    check("démo préchauffée", set(s["insts"]) == {"MES", "MNQ", "MGC"} and s["prep"]["sessions"] >= 10, f"préparation {s['prep']['seconds']} s")
    i = json.loads(call("/analyses", {}))["id"]
    while (a := get(f"/analyses/{i}"))["status"] == "en cours":
        time.sleep(.02)
    R = a["rows"]
    check("analyse des trois actifs", len(R) == 6 and all(sum(r["scores"].values()) == 100 and r["available"] == 6 for r in R), f"complète en {a['total_ms']:.0f} ms")
    call("/bot/start", {})
    call("/replay", {"action": "seek", "t": s["now"] + 12 * 60 * 1_000_000})
    X = get("/executions")
    check("bot simulé", len(X) >= 3 and len({x["exec_id"] for x in X}) == len(X), f"{len(X)} exécutions simulées")
    check("export", call("/exports/executions?fmt=csv").decode("utf-8-sig").startswith("execution;ordre;trade"))
    check("aucune adresse externe contactée", get("/health")["network_contacted"] == [])
    say("notice", f"Contrôle sur {platform.system()}", f"{len(OK)} contrôles réussis. Python {h['python']}, {h['os']}, {h['cpu']} cœurs. Préparation {s['prep']['seconds']} s, analyse complète {a['total_ms']:.0f} ms.")


def tests(path):
    if not os.path.isfile(path):
        say("error", "Tests", f"aucun résultat : {path} n'a pas été écrit")
        return 1
    n = {"réussis": 0, "échecs": 0, "non exécutés": 0}
    for c in ET.parse(path).getroot().iter("testcase"):
        bad = next((c.find(k) for k in ("failure", "error") if c.find(k) is not None), None)
        k = "échecs" if bad is not None else "non exécutés" if c.find("skipped") is not None else "réussis"
        n[k] += 1
        print(f"{k[:-1]:<12} {float(c.get('time') or 0):7.1f} s  {c.get('name')}")
        if bad is not None:
            say("error", c.get("name"), (bad.get("message") or "")[:900] + "\n" + "\n".join((bad.text or "").strip().splitlines()[-12:])[:1800])
    say("notice", f"Tests sur {platform.system()} {platform.release()}", ", ".join(f"{v} {k}" for k, v in n.items()) + f". Python {platform.python_version()}, {platform.machine()}.")
    return 1 if n["échecs"] or not n["réussis"] else 0


if __name__ == "__main__":
    for f in (sys.stdout, sys.stderr):
        f.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Contrôle d'une installation de MACROFLOW")
    p.add_argument("--port", type=int, default=8230)
    p.add_argument("--junit")
    o = p.parse_args()
    sys.exit(tests(o.junit) if o.junit else server(o.port))
