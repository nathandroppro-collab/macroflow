"""Tâches longues (backtests, optimisation, modèles) dans des processus séparés du moteur et de l'interface."""
from __future__ import annotations
import os, threading, time, uuid, multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor, as_completed
from ..backtest import runner as R
from ..config import digest


def _spec(s):
    return R.run_spec(s)


def _examples(s, h):
    return R.collect_examples(s, h)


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

    def _pool(self):
        if self.pool is None:
            self.pool = ProcessPoolExecutor(max(1, min(4, (os.cpu_count() or 2) - 1)), mp_context=mp.get_context("spawn"))
        return self.pool

    def _new(self, kind, title, n):
        i = "J-" + uuid.uuid4().hex[:10]
        self.j[i] = {"id": i, "kind": kind, "title": title, "status": "en cours", "done": 0, "total": n, "created": time.time(), "results": [], "error": None}
        return self.j[i]

    def get(self, i):
        return self.j.get(i) or self.common.job(i)

    def list(self):
        mem = [{k: v[k] for k in ("id", "kind", "title", "status", "done", "total", "created")} for v in self.j.values()]
        ids = {m["id"] for m in mem}
        return sorted(mem + [{**x, "title": x["kind"], "status": "archivé"} for x in self.common.jobs() if x["id"] not in ids], key=lambda x: -x["created"])[:40]

    def _bg(self, job, fn):
        def go():
            try:
                fn()
                job["status"] = "terminé"
            except Exception as ex:
                import traceback; traceback.print_exc()
                job["status"], job["error"] = "échec", f"{type(ex).__name__} : {ex}"
            job["seconds"] = round(time.time() - job["created"], 1)
            self.common.job_put(job["id"], job["kind"], job)
        threading.Thread(target=go, daemon=True).start()
        return job["id"]

    def _all(self, job, specs):
        res = [None] * len(specs)
        fs = {self._pool().submit(_spec, s): i for i, s in enumerate(specs)}
        for f in as_completed(fs):
            res[fs[f]] = f.result()
            job["done"] += 1
        return res

    def backtest(self, plan, base, title):
        specs = R.PLANS[plan](base)
        job = self._new(plan, title, len(specs))
        job["request"] = {"source": base["source"], "sessions": base["sessions"], "config": digest(base["doc"]), "variants": len(specs)}

        def go():
            job["results"] = self._all(job, specs)
            if plan == "exits":
                e = [[(t["trade_id"], t["entries"]) for t in sorted(r["trades"], key=lambda t: t["trade_id"])] for r in job["results"][:3]]
                job["same_entries"] = e[0] == e[1] == e[2]
        return self._bg(job, go)

    def optimize(self, base):
        days = R.synth_days(base) if base["source"] == "synthetic" else None
        if days is None:
            from ..adapters.files import Datasets
            from ..engine.factory import VAR
            days = Datasets(VAR / "datasets").plan(base["source"])["days"]
        if len(days) < 10:
            raise ValueError("Au moins 10 séances sont nécessaires pour séparer développement, validation et test")
        dev, val, test = R.split_dates(days)
        specs = R.plan_optimize(base, days)
        wf = R.walk_forward(days)
        job = self._new("optimize", "Optimisation sur le bloc de développement", len(specs) + 3)
        job["split"] = {"dev": [str(dev[0]), str(dev[-1]), len(dev)], "val": [str(val[0]), str(val[-1]), len(val)], "test": [str(test[0]), str(test[-1]), len(test)], "sealed": True}
        job["walk_forward"] = [{"train": [str(a[0]), str(a[-1])], "test": [str(b[0]), str(b[-1])]} for a, b in wf] or None
        job["walk_note"] = "" if wf else f"Profondeur insuffisante pour la validation glissante 60/20 : {len(days)} séances disponibles, 100 nécessaires avant le test final."
        job["variants_tried"] = len(specs)

        def go():
            r = self._all(job, specs)
            job["results"] = r
            # score robuste : R net moyen pénalisé quand l'échantillon est petit
            sc = lambda x: ((x["metrics"]["mean_r"] or 0) * min(1, x["metrics"]["trades"] / 10))
            top = sorted(range(len(r)), key=lambda i: -sc(r[i]))[:3]
            v = self._all(job, [dict(specs[i], label="Validation · " + specs[i]["label"], **{"from": str(val[0]), "to": str(val[-1])}) for i in top])
            best = max(range(len(top)), key=lambda k: sc(v[k]))
            job["validation"] = v
            job["selected"] = {"grid": specs[top[best]]["grid"], "label": specs[top[best]]["label"], "note": "Sélection sur la validation seulement. Le test final n'a pas été lu."}
            job["test_period"] = {"from": str(test[0]), "to": str(test[-1])}
        return self._bg(job, go)

    def models(self, base, origin, insts, horizons):
        from ..analysis.model import validate
        job = self._new("models", "Préparation des probabilités", len(horizons))

        def go():
            fs = {self._pool().submit(_examples, base, h): h for h in horizons}
            for f in as_completed(fs):
                h, rows = fs[f], f.result()
                for i in insts:
                    m = validate(rows.get(i, []), inst=i, horizon=h, doc=base["doc"], origin=origin)
                    self.common.model_put(m)
                    job["results"].append({k: m.get(k) for k in ("name", "inst", "horizon", "eligible", "reasons", "n", "sessions", "brier", "brier_ref", "logloss", "logloss_ref", "classes", "temperature", "reliability", "test_end")})
                job["done"] += 1
        return self._bg(job, go)

    def ohlcv(self, dsid, doc):
        from ..engine.factory import VAR
        job = self._new("ohlcv", "Variante OHLCV simplifiée", 1)

        def go():
            job["results"] = self._pool().submit(_ohlcv, str(VAR), dsid, doc).result()
            job["done"] = 1
        return self._bg(job, go)

    def close(self):
        if self.pool:
            self.pool.shutdown(wait=False, cancel_futures=True)
