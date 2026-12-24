"""Orchestration de l'analyse rapide : instant figé, calcul parallèle borné, délai global, archivage."""
from __future__ import annotations
import threading, time, uuid
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from ..config import digest, MODEL_FAMILIES, effective
from ..instruments import ROOTS, SPECS
from ..timeutil import MIN, from_us, NY
from ..gex import core as G
from .scanner import analyse, horizon_note, span, title
from .model import predict, compare, realized_drift
from .scoring import SCEN

STAGES = ("Vérification des données", "Lecture des 6 indicateurs", "Calcul par horizon", "Résultats")
SCORE_VERSION = "A4-1"


class AnalysisService:
    LIMIT = 20.0

    def __init__(self, runtime_of, common, meter):
        self.rt, self.common, self.meter = runtime_of, common, meter
        self.pool = ThreadPoolExecutor(6, "analyse")
        self.jobs: dict[str, dict] = {}
        self.lock = threading.Lock()
        self.cache: dict = {}
        self.delay = None                       # crochet de test : fonction(inst, horizon) -> secondes
        self.gex_delay = None
        self.chains: dict[str, dict] = {}       # mode -> actif -> Chain
        self.gex_reads = 0
        self.gex_cache: dict = {}               # (mode, actif) -> dernier calcul complet
        self.gex_hist: dict = {}                # (mode, actif) -> niveaux calculés au fil du temps
        self.listeners: list = []

    # --- GEX ------------------------------------------------------------------------------------
    def chain(self, rt, inst):
        self.gex_reads += 1
        return self.chains.get(rt.mode, {}).get(inst)

    def gex_live(self, rt, inst):
        """Recalcul dynamique : expositions et niveaux ont chacun leur cadence. L'âge des entrées n'est jamais rajeuni."""
        ch = self.chain(rt, inst)
        with rt.lock:
            st = rt.eng.states[inst]
            now, cfg, run = rt.eng.now, st.cfg, rt.run
            px, t_f = (st.last * st.spec.tick if st.last is not None else None), st.last_recv
        if ch is None:
            return None, None, cfg, now
        k = (rt.mode, inst)
        c = self.gex_cache.get(k)
        same = c and c["chain"] is ch and c["run"] == run and c["cfg"] == (cfg.gex_flip_range, cfg.gex_strike_s, cfg.gex_level_s) and now >= c["snap"].get("t", 0)
        live = px and ch.fictive == rt.fictive and ch.matched
        ch2 = replace(ch, under_at=t_f) if live else ch
        if same and now - c["snap"].get("t", 0) < cfg.gex_strike_s * 1_000_000:
            return ch2, c["snap"], cfg, now
        lv = not same or not c["snap"]["ok"] or now - c["snap"]["levels_t"] >= cfg.gex_level_s * 1_000_000
        snap = G.compute(ch2, now, px if live else ch.underlying, cfg.gex_flip_range, st.spec.tick, levels=lv)
        if snap["ok"] and not lv:                # niveaux précédents, avec leur propre heure
            o = c["snap"]
            snap.update({q: o[q] for q in ("flip", "call_wall", "put_wall", "levels_t")})
            for q in snap["cats"]:
                snap["cats"][q].update({w: o["cats"][q][w] for w in ("call_wall", "put_wall")})
        self.gex_cache[k] = {"chain": ch, "run": run, "snap": snap, "cfg": (cfg.gex_flip_range, cfg.gex_strike_s, cfg.gex_level_s)}
        if snap["ok"] and lv:
            H_ = self.gex_hist.setdefault(k, deque(maxlen=3000))
            while H_ and (H_[-1]["t"] >= now or H_[-1]["run"] != run):       # retour arrière ou nouvelle source
                H_.pop()
            w = lambda x: x[0]["strike"] if x else None
            H_.append({"t": now, "run": run, "F": snap["F"], "gross": snap["gross"], "net": snap["net"], "flip": snap["flip"]["nearest"], "call": w(snap["call_wall"]), "put": w(snap["put_wall"])})
        return ch2, snap, cfg, now

    def gex_history(self, rt, inst):
        return [{a: b for a, b in x.items() if a != "run"} for x in self.gex_hist.get((rt.mode, inst), []) if x["run"] == rt.run]

    # --- lancement ------------------------------------------------------------------------------
    def start(self, mode, insts=None, horizons=(5, 30), include_gex=False):
        rt = self.rt(mode)
        insts = [i for i in (insts or ROOTS) if i in rt.eng.states]
        key = (mode, tuple(insts), tuple(horizons))
        with self.lock:
            for j in self.jobs.values():        # double clic : même analyse en cours, aucun second calcul
                if j["key"] == key and j["status"] == "en cours" and j["include_gex"] == include_gex:
                    return j["id"]
            aid = "A-" + uuid.uuid4().hex[:10]
            j = self.jobs[aid] = {"id": aid, "key": key, "status": "en cours", "stage": 0, "t0": time.perf_counter(), "created": time.time(), "include_gex": include_gex, "cancel": False, "rows": {}, "first_ms": None, "total_ms": None, "mode": mode,
                                  "gex_generation": 0, "insts": insts, "horizons": list(horizons)}
            for k in list(self.jobs)[:-60]:
                self.jobs.pop(k)
        with rt.lock:                           # instant de référence unique et photographie cohérente
            e = rt.eng
            j["t_ref"], j["run"], j["config"], j["doc"] = e.now, rt.run, e.version, e.doc
            j["badge"], j["fictive"], j["day"] = rt.badge(), rt.fictive, str(rt.day)
            snaps = {i: (e.states[i].freeze(), e.gates(i), rt._macro(i), e.version) for i in insts}
        threading.Thread(target=self._run, args=(j, rt, snaps), daemon=True, name=aid).start()
        return aid

    def _run(self, j, rt, snaps):
        futs = {}
        for i in j["insts"]:
            for h in j["horizons"]:
                futs[(i, h)] = self.pool.submit(self._one, j, rt, i, h, snaps[i])
        j["stage"] = 1
        end = j["t0"] + self.LIMIT
        for (i, h), f in futs.items():
            f.add_done_callback(lambda f, k=(i, h): self._done(j, k, f))
        while time.perf_counter() < end and not j["cancel"] and any(not f.done() for f in futs.values()):
            time.sleep(.005)
        for k, f in futs.items():
            if k not in j["rows"] and not f.done():
                j["rows"][k] = self._empty(j, k, "annulé" if j["cancel"] else "en attente", "Analyse annulée." if j["cancel"] else f"Délai de {self.LIMIT:.0f} s dépassé : relancez cette ligne seule.")
                f.cancel()
        time.sleep(0)
        for k, f in futs.items():               # laisse le rappel des tâches terminées s'exécuter
            t = time.perf_counter() + .5
            while k not in j["rows"] and time.perf_counter() < t:
                time.sleep(.001)
        j["stage"] = 3
        j["total_ms"] = (time.perf_counter() - j["t0"]) * 1000
        j["status"] = "annulée" if j["cancel"] else "terminée"
        self.meter.add("analyse_complete_ms", j["total_ms"])
        if j["cancel"]:
            return
        if j["include_gex"]:
            self._gex_branch(j, rt, j["gex_generation"], end)
        rep = self.report(j)
        rep["created"] = j["created"]
        rt.db.analysis_put(rep)
        with rt.lock:
            rt.pending_outcomes.append(rep)
            del rt.pending_outcomes[:-60]
        for fn in self.listeners:
            fn(rep)

    def _empty(self, j, k, status, text):
        return {"inst": k[0], "horizon": k[1], "minutes": span(effective(j["doc"], k[0]), k[1]), "horizon_name": title(effective(j["doc"], k[0]), k[1]), "status": status, "scores": None, "parts": None, "available": 0, "indicators": [], "missing": [text], "text": text, "arguments": [], "counter": None, "levels": [], "band": None, "outcome": None, "contract": None, "end_time": None, "p0_time": None, "gex": None, "probabilities": None}

    def _done(self, j, k, f):
        if j["status"] != "en cours" or k in j["rows"] or f.cancelled():
            return                              # réponse tardive : ne remplace jamais un résultat publié
        try:
            j["rows"][k] = f.result()
        except Exception as ex:
            j["rows"][k] = self._empty(j, k, "échec", f"Échec du calcul : {type(ex).__name__}")
        j["stage"] = 2
        if j["first_ms"] is None:
            j["first_ms"] = (time.perf_counter() - j["t0"]) * 1000
            self.meter.add("analyse_premier_ms", j["first_ms"])

    def _one(self, j, rt, i, h, snap):
        if self.delay:
            time.sleep(self.delay(i, h))
        st, gates, macro, ver = snap
        bt = st.cur.minutes[-1].start if st.cur and st.cur.minutes else None
        ck = (j["run"], i, h, st.contract_id, bt, ver, st.issues.get("tardive", 0), SCORE_VERSION)
        r = self.cache.get(ck)
        if r is None or r["t_ref"] != j["t_ref"]:
            r = analyse(st, h, j["t_ref"], gates=gates, macro=macro)
            if len(self.cache) > 200:
                self.cache.clear()
            self.cache[ck] = r
        r = dict(r)
        self._probabilities(j, st, h, r, rt)
        return self._freshness(j, st, h, r, rt)

    def _freshness(self, j, st, h, r, rt):
        """Flux interrompu ou donnée attendue périmée : aucun nouveau score, l'ancien résultat reste daté à part."""
        age, lim = r["quality"]["age_s"], st.cfg.feed_alert if not (st.cur and st.cur.approx) else 65
        if st.cur is None or (st.status == "ok" and (age is None or age <= lim)):
            return r
        why = {"disconnected": "flux déconnecté", "gap": "messages manquants non réparés"}.get(st.status, f"aucune donnée reçue depuis {age:.0f} s".replace(".", ","))
        old = next((x | {"t_ref": a["t_ref"]} for a in rt.db.analyses(60) if a["run"] == j["run"] and a["t_ref"] < j["t_ref"] for x in a["rows"] if x["inst"] == r["inst"] and x["horizon"] == h and x.get("scores")), None)
        r.update(status="bloqué", scores=None, parts=None, dominant=None, undecided=False, contradictory=False, probabilities=None, probabilities_reason="actualisation impossible", band=None, end_time=None, missing=[why], text=f"Actualisation impossible : {why}. Les fiches montrent les dernières barres closes.",
                 previous=None if old is None else {k: old[k] for k in ("t_ref", "scores", "dominant", "undecided", "contradictory", "gap_points", "p0", "end_time")})
        return r

    def _probabilities(self, j, st, h, r, rt):
        x = None
        if r["status"] == "ok":
            c = r["components"]
            x = [c[q] for q in ("V", "P", "C", "F", "act", "vol")] + [float(q) for q in c["R_parts"]]
        m = None if j["fictive"] else self.common.model(r["inst"], h)
        since = sum(1 for s in st.sessions if m and m.get("test_end") and str(s.day) > m["test_end"]) + 1 if m else 0
        p, why = predict(m, x, doc=j["doc"], day=j["day"], sessions_since=since, fictive=j["fictive"], aggressor=r["quality"]["aggressor"], validity=st.cfg.model_validity)
        if p:                                    # contrôle de dérive sur les prévisions déjà arrivées à échéance
            seen, done = 0, []
            for a in sorted(rt.db.analyses(500), key=lambda a: a["t_ref"]):
                for q in a["rows"]:
                    if q["inst"] == r["inst"] and q["horizon"] == h and (q.get("probabilities") or {}).get("model_id") == m["model_id"] and (q.get("outcome") or {}).get("class") and q["p0_time"] >= seen:
                        seen = q["end_time"]
                        done.append((q["probabilities"]["exact"], q["outcome"]["class"]))
            bad = realized_drift(m, done)
            if bad:
                p, why = None, bad
        r["probabilities"], r["probabilities_reason"], r["model_age_sessions"] = p, why, since

    # --- branche facultative --------------------------------------------------------------------
    def _gex_branch(self, j, rt, gen, end):
        """Après la référence, hors boucle critique, sans téléchargement ; son échec n'affecte pas les six indicateurs."""
        for i in j["insts"]:
            try:
                if self.gex_delay:
                    time.sleep(min(self.gex_delay, max(0, end - time.perf_counter())))
                if gen != j["gex_generation"] or not j["include_gex"]:
                    return
                if time.perf_counter() >= end:
                    res = {"requested": True, "status": "indisponible", "used": False, "reason": "délai global de 20 secondes atteint"}
                else:
                    ch, cfg, snap = self.chain(rt, i), effective(j["doc"], i), None
                    row = next((r for k, r in j["rows"].items() if k[0] == i and r.get("last_price")), None)
                    if ch is not None:
                        live = row is not None and ch.matched and ch.fictive == j["fictive"]
                        ch = replace(ch, under_at=row["last_time"]) if live else ch
                        snap = G.compute(ch, j["t_ref"], row["last_price"] if live else ch.underlying, cfg.gex_flip_range)
                    res = {h: self._gex_row(j, i, h, ch, snap, cfg) for h in j["horizons"]}
            except Exception as ex:
                res = {"requested": True, "status": "indisponible", "used": False, "reason": f"erreur du module GEX ({type(ex).__name__}) ; référence inchangée"}
            if gen != j["gex_generation"] or not j["include_gex"]:
                return
            for h in j["horizons"]:
                if (i, h) in j["rows"]:
                    j["rows"][(i, h)] = {**j["rows"][(i, h)], "gex": res.get(h, res)}

    def _gex_row(self, j, i, h, ch, snap, cfg):
        r = j["rows"][(i, h)]
        base, enr = (None, None) if j["fictive"] else (self.common.model(i, h), self.common.model(i, h, "gex"))
        ok, why = compare(base, enr) if base and enr else (False, "aucun modèle enrichi validé pour cet actif et cet horizon")
        status, reason = G.assess(ch, j["t_ref"], cfg, snap, ok and r["probabilities"] is not None, why)
        out = {"requested": True, "status": status, "used": False, "reason": reason, "source": ch.source if ch else None, "source_contract": ch.source_contract if ch else None, "fictive": ch.fictive if ch else None, "received_at": ch.received_at if ch else None, "published": ch.published if ch else None, "enriched": None, "delta": None}
        if snap and snap["ok"]:
            t = j["t_ref"]
            out.update({k: snap[k] for k in ("F", "gross", "net", "regime", "call_wall", "put_wall", "dte0_share", "coverage", "oi_dates")}, flip=snap["flip"]["nearest"], flip_reason=snap["flip"]["reason"], ages={k: None if v is None else round((t - v) / 1e6, 1) for k, v in snap["ages_at"].items()})
            out["comment"] = self._comment(snap)
        if status == "intégré" and r["status"] == "ok":
            k = r["components"]
            gx = G.gex_features(snap, k, k["atr"] * SPECS[i].tick)
            x = [k[q] for q in ("V", "P", "C", "F", "act", "vol")] + [float(q) for q in k["R_parts"]] + gx if gx else None
            p, w = predict(enr, x, doc=j["doc"], day=j["day"], sessions_since=r["model_age_sessions"], fictive=False, aggressor=r["quality"]["aggressor"])
            if p:
                out.update(enriched=p, used=True, delta={s: round(p["pct"][s] - r["probabilities"]["pct"][s], 1) for s in SCEN})
            else:
                out.update(status="informatif", reason=w)
        return out

    @staticmethod
    def _comment(s):
        T = []
        if s["regime"]:
            T.append("Gamma net estimé positif : amortissement possible des mouvements, dans les deux sens." if s["regime"] == "positif" else "Gamma net estimé négatif : amplification possible des mouvements, dans les deux sens.")
        else:
            T.append("Signe des positions inconnu : seule la concentration brute est lisible.")
        if s["call_wall"]:
            T.append(f"Plus forte concentration de calls à {s['call_wall'][0]['strike']:g}, de puts à {s['put_wall'][0]['strike']:g}." if s["put_wall"] else "")
        T.append("Aucun de ces niveaux ne garantit un support ou une résistance.")
        return " ".join(x for x in T if x)

    def set_gex(self, aid, on, rt=None):
        """Bascule après coup : OFF revient aussitôt à la référence figée et invalide toute réponse tardive."""
        j = self.jobs.get(aid)
        if not j:
            return None
        j["gex_generation"] += 1
        j["include_gex"] = bool(on)
        for k in list(j["rows"]):
            j["rows"][k] = {**j["rows"][k], "gex": None}
        if on and j["status"] == "terminée":
            r = self.rt(j["mode"])
            gen = j["gex_generation"]
            threading.Thread(target=self._gex_branch, args=(j, r, gen, time.perf_counter() + self.LIMIT), daemon=True).start()
        return self.report(j)

    def cancel(self, aid):
        j = self.jobs.get(aid)
        if j and j["status"] == "en cours":
            j["cancel"] = True
        return bool(j)

    def report(self, j):
        rows = [j["rows"][k] for k in ((i, h) for i in j["insts"] for h in j["horizons"]) if k in j["rows"]]
        out = []
        for r in rows:
            g = r.get("gex")
            r = {**r, "gex_requested": j["include_gex"], "gex_status": "exclu" if not j["include_gex"] else g["status"] if g else "en attente", "gex_used_in_model": bool(g and g.get("used")), "gex_reason": g["reason"] if g else ""}
            out.append(r)
        return {"id": j["id"], "status": j["status"], "stage": j["stage"], "stages": STAGES, "mode": j["mode"], "run": j["run"], "t_ref": j["t_ref"], "badge": j["badge"], "fictive": j["fictive"], "config": j["config"], "model_config": digest(j["doc"], MODEL_FAMILIES), "score_version": SCORE_VERSION,
                "include_gex": j["include_gex"], "first_ms": j["first_ms"], "total_ms": j["total_ms"], "elapsed_ms": (time.perf_counter() - j["t0"]) * 1000 if j["status"] == "en cours" else j["total_ms"], "expected": len(j["insts"]) * len(j["horizons"]), "rows": out,
                "notes": {i: horizon_note([r for r in out if r["inst"] == i]) for i in j["insts"]}, "created": j["created"]}

    def get(self, aid):
        j = self.jobs.get(aid)
        return self.report(j) if j else None
