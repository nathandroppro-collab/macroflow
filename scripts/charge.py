"""Mesure de charge locale : réception -> indicateurs à jour, trois actifs, débits 1x, 5x et 10x. Données FICTIVES.

    python scripts/charge.py                       écrit docs/RAPPORT_CHARGE.md
    python scripts/charge.py --note "avant ..."    ajoute une mesure commentée à l'historique, pour comparer avant et après un changement
"""
from __future__ import annotations
import argparse, gc, json, os, platform, shutil, socket, statistics, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
from macroflow import __version__                                         # noqa: E402
from macroflow.telemetry.meter import quantiles                           # noqa: E402
from macroflow.engine import factory as F                                 # noqa: E402
from macroflow.engine.factory import scenario_engine, run                 # noqa: E402
from macroflow.adapters.synthetic import DEMO_DAY                         # noqa: E402
from macroflow.timeutil import at                                         # noqa: E402

BASE = 1000            # événements par seconde, trois actifs réunis : cent fois le débit moyen de la démo


def one(factor, seconds):
    """Arrivées à cadence fixe ; la latence compte l'attente en file (aucune omission coordonnée)."""
    e, ev = scenario_engine("demo")
    e.command("start")
    t0 = at(DEMO_DAY, "10:00")
    i = next(k for k, x in enumerate(ev) if x[0] > t0)
    run(e, ev[:i])
    n = min(int(BASE * factor * seconds), len(ev) - i)
    L, insts, dt, qmax = [], {}, 1 / (BASE * factor), 0
    before = e.n_events
    gc.collect()
    s0 = time.perf_counter()
    for k in range(n):
        due = s0 + k * dt
        while (now := time.perf_counter()) < due:
            pass
        qmax = max(qmax, int((now - due) / dt))
        x = ev[i + k]
        e.process(x)
        d = (time.perf_counter() - due) * 1000
        L.append(d)
        insts.setdefault(x[2], []).append(d)
    el = time.perf_counter() - s0
    done = e.n_events - before
    return {"factor": factor, "target_eps": BASE * factor, "real_eps": round(n / el), "sent": n, "lost": n - done, "queue_max": qmax, "catchup_ms": round(max(0, (time.perf_counter() - (s0 + n * dt)) * 1000), 2), **quantiles(L), "insts": {a: quantiles(b) for a, b in insts.items()}}


def analyses(n=30):
    """Clic -> vue complète, trois actifs et deux horizons : un départ à froid puis n lancements à chaud."""
    from macroflow.api.app import Hub
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        old, F.VAR = F.VAR, Path(d)                 # vrai démarrage à froid : ni cache mémoire, ni cache disque
        F._mem.clear(); F._ev.clear()
        t = time.perf_counter()
        h = Hub(Path(d)); h.rt("demo")
        prep = time.perf_counter() - t
        F.VAR = old

        def go():
            a = time.perf_counter()
            i = h.analysis.start("demo")
            while h.analysis.get(i)["status"] == "en cours":
                time.sleep(.001)
            r = h.analysis.get(i)
            return (time.perf_counter() - a) * 1000, r["first_ms"], len([x for x in r["rows"] if x["scores"]])
        cold = go()
        hot = []
        for _ in range(n):
            h.analysis.cache.clear()
            hot.append(go())
        h.close()
    return {"prep_s": round(prep, 2), "cold_ms": round(cold[0], 1), "full": quantiles([x[0] for x in hot]), "first": quantiles([x[1] for x in hot]), "rows": min(x[2] for x in hot), "over_10s": sum(x[0] > 10_000 for x in hot), "over_20s": sum(x[0] > 20_000 for x in hot)}


