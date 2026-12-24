"""Tâches longues (backtests, optimisation, modèles) dans des processus séparés du moteur et de l'interface."""
from __future__ import annotations
import os, threading, time, uuid, multiprocessing as mp
from concurrent.futures import BrokenExecutor, FIRST_EXCEPTION, ProcessPoolExecutor, wait as gather
from multiprocessing.connection import wait
from ..backtest import runner as R
from ..config import digest


def _guard():
    """Dans chaque processus de calcul : s'arrêter si MACROFLOW disparaît, même fermé brutalement. Aucun orphelin."""
    p = mp.parent_process()

    def watch():
        wait([p.sentinel])
        os._exit(1)
    if p is not None:
        threading.Thread(target=watch, daemon=True).start()


def _spec(s):
    return R.run_spec(s)


def _examples(s, h, gex=False):
    return R.collect_examples(s, h, gex=gex)


def _study(s):
    from ..event_study.study import run
    return run(s)


def _ohlcv(var, dsid, doc):
    from pathlib import Path
    from ..adapters.files import Datasets
    from ..backtest.ohlcv import simulate
    from ..config import effective
    from ..instruments import SPECS
    ds = Datasets(Path(var) / "datasets")
    pl, (cal, _) = ds.plan(dsid), ds.calendar(dsid)
    out = {}
    for r, m in pl["contracts"].items():
        cfg = effective(doc, r)
        days = []
        for d, c in m.items():
            w = cal.window(d, cfg)
            if w:
                days.append(ds.bars(dsid, r, c, w.start, w.end))
        out[r] = simulate([x for x in days if x], SPECS[r], cfg)
    return out


