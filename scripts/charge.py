"""Mesure de charge locale : réception -> indicateurs à jour, trois actifs, débits 1x, 5x et 10x. Données FICTIVES.

    python scripts/charge.py            écrit docs/RAPPORT_CHARGE.md
"""
from __future__ import annotations
import gc, os, platform, sys, time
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
    import tempfile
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
        for x in (h.common, *h.dbs.values()):
            x.close()
    return {"prep_s": round(prep, 2), "cold_ms": round(cold[0], 1), "full": quantiles([x[0] for x in hot]), "first": quantiles([x[1] for x in hot]), "rows": min(x[2] for x in hot), "over_10s": sum(x[0] > 10_000 for x in hot), "over_20s": sum(x[0] > 20_000 for x in hot)}


def measure(seconds=6.0):
    a, b = time.time(), time.perf_counter()
    runs = [one(f, seconds) for f in (1, 5, 10)]
    return {"runs": runs, "fictive": True, "drift_ms": round(abs((time.time() - a) - (time.perf_counter() - b)) * 1000, 3), "note": "Mesures locales sur données fictives. Aucun flux de marché réel n'a été testé : la vitesse d'un marché n'est pas mesurée ici.",
            "hardware": f"{os.cpu_count()} cœurs, {platform.machine()}, {platform.system()}, Python {platform.python_version()}", "version": __version__}


def main():
    r, a = measure(), analyses()
    f = lambda x: "N/D" if x is None else f"{x:.3f}".replace(".", ",")
    L = ["# Rapport de charge local", "", r["note"], "", f"MACROFLOW {r['version']} · {r['hardware']} · dérive entre horloge murale et horloge monotone : {f(r['drift_ms'])} ms", "", "## Réception locale → indicateurs à jour", "",
         f"Trois actifs en parallèle. Débit de référence : {BASE} événements/s. Objectif : p99 ≤ 5 ms. L'attente en file est comprise.", "", "| Débit | Événements/s réels | p50 ms | p95 ms | p99 ms | Max ms | File max | Rattrapage ms | Pertes | Objectif |", "|---|---|---|---|---|---|---|---|---|---|"]
    L += [f"| {x['factor']}× | {x['real_eps']} | {f(x['p50'])} | {f(x['p95'])} | {f(x['p99'])} | {f(x['max'])} | {x['queue_max']} | {f(x['catchup_ms'])} | {x['lost']} | {'atteint' if x['p99'] <= 5 else 'NON ATTEINT'} |" for x in r["runs"]]
    L += ["", "Par actif, à 10× :", "", "| Actif | n | p50 | p95 | p99 | Max |", "|---|---|---|---|---|---|"] + [f"| {k} | {v['n']} | {f(v['p50'])} | {f(v['p95'])} | {f(v['p99'])} | {f(v['max'])} |" for k, v in r["runs"][-1]["insts"].items()]
    L += ["", "## « Analyser maintenant »", "", f"Préparation à froid des séances de référence : {f(a['prep_s'])} s. Première analyse ensuite : {f(a['cold_ms'])} ms.", "", f"30 lancements à chaud, trois actifs et deux horizons, cache vidé à chaque fois ({a['rows']} lignes complètes sur 6) :", "",
          "| Mesure | p50 ms | p95 ms | Max ms |", "|---|---|---|---|", f"| Clic → premier résultat (serveur) | {f(a['first']['p50'])} | {f(a['first']['p95'])} | {f(a['first']['max'])} |", f"| Clic → vue complète (serveur) | {f(a['full']['p50'])} | {f(a['full']['p95'])} | {f(a['full']['max'])} |", "",
          f"Dépassements de 10 s : {a['over_10s']}. Dépassements de 20 s : {a['over_20s']}.", ""]
    (ROOT / "docs" / "RAPPORT_CHARGE.md").write_text("\n".join(L), "utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