def cadences(seconds=6, rounds=2):
    """Mode fluide contre mode économe, sur cette machine : temps processeur du serveur et, si Playwright est présent, du navigateur."""
    E2E = ROOT / "tests" / "e2e"
    node = shutil.which("node")
    nav = bool(node) and subprocess.run([node, "-e", "require('playwright')"], cwd=E2E, capture_output=True).returncode == 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d, socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
        base = f"http://127.0.0.1:{port}"
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        get = lambda u: json.load(op.open(base + u, timeout=60))
        post = lambda u, b: json.load(op.open(urllib.request.Request(base + u, json.dumps(b).encode(), {"Content-Type": "application/json"}), timeout=60))
        srv = subprocess.Popen([sys.executable, "-m", "macroflow", "--no-browser", "--port", str(port)], env={**os.environ, "MACROFLOW_VAR": d, "PYTHONPATH": str(ROOT / "server")}, stdout=subprocess.DEVNULL)
        try:
            for _ in range(200):
                try:
                    get("/state"); break
                except OSError:
                    time.sleep(.1)
            if nav:
                r = subprocess.run([node, "cadence.cjs", base, str(seconds), str(rounds)], cwd=E2E, capture_output=True, text=True, timeout=180)
                L = [json.loads(x) for x in r.stdout.splitlines() if x.startswith("{")]
            else:
                from websockets.sync.client import connect
                L = []
                for i in range(rounds):
                    for ms in ((250, 50) if i % 2 else (50, 250)):
                        post("/replay", {"action": "load", "source": {"type": "scenario", "key": "demo"}})
                        with connect(f"ws://127.0.0.1:{port}/stream?mode=demo", max_size=None, proxy=None) as w:
                            w.send(json.dumps({"type": "rate", "ms": ms}))
                            post("/replay", {"action": "play", "speed": 20}); time.sleep(.4)
                            a, t, n, k = get("/health")["cpu_s"], time.perf_counter(), 0, 0
                            while time.perf_counter() - t < seconds:
                                try:
                                    k += len(w.recv(timeout=.3)); n += 1
                                except TimeoutError:
                                    pass
                            z, el = get("/health")["cpu_s"], time.perf_counter() - t
                        post("/replay", {"action": "pause"})
                        L.append({"ms": ms, "nav": None, "srv": (z - a) / el, "frames": n / el, "kb": k / 1024 / el})
        finally:
            srv.terminate(); srv.wait(10)
    m = lambda ms, k: None if any(x[k] is None for x in L) or not L else statistics.mean(x[k] for x in L if x["ms"] == ms)
    return {ms: {k: m(ms, k) for k in ("nav", "srv", "frames", "kb")} for ms in (50, 250)} if L else {}


def measure(seconds=6.0):
    a, b = time.time(), time.perf_counter()
    runs = [one(f, seconds) for f in (1, 5, 10)]
    return {"runs": runs, "fictive": True, "drift_ms": round(abs((time.time() - a) - (time.perf_counter() - b)) * 1000, 3), "note": "Mesures locales sur données fictives. Aucun flux de marché réel n'a été testé : la vitesse d'un marché n'est pas mesurée ici.",
            "hardware": f"{os.cpu_count()} cœurs, {platform.machine()}, {platform.system()}, Python {platform.python_version()}", "version": __version__}