class Jobs:
    def __init__(self, common):
        self.common = common
        self.j: dict[str, dict] = {}
        self.pool = None
        self.lock = threading.Lock()
        self.closing = False
        self.seen: dict[str, str] = {}                # état des études archivées, lu une seule fois

    def _pool(self):
        if self.pool is None:
            self.pool = ProcessPoolExecutor(max(1, min(4, (os.cpu_count() or 2) - 1)), mp_context=mp.get_context("spawn"), initializer=_guard)
        return self.pool

    def _new(self, kind, title, n):
        i = "J-" + uuid.uuid4().hex[:10]
        self.j[i] = {"id": i, "kind": kind, "title": title, "status": "en cours", "done": 0, "total": n, "created": time.time(), "results": [], "error": None}
        self.common.job_put(i, kind, self.j[i])       # trace gardée même si le programme est coupé avant la fin
        return self.j[i]

    def get(self, i):
        """Copie figée : le calcul en cours peut continuer d'écrire dans l'original pendant l'envoi."""
        j = self.j.get(i)
        if j is None and (j := self.common.job(i)):
            if j["status"] == "en cours":             # absente de la mémoire : le programme s'est arrêté avant la fin
                return {**j, "status": "interrompu", "error": "MACROFLOW a été arrêté pendant ce calcul. Relancez l'étude."}
            if j.get("test") == "en cours":           # test final déjà ouvert : même réglage, même période, le calcul reprend
                with self.lock:
                    if i not in self.j:
                        self.j[i] = j
                        self._final(i, j)
                j = self.j[i]
        return {k: list(v) if isinstance(v, list) else v for k, v in dict(j).items()} if j else None

    def list(self):
        mem = [{k: v[k] for k in ("id", "kind", "title", "status", "done", "total", "created")} for v in list(self.j.values())]
        ids = {m["id"] for m in mem}
        old = [x for x in self.common.jobs() if x["id"] not in ids]
        for x in old:
            if x["id"] not in self.seen:
                self.seen[x["id"]] = {"en cours": "interrompu", "échec": "échec"}.get(self.common.job_status(x["id"]), "archivé")
        return sorted(mem + [{**x, "title": x["kind"], "status": self.seen[x["id"]]} for x in old], key=lambda x: -x["created"])[:40]

    def _lead(self, steps, end):
        """Mène une étude en tâche de fond. `steps` rend, à chaque étape, les calculs à attendre ; `end(erreur ou None)` la conclut."""
        def go():
            try:
                for fs in steps:
                    gather(fs, return_when=FIRST_EXCEPTION)
            except Exception as ex:
                return end(ex)
            end(None)
        threading.Thread(target=go, daemon=True).start()

    def _bg(self, job, steps):
        def end(ex):
            if ex is None:
                job["status"] = "terminé"
            else:
                if self.closing:                      # arrêt demandé : l'étude restera « interrompue »
                    return
                import traceback; traceback.print_exception(ex)
                if isinstance(ex, BrokenExecutor):
                    self.pool = None                  # un processus interrompu ne condamne pas les études suivantes
                job["status"], job["error"] = "échec", f"{type(ex).__name__} : {ex}"
            job["seconds"] = round(time.time() - job["created"], 1)
            if not self.closing:
                self.common.job_put(job["id"], job["kind"], job)
        self._lead(steps, end)
        return job["id"]

    def _all(self, job, specs):
        """Étape d'étude : `res = yield from self._all(...)`. L'avancement compte chaque variante terminée."""
        def one(f):
            job["done"] += 1
        fs = [self._pool().submit(_spec, s) for s in specs]
        for f in fs:
            f.add_done_callback(one)
        yield fs
        return [f.result() for f in fs]

    def backtest(self, plan, base, title):
        specs = R.PLANS[plan](base)
        job = self._new(plan, title, len(specs))
        job["request"] = {"source": base["source"], "sessions": base["sessions"], "config": digest(base["doc"]), "variants": len(specs)}

        def go():
            job["results"] = yield from self._all(job, specs)
            if plan == "exits":
                e = [[(t["trade_id"], t["entries"]) for t in sorted(r["trades"], key=lambda t: t["trade_id"])] for r in job["results"][:3]]
                job["same_entries"] = e[0] == e[1] == e[2]
            if plan == "macro":
                job["macro"] = R.macro_report(job["results"])
            for r in job["results"]:
                r.pop("signal_list", None)
        return self._bg(job, go())

    def study(self, base):
        """Réactions historiques par famille d'annonce."""
        job = self._new("study", "Réactions historiques aux annonces", 1)

        def go():
            f = self._pool().submit(_study, base)
            yield [f]
            job["results"], job["done"] = f.result(), 1
        return self._bg(job, go())

    def walkforward(self, base, train=60, test=20):
        """Validation glissante : réglages choisis sur l'apprentissage, mesurés sur les séances suivantes."""
        days = self._days(base)
        W = R.walk_forward(days, train, test, test)
        if not W:
            need = -(-(train + test) * 5 // 4)
            raise ValueError(f"Profondeur insuffisante : {len(days)} séances disponibles, {need} nécessaires pour une fenêtre {train}/{test} placée avant le test final scellé")
        job = self._new("walkforward", f"Validation glissante {train}/{test}", len(W) * (len(R.WF_GRID) + 1))
        job["variants_tried"] = len(R.WF_GRID)

        def go():
            per = lambda d: {"from": str(d[0]), "to": str(d[-1])}
            tr = [dict(base, label=f"{i}|{k}", doc=R.with_values(base["doc"], **g), **per(a)) for i, (a, _) in enumerate(W) for k, g in enumerate(R.WF_GRID)]
            res = yield from self._all(job, tr)
            n = len(R.WF_GRID)
            best = [max(range(n), key=lambda k: R.robust_score(res[i * n + k])) for i in range(len(W))]
            te = yield from self._all(job, [dict(base, label=f"Test {i + 1} · " + " ".join(f"{a}={b:g}" for a, b in R.WF_GRID[best[i]].items()), doc=R.with_values(base["doc"], **R.WF_GRID[best[i]]), **per(b)) for i, (_, b) in enumerate(W)])
            job["windows"] = [{"train": per(a), "test": per(b), "selected": R.WF_GRID[best[i]], "train_r": res[i * n + best[i]]["metrics"]["mean_r"], "train_trades": res[i * n + best[i]]["metrics"]["trades"], "test_r": te[i]["metrics"]["mean_r"], "test_trades": te[i]["metrics"]["trades"], "test_net": te[i]["metrics"]["net"]} for i, (a, b) in enumerate(W)]
            for r in te:
                r.pop("signal_list", None)
            job["results"] = te
        return self._bg(job, go())

    def _days(self, base):
        if base["source"] == "synthetic":
            return R.synth_days(base)
        from ..adapters.files import Datasets
        from ..engine.factory import VAR
        return Datasets(VAR / "datasets").plan(base["source"])["days"]

    def open_test(self, i):
        """Ouvre le test final une seule fois, avec le réglage déjà retenu. L'ouverture est datée et définitive."""
        with self.lock:                               # deux demandes simultanées : une seule ouverture
            job = self.j.get(i) or self.common.job(i)
            if not job or job["kind"] != "optimize" or not job.get("selected"):
                raise ValueError("Aucune optimisation terminée à cet identifiant")
            if not job["split"]["sealed"]:
                raise ValueError("Le test final de cette étude a déjà été ouvert")
            job["split"]["sealed"], job["test_opened_at"], job["test"] = False, time.time(), "en cours"
            self.j[i] = job
            self.common.job_put(i, job["kind"], job)  # enregistrée avant le calcul : un arrêt du serveur ne referme pas le test
            self._final(i, job)
        return job

    def _final(self, i, job):
        def go():
            f = self._pool().submit(_spec, dict(job["base"], label="Test final · " + job["selected"]["label"], doc=R.with_values(job["base"]["doc"], **job["selected"]["grid"]), **job["test_period"]))
            yield [f]
            r = f.result()
            r.pop("signal_list", None)
            job["test"] = r

        def end(ex):
            if self.closing:                          # reprise à la prochaine consultation
                return
            if ex is not None:
                job["test"] = f"échec : {type(ex).__name__}"
            self.common.job_put(i, job["kind"], job)
        self._lead(go(), end)

    def optimize(self, base):
        days = self._days(base)
        if len(days) < 10:
            raise ValueError("Au moins 10 séances sont nécessaires pour séparer développement, validation et test")
        dev, val, test = R.split_dates(days)
        specs = R.plan_optimize(base, days)
        wf = R.walk_forward(days)
        job = self._new("optimize", "Optimisation sur le bloc de développement", len(specs) + 3)
        job["split"] = {"dev": [str(dev[0]), str(dev[-1]), len(dev)], "val": [str(val[0]), str(val[-1]), len(val)], "test": [str(test[0]), str(test[-1]), len(test)], "sealed": True}
        job["walk_forward"] = [{"train": [str(a[0]), str(a[-1])], "test": [str(b[0]), str(b[-1])]} for a, b in wf] or None
        job["walk_note"] = "" if wf else f"Profondeur insuffisante pour la validation glissante 60/20 : {len(days)} séances disponibles, 100 nécessaires avant le test final."
        job["variants_tried"], job["base"] = len(specs), base

        def go():
            r = yield from self._all(job, specs)
            for x in r:
                x.pop("signal_list", None)
            job["results"] = r
            sc = R.robust_score
            top = sorted(range(len(r)), key=lambda i: -sc(r[i]))[:3]
            v = yield from self._all(job, [dict(specs[i], label="Validation · " + specs[i]["label"], **{"from": str(val[0]), "to": str(val[-1])}) for i in top])
            best = max(range(len(top)), key=lambda k: sc(v[k]))
            job["validation"] = v
            job["selected"] = {"grid": specs[top[best]]["grid"], "label": specs[top[best]]["label"], "note": "Sélection sur la validation seulement. Le test final n'a pas été lu."}
            job["test_period"] = {"from": str(test[0]), "to": str(test[-1])}
        return self._bg(job, go())

    def models(self, base, origin, insts, horizons, gex=False):
        """Modèle à six indicateurs et, sur demande, modèle enrichi évalué sur exactement les mêmes fenêtres."""
        from ..analysis.model import validate, compare, FEATURES, GEX_FEATURES
        from ..analysis.scanner import span
        from ..config import effective
        job = self._new("models", "Préparation des probabilités" + (" avec comparaison GEX" if gex else ""), len(horizons))
        keep = ("name", "inst", "horizon", "minutes", "eligible", "reasons", "n", "sessions", "brier", "brier_ref", "logloss", "logloss_ref", "classes", "temperature", "reliability", "test_end", "features", "l2", "software", "gain_floor")

        def go():
            fs = [(h, self._pool().submit(_examples, base, h, gex)) for h in horizons]
            job["comparisons"] = []
            for h, f in fs:
                yield [f]
                rows = f.result()
                for i in insts:
                    L = rows.get(i, [])
                    kw = dict(inst=i, horizon=h, doc=base["doc"], origin=origin)
                    if gex:
                        L = [r for r in L if r["g"]]            # échantillon commun aux deux modèles
                    m = validate(L, **kw)
                    m["minutes"] = span(effective(base["doc"], i), h)
                    self.common.model_put(m)
                    out = [m]
                    if gex:
                        e = validate([{**r, "x": r["x"] + r["g"]} for r in L], name="gex", features=FEATURES + GEX_FEATURES, **kw)
                        e["minutes"] = m["minutes"]
                        self.common.model_put(e)
                        out.append(e)
                        ok, why = compare(m, e)
                        job["comparisons"].append({"inst": i, "horizon": h, "ok": ok, "why": why, "n": len(L)})
                    for x in out:
                        d = {k: x.get(k) for k in keep}
                        if x.get("coef"):
                            d["coef"] = [[round(c, 4) for c in row] for row in x["coef"]]
                        job["results"].append(d)
                job["done"] += 1
        return self._bg(job, go())

    def ohlcv(self, dsid, doc):
        from ..engine.factory import VAR
        job = self._new("ohlcv", "Variante OHLCV simplifiée", 1)

        def go():
            f = self._pool().submit(_ohlcv, str(VAR), dsid, doc)
            yield [f]
            job["results"], job["done"] = f.result(), 1
        return self._bg(job, go())

    def close(self):
        """Arrêt immédiat, sans attendre les calculs en cours ni laisser de processus derrière."""
        self.closing = True
        if self.pool:
            P = list((getattr(self.pool, "_processes", None) or {}).values())
            self.pool.shutdown(wait=False, cancel_futures=True)
            for p in P:
                p.terminate()