def main():
    p = argparse.ArgumentParser(description="Mesure de charge locale")
    p.add_argument("--note", default="", help="commentaire ajouté à l'historique, par exemple « avant » ou « après »")
    note = p.parse_args().note
    r, a, c = measure(), analyses(), cadences()
    f = lambda x, d=3: "N/D" if x is None else f"{x:.{d}f}".replace(".", ",")
    pc = lambda x: "N/D" if x is None else f"{100 * x:.1f} %".replace(".", ",")
    H = ROOT / "docs" / "mesures.json"
    hist = json.loads(H.read_text("utf-8")) if H.exists() else []
    hist.append({"date": time.strftime("%d/%m/%Y %H:%M"), "note": note, "version": r["version"], "materiel": r["hardware"], "p99": [round(x["p99"], 3) for x in r["runs"]], "analyse_p95": round(a["full"]["p95"], 1), "froid_s": a["prep_s"],
                 "cpu": {str(k): {q: None if v[q] is None else round(v[q], 4) for q in v} for k, v in c.items()}})
    hist = hist[-30:]
    H.write_text(json.dumps(hist, ensure_ascii=False, indent=1) + "\n", "utf-8")
    L = ["# Rapport de charge local", "", "> Écrit par `python scripts/charge.py`. " + r["note"], "", f"MACROFLOW {r['version']} · {r['hardware']} · mesuré le {hist[-1]['date']} · dérive entre horloge murale et horloge monotone : {f(r['drift_ms'])} ms", "", "## Réception locale → indicateurs à jour", "",
         f"Trois actifs en parallèle. Débit de référence : {BASE} événements/s, soit une trentaine de fois le débit moyen de la démo. Objectif : p99 ≤ 5 ms. L'attente en file est comprise.", "", "| Débit | Événements/s réels | p50 ms | p95 ms | p99 ms | Max ms | File max | Rattrapage ms | Pertes | Objectif |", "|---|---|---|---|---|---|---|---|---|---|"]
    L += [f"| {x['factor']}× | {x['real_eps']} | {f(x['p50'])} | {f(x['p95'])} | {f(x['p99'])} | {f(x['max'])} | {x['queue_max']} | {f(x['catchup_ms'])} | {x['lost']} | {'atteint' if x['p99'] <= 5 else 'NON ATTEINT'} |" for x in r["runs"]]
    L += ["", "Par actif, à 10× :", "", "| Actif | n | p50 | p95 | p99 | Max |", "|---|---|---|---|---|---|"] + [f"| {k} | {v['n']} | {f(v['p50'])} | {f(v['p95'])} | {f(v['p99'])} | {f(v['max'])} |" for k, v in r["runs"][-1]["insts"].items()]
    L += ["", "## « Analyser maintenant »", "", f"Démarrage à froid, sans aucun cache : {f(a['prep_s'], 2)} s pour préparer les séances de référence. Première analyse ensuite : {f(a['cold_ms'], 1)} ms.", "", f"30 lancements à chaud, trois actifs et deux horizons, cache vidé à chaque fois ({a['rows']} lignes complètes sur 6) :", "",
          "| Mesure | p50 ms | p95 ms | Max ms |", "|---|---|---|---|", f"| Clic → premier résultat (serveur) | {f(a['first']['p50'], 1)} | {f(a['first']['p95'], 1)} | {f(a['first']['max'], 1)} |", f"| Clic → vue complète (serveur) | {f(a['full']['p50'], 1)} | {f(a['full']['p95'], 1)} | {f(a['full']['max'], 1)} |", "",
          f"Dépassements de 10 s : {a['over_10s']}. Dépassements de 20 s : {a['over_20s']}.", "", "## Mode fluide contre mode économe", ""]
    if c:
        L += ["Démo lue à 20×, écran Marchés en 1920×1080, moyenne de deux passages en ordre alterné. 100 % représente un cœur entièrement occupé.", "", "| Rythme | Processeur, serveur | Processeur, navigateur | Messages/s | Débit Ko/s |", "|---|---|---|---|---|"]
        L += [f"| {'Fluide' if k == 50 else 'Économe'} {k} ms | {pc(v['srv'])} | {pc(v['nav'])} | {f(v['frames'], 1)} | {f(v['kb'], 1)} |" for k, v in c.items()]
        t = [sum(x for x in (v["srv"], v["nav"]) if x is not None) for v in c.values()]
        L += ["", f"Le mode économe consomme {100 * (1 - t[1] / t[0]):.0f} % de processeur en moins sur cette machine. " + ("Le navigateur mesuré dessine sans carte graphique : sur un PC équipé, sa part est plus faible." if c[50]["nav"] is not None else "Navigateur non mesuré : Node.js et Playwright sont absents."), "", "Le rythme ne change que l'affichage : le moteur traite chaque événement dans les deux cas."]
    else:
        L += ["Non mesuré : le serveur ou le navigateur n'a pas répondu pendant l'essai."]
    L += ["", "## Historique des mesures", "", "À comparer seulement sur la même machine. Pour juger une optimisation : une mesure avec `--note avant`, le changement, puis une mesure avec `--note après`.", "", "| Date | Note | p99 à 1× / 5× / 10× ms | Analyse p95 ms | À froid s |", "|---|---|---|---|---|"]
    L += [f"| {h['date']} | {h['note'] or '—'} | {' / '.join(f(x) for x in h['p99'])} | {f(h['analyse_p95'], 1)} | {f(h['froid_s'], 2)} |" for h in hist] + [""]
    (ROOT / "docs" / "RAPPORT_CHARGE.md").write_text("\n".join(L), "utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
