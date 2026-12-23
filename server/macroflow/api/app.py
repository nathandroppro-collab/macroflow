"""Serveur local MACROFLOW. Écoute sur la boucle locale, sans compte, sans clé, sans passerelle d'exécution réelle."""
from __future__ import annotations
import asyncio, csv, io, json, os, platform, shutil, tempfile, threading, time, uuid
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
import psutil
from fastapi import FastAPI, HTTPException, Request, UploadFile, File, WebSocket, WebSocketDisconnect, Query
from fastapi.responses import JSONResponse, PlainTextResponse, FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from typing import Literal
from .. import __version__
from ..config import schema, validate, ConfigError, effective, digest, default_doc, FAMILIES, with_values
from ..instruments import SPECS, ROOTS, demo_contract
from ..timeutil import SEC, MIN, iso, at, parse_iso, to_us, NY, hm
from ..storage.db import ModeDB, CommonDB
from ..engine.factory import VAR
from ..adapters.scenarios import SCENARIOS
from ..adapters.synthetic import DEMO_DAY
from ..adapters import files as FL
from ..telemetry.meter import Meter
from ..analysis.service import AnalysisService
from ..macro import sources as MS
from ..macro.model import MacroEvent, standardized
from ..macro.reaction import reaction
from ..gex import core as G
from ..backtest import runner as R
from .runtime import Runtime, MODES
from .jobs import Jobs

ROOT = Path(__file__).resolve().parents[3]
DIST = ROOT / "web" / "dist"
Mode = Literal["demo", "replay", "paper"]
Inst = Literal["MES", "MNQ", "MGC"]


class M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AnalysisIn(M):
    mode: Mode = "demo"
    instruments: list[Inst] = Field(default_factory=lambda: list(ROOTS), min_length=1, max_length=3)
    horizons: list[Literal[5, 30]] = Field(default_factory=lambda: [5, 30], min_length=1, max_length=2)
    include_gex: bool = False
    config_id: int | None = None


class GexIn(M):
    include_gex: bool


class ConfigIn(M):
    doc: dict
    activate: bool = True
    mode: Mode | None = None


class ReplayIn(M):
    mode: Mode = "demo"
    action: Literal["load", "play", "pause", "step", "seek", "speed", "reset"]
    source: dict | None = None
    speed: float | None = Field(None, gt=0, le=1000)
    step: Literal["tick", "bar", "signal", "refusal"] | None = None
    t: int | None = None
    inst: Inst | None = None


class BotIn(M):
    mode: Mode = "demo"
    policy: Literal["observation", "assisted", "auto"] | None = None
    signal_id: str | None = None
    trade_id: str | None = None
    comment: str | None = Field(None, max_length=2000)


class BacktestIn(M):
    plan: Literal["single", "exits", "macro", "ablation", "stress", "neighbors", "personal", "optimize", "ohlcv"] = "single"
    source: str = "synthetic"
    sessions: int = Field(15, ge=5, le=250)
    exit_mode: Literal["scalping", "day", "hybrid"] | None = None
    roots: list[Inst] = Field(default_factory=lambda: list(ROOTS))
    date_from: str | None = None
    date_to: str | None = None
    config_id: int | None = None


class ModelIn(M):
    source: str = "synthetic"
    sessions: int = Field(20, ge=10, le=400)
    instruments: list[Inst] = Field(default_factory=lambda: list(ROOTS))
    horizons: list[Literal[5, 30]] = Field(default_factory=lambda: [5, 30])


class ImportIn(M):
    token: str
    name: str = Field("Import", max_length=80)
    kind: Literal["trades", "quotes", "bars"]
    mapping: dict[str, str | None]
    timezone: str = "UTC"
    dataset: str | None = None
    source: str = Field("Import local", max_length=200)
    rights: bool = False
    signed_by_source: bool = True
    delay_s: float | None = None
    contracts: dict | None = None
    calendar: dict | None = None
    sequence_contiguous: bool = False
    fictive: bool = False


class MacroIn(M):
    mode: Mode = "demo"
    kind: Literal["schedule", "consensus", "release", "revision", "cancel", "postpone", "conference_end", "manual_clear"]
    event_id: str = Field(max_length=120)
    data: dict = Field(default_factory=dict)


class Hub:
    """Services partagés par l'API."""

    def __init__(self, var: Path):
        self.var = var
        self.common = CommonDB(var / "commun.sqlite")
        self.dbs = {m: ModeDB(var / f"{m}.sqlite") for m in MODES}
        self.meter = Meter()
        self.data = FL.Datasets(var / "datasets")
        self.rts: dict[str, Runtime] = {}
        self.lock = threading.RLock()
        self.analysis = AnalysisService(self.rt, self.common, self.meter)
        self.jobs = Jobs(self.common)
        self.fetch = MS.Fetcher(var / "cache" / "sources")
        self.uploads = var / "tmp"
        self.uploads.mkdir(parents=True, exist_ok=True)
        self.sync = {"running": False, "report": None, "at": None, "auto_min": self.common.get("macro_auto", 0)}
        self.done: OrderedDict = OrderedDict()
        self.display: dict = {}
        self.boot = time.time()
        self.closing = False
        threading.Thread(target=self._macro_loop, daemon=True).start()

    def rt(self, mode) -> Runtime:
        with self.lock:
            if mode not in self.rts:
                r = self.rts[mode] = Runtime(mode, self.dbs[mode], self.common, self.meter, self.data)
                if not r.resume():
                    if mode == "replay":
                        r.load({"type": "scenario", "key": "rebond"})
                    else:
                        r.load({"type": "scenario", "key": "demo"})
            return self.rts[mode]

    def do_sync(self, only=None):
        if self.sync["running"]:
            return
        self.sync["running"] = True

        def go():
            try:
                self.sync["report"] = MS.sync(self.fetch, self.common, only=only)
            finally:
                self.sync["running"], self.sync["at"] = False, time.time()
        threading.Thread(target=go, daemon=True).start()

    def _macro_loop(self):
        """Rafraîchissement facultatif, dans un fil séparé du moteur."""
        while not self.closing:
            time.sleep(5)
            a = self.sync["auto_min"]
            if a and time.time() - (self.sync["at"] or 0) > max(5, a) * 60:
                self.do_sync()

    def close(self):
        self.closing = True
        for r in self.rts.values():
            r.stop_flag = True
            with r.lock:
                r.playing = False
                r.persist(True)
        self.jobs.close()


def create_app(var: Path | None = None) -> FastAPI:
    hub: Hub = None  # type: ignore

    @asynccontextmanager
    async def life(app):
        yield
        hub.close()
    hub = Hub(Path(var or VAR))
    app = FastAPI(title="MACROFLOW", version=__version__, description="Terminal local de simulation. Aucun ordre réel.", lifespan=life, docs_url=None, redoc_url=None)
    app.state.hub = hub
    OK = {"localhost", "127.0.0.1", "::1", "testserver"}

    @app.middleware("http")
    async def guard(req: Request, nxt):
        """Hôte et origine locaux exigés ; un identifiant de requête rejoué renvoie la première réponse."""
        host = (req.headers.get("host") or "").rsplit(":", 1)[0].strip("[]")
        if host not in OK:
            return JSONResponse({"error": "Hôte non autorisé : MACROFLOW n'écoute que sur ce poste."}, 403)
        if req.method not in ("GET", "HEAD"):
            o = req.headers.get("origin")
            if o and urlparse(o).hostname not in OK:
                return JSONResponse({"error": "Origine non autorisée"}, 403)
        rid = req.headers.get("x-request-id")
        if rid and req.method == "POST":
            k = (rid[:80], req.url.path)
            if k in hub.done:
                b, c, t = hub.done[k]
                return Response(b, c, media_type=t)
            r = await nxt(req)
            body = b"".join([x async for x in r.body_iterator])
            hub.done[k] = (body, r.status_code, r.media_type or r.headers.get("content-type"))
            while len(hub.done) > 500:
                hub.done.popitem(last=False)
            return Response(body, r.status_code, media_type=r.headers.get("content-type"))
        r = await nxt(req)
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; connect-src 'self' ws://localhost:* ws://127.0.0.1:*; frame-ancestors 'none'"
        return r

    @app.exception_handler(ConfigError)
    async def cfg_err(_, e):
        return JSONResponse({"error": "Réglages refusés", "errors": e.errors}, 422)

    @app.exception_handler(ValueError)
    async def val_err(_, e):
        return JSONResponse({"error": str(e)}, 400)

    @app.exception_handler(KeyError)
    async def key_err(_, e):
        return JSONResponse({"error": f"Introuvable : {e.args[0] if e.args else ''}"}, 404)

    @app.exception_handler(HTTPException)
    async def http_err(_, e):
        return JSONResponse({"error": e.detail}, e.status_code)

    # --- État -----------------------------------------------------------------------------------
    @app.get("/health")
    def health():
        p = psutil.Process()
        return {"name": "MACROFLOW", "version": __version__, "status": "ok", "uptime_s": round(time.time() - hub.boot), "memory_mb": round(p.memory_info().rss / 1e6), "python": platform.python_version(), "os": platform.platform(), "cpu": os.cpu_count(),
                "real_trading": False, "cost_eur": 0, "network_contacted": sorted(hub.fetch.contacted)}

    @app.get("/instruments")
    def instruments():
        return [{**asdict(SPECS[r]), "tick_usd": SPECS[r].tick_cents / 100, "point_usd": SPECS[r].point_cents / 100, "contract": demo_contract(r).as_dict()} for r in ROOTS]

    @app.get("/scenarios")
    def scenarios():
        return [{"key": s.key, "title": s.title, "desc": s.desc, "start": s.start, "config": s.config, "learn": s.learn} for s in SCENARIOS.values()]

    @app.get("/state")
    def state(mode: Mode = "demo"):
        return hub.rt(mode).state()

    @app.get("/conditions")
    def conditions(inst: Inst, mode: Mode = "demo"):
        rt = hub.rt(mode)
        if inst not in rt.eng.states:
            raise HTTPException(404, "Actif absent de ce jeu de données")
        return rt.conditions(inst)

    @app.get("/chart")
    def chart(inst: Inst, tf: int = 1, n: int = Query(420, ge=10, le=3000), mode: Mode = "demo"):
        if tf not in (1, 5, 15, 60):
            raise ValueError("Unité de temps : 1, 5, 15 ou 60 minutes")
        return hub.rt(mode).chart(inst, tf, n)

    @app.get("/footprint")
    def footprint(inst: Inst, n: int = Query(14, ge=1, le=60), mode: Mode = "demo"):
        return hub.rt(mode).footprint(inst, n)

    @app.get("/signals")
    def signals(mode: Mode = "demo", limit: int = 300):
        rt = hub.rt(mode)
        with rt.lock:
            return [s.to_dict() | {"trigger_price": SPECS[s.inst].price(s.trigger), "stop_price": SPECS[s.inst].price(s.stop)} for s in rt.eng.signals[-limit:]]

    @app.get("/journal")
    def journal(mode: Mode = "demo", since: int = 0, limit: int = Query(600, le=5000), types: str = ""):
        rt = hub.rt(mode)
        T = set(filter(None, types.split(",")))
        with rt.lock:
            J = [j for j in rt.eng.journal[since:] if not T or j["type"] in T]
        return [{**j, "data": {k: v for k, v in j["data"].items() if k != "conditions"}, "has_conditions": "conditions" in j["data"]} for j in J[-limit:]]

    @app.get("/decisions/{n}")
    def decision(n: int, mode: Mode = "demo"):
        rt = hub.rt(mode)
        if not 0 <= n < len(rt.eng.journal):
            raise HTTPException(404, "Décision inconnue")
        return rt.eng.journal[n]

    @app.get("/decision-at")
    def decision_at(inst: Inst, t: int, mode: Mode = "demo"):
        L = hub.rt(mode).eng.decisions.get(inst, [])
        return next((d for d in reversed(L) if d["t"] <= t), None)

    @app.get("/trades")
    def trades(mode: Mode = "demo", all_runs: bool = False):
        rt = hub.rt(mode)
        T = hub.dbs[mode].trades() if all_runs else [t.to_dict() | {"run": rt.run} for t in rt.eng.closed]
        com = {t.trade_id: t.comment for t in rt.eng.closed}
        out = []
        for t in T:
            sp = SPECS[t["inst"]]
            P = lambda x: None if x is None else round(x * sp.tick, 4)
            out.append({**t, "comment": com.get(t["trade_id"], t.get("comment", "")) if t["run"] == rt.run else t.get("comment", ""), "avg_price": P(t["avg"]), "stop_price": P(t["stop"]), "stop0_price": P(t["stop0"]), "exit_price": P(t["exit_sum"] / t["exit_qty"]) if t["exit_qty"] else None,
                        "exits": [[e[0], e[1], P(e[2]), e[3], e[4]] for e in t["exits"]], "entries": [[e[0], P(e[1]), e[2]] for e in t["entries"]], "mae_points": P(t["mae"]), "mfe_points": P(t["mfe"])})
        return out

    @app.get("/positions")
    def positions(mode: Mode = "demo"):
        return hub.rt(mode).state()["positions"]

    @app.get("/orders")
    def orders(mode: Mode = "demo"):
        rt = hub.rt(mode)
        with rt.lock:
            return [o.to_dict() | {"price": None if o.px is None else SPECS[o.inst].price(o.px)} for o in list(rt.eng.broker.orders.values())[-400:]]

    @app.get("/equity")
    def equity(mode: Mode = "demo"):
        rt = hub.rt(mode)
        L = rt.eng.equity_curve
        return L[:: max(1, len(L) // 800)]

    # --- Configuration --------------------------------------------------------------------------
    @app.get("/configs")
    def configs():
        c = hub.common.config()
        return {"active": c, "list": hub.common.configs()}

    @app.get("/configs/schema")
    def cfg_schema():
        return {"params": schema(), "families": FAMILIES, "default": default_doc(), "common": default_doc("Configuration commune", True)}

    @app.get("/configs/{i}")
    def cfg_get(i: int):
        c = hub.common.config(i)
        return c | {"effective": {r: effective(c["doc"], r) for r in ROOTS}}

    @app.post("/configs/validate")
    def cfg_validate(b: ConfigIn):
        d = validate(b.doc)
        return {"ok": True, "version": digest(d), "effective": {r: effective(d, r) for r in ROOTS}, "witness": _witness(d)}

    def _witness(d):
        """Trade témoin : même signal MES / MNQ / MGC dimensionné avec les réglages proposés."""
        from ..risk.manager import unit_risk_cents, size
        from ..portfolio.trade import split_lots
        out = {}
        for r, dist in (("MES", 12), ("MNQ", 40), ("MGC", 14)):
            c, sp = effective(d, r), SPECS[r]
            u = unit_risk_cents(sp, dist, 2 * c.slippage, c.fee_side_cents, 1)
            b = c.start_equity_cents * c.risk_trade_pct / 100
            q = size(b, u, c.max_contracts, c.start_equity_cents, c.margin_cents)
            out[r] = {"stop_ticks": dist, "unit_risk": u, "budget": b, "qty": q, "lots": split_lots(c.exit_mode, q, c), "time_stop": c.scalp_time_min, "trail": c.trail_atr5}
        return out

    @app.post("/configs")
    def cfg_save(b: ConfigIn):
        i = hub.common.config_add(b.doc)
        c = hub.common.config(i)
        if b.activate:
            hub.common.set("active", i)
            for m, rt in hub.rts.items():
                if b.mode in (None, m) and rt.eng.version != c["version"]:
                    rt.command("config", doc=c["doc"])
        return c

    @app.post("/configs/{i}/activate")
    def cfg_activate(i: int):
        c = hub.common.config(i)
        hub.common.set("active", i)
        for rt in hub.rts.values():
            if rt.eng.version != c["version"]:
                rt.command("config", doc=c["doc"])
        return c

    @app.get("/profile")
    def profile_get():
        return hub.common.get("ui", {"include_gex": False, "show_gex_levels": False})

    @app.post("/profile")
    def profile_set(b: dict):
        p = {**hub.common.get("ui", {}), **{k: v for k, v in b.items() if isinstance(k, str) and len(json.dumps(v)) < 20000}}
        hub.common.set("ui", p)
        return p

    # --- Bot et replay --------------------------------------------------------------------------
    @app.post("/bot/{action}")
    def bot(action: Literal["start", "pause", "resume", "kill", "reconcile", "policy", "confirm", "comment"], b: BotIn):
        rt = hub.rt(b.mode)
        kw = {}
        if action == "policy":
            if not b.policy:
                raise ValueError("Politique manquante")
            kw["policy"] = b.policy
        if action == "confirm":
            kw["signal_id"] = b.signal_id
        if action == "comment":
            kw = {"trade_id": b.trade_id, "comment": b.comment or ""}
        ok, msg = rt.command(action, **kw)
        if action == "comment":
            for t in rt.eng.closed:
                if t.trade_id == b.trade_id:
                    rt.db.trade_put(rt.run, t.to_dict() | {"mode_run": rt.mode})
        return {"ok": ok, "message": msg, "bot": rt.state()["bot"]}

    @app.post("/replay")
    def replay(b: ReplayIn):
        rt = hub.rt(b.mode)
        a = b.action
        if a == "load":
            s = b.source or {"type": "scenario", "key": "demo"}
            if s.get("type") == "scenario" and s.get("key") not in SCENARIOS:
                raise KeyError("scénario")
            if s.get("type") == "tail":
                p = Path(s.get("path", ""))
                if b.mode != "paper" or not p.is_file() or p.suffix.lower() not in (".csv", ".txt"):
                    raise ValueError("Un fichier CSV local existant est attendu, en mode Simulation continue")
            if b.mode == "demo" and s.get("type") != "scenario":
                raise ValueError("La démo n'accepte que des scénarios fictifs ; utilisez le mode Replay")
            rt.load(s)
        elif a == "reset":
            rt.load(rt.src)
        elif a in ("play", "speed"):
            rt.play(True if a == "play" else rt.playing, b.speed)
        elif a == "pause":
            rt.play(False)
        elif a == "step":
            rt.step(b.step or "bar", b.inst)
        elif a == "seek":
            if b.t is None:
                raise ValueError("Instant manquant")
            rt.seek(b.t)
        return rt.state()

    # --- Analyse --------------------------------------------------------------------------------
    @app.post("/analyses")
    def analyses_post(b: AnalysisIn):
        rt = hub.rt(b.mode)
        if b.config_id is not None and hub.common.config(b.config_id)["version"] != rt.eng.version:
            raise ValueError("Cette configuration n'est pas active dans ce mode : activez-la avant d'analyser")
        i = hub.analysis.start(b.mode, b.instruments, b.horizons, b.include_gex)
        return {"id": i}

    @app.get("/analyses")
    def analyses_list(mode: Mode = "demo", limit: int = Query(100, le=500)):
        L = hub.dbs[mode].analyses(limit)
        return [{**{k: a[k] for k in ("id", "t_ref", "created", "badge", "fictive", "config", "include_gex", "total_ms", "run")}, "rows": [{k: r.get(k) for k in ("inst", "horizon", "status", "scores", "dominant", "undecided", "contradictory", "p0", "band", "end_time", "outcome", "probabilities", "gex_status", "gex_reason")} for r in a["rows"]]} for a in L]

    @app.get("/analyses/export")
    def analyses_export(mode: Mode = "demo", fmt: Literal["json", "csv"] = "json"):
        L = hub.dbs[mode].analyses(5000)
        if fmt == "json":
            return Response(json.dumps(L, ensure_ascii=False), media_type="application/json", headers={"Content-Disposition": 'attachment; filename="macroflow-analyses.json"'})
        o = io.StringIO()
        w = csv.writer(o, delimiter=";")
        w.writerow("analyse;heure_reference_utc;mode;donnees_fictives;version_parametres;version_scores;actif;echeance;horizon_min;statut;hausse;baisse;range;part_hausse;part_baisse;part_range;scenario;indecis;contradictoire;p0;demi_bande;fin_utc;prob_hausse;prob_baisse;prob_range;raisons;macro_bloquante;gex_demande;gex_statut;gex_utilise;gex_motif;resultat;cloture_finale".split(";"))
        for a in L:
            for r in a["rows"]:
                s, p, q, u = r.get("scores") or {}, r.get("parts") or {}, (r.get("probabilities") or {}).get("exact", {}), r.get("outcome") or {}
                w.writerow([a["id"], iso(a["t_ref"]), a["mode"], a["fictive"], a["config"], a["score_version"], r["inst"], r["contract"], r["horizon"], r["status"], *[s.get(k, "N/D") for k in ("hausse", "baisse", "range")], *[p.get(k, "N/D") for k in ("hausse", "baisse", "range")], r.get("dominant") or "N/D", r.get("undecided"), r.get("contradictory"), r.get("p0"),
                            (r.get("band") or {}).get("points"), iso(r["end_time"]) if r.get("end_time") else "", *[q.get(k, "N/D") for k in ("hausse", "baisse", "range")], " | ".join(r["arguments"] or r["missing"]), (r.get("macro") or {}).get("blocked"), r["gex_requested"], r["gex_status"], r["gex_used_in_model"], r["gex_reason"], u.get("class") or u.get("reason") or "en attente", u.get("close", "")])
        return PlainTextResponse("\ufeff" + o.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="macroflow-analyses.csv"'})

    @app.get("/analyses/{i}")
    def analyses_get(i: str, mode: Mode | None = None):
        r = hub.analysis.get(i)
        if r is None:
            r = next((a for m in ([mode] if mode else MODES) if (a := hub.dbs[m].analysis(i))), None)
        if r is None:
            raise HTTPException(404, "Analyse inconnue")
        return r

    @app.post("/analyses/{i}/cancel")
    def analyses_cancel(i: str):
        return {"ok": hub.analysis.cancel(i)}

    @app.post("/analyses/{i}/gex")
    def analyses_gex(i: str, b: GexIn):
        r = hub.analysis.set_gex(i, b.include_gex)
        if r is None:
            raise HTTPException(404, "Analyse trop ancienne : relancez une analyse")
        return r

    @app.get("/analysis-quality")
    def analysis_quality(mode: Mode = "demo"):
        """Qualité des prévisions figées, mesurée séparément de la performance des trades. Fenêtres non chevauchantes."""
        out = {}
        seen: dict = {}
        for a in sorted(hub.dbs[mode].analyses(5000), key=lambda a: a["t_ref"]):
            for r in a["rows"]:
                if not (r.get("outcome") or {}).get("class") or not r["scores"]:
                    continue
                k = (r["inst"], r["horizon"])
                if r["p0_time"] < seen.get((a["run"], *k), 0):
                    continue
                seen[(a["run"], *k)] = r["end_time"]
                x = out.setdefault(f"{k[0]}-{k[1]}", {"inst": k[0], "horizon": k[1], "n": 0, "hits": 0, "decided": 0, "classes": {}, "brier": None, "pn": 0})
                c = r["outcome"]["class"]
                x["n"] += 1
                x["classes"][c] = x["classes"].get(c, 0) + 1
                if not r["undecided"]:
                    x["decided"] += 1
                    x["hits"] += r["dominant"] == c
                p = (r.get("probabilities") or {}).get("exact")
                if p:
                    x["brier"] = (x["brier"] or 0) + sum((p[s] - (s == c)) ** 2 for s in p)
                    x["pn"] += 1
        for x in out.values():
            x["brier"] = x["brier"] / x["pn"] if x["pn"] else None
        return {"rows": list(out.values()), "note": "Les scores techniques ne sont pas des probabilités : seul le taux d'accord du scénario dominant est rapporté."}

    @app.post("/models/validate")
    def models_validate(b: ModelIn):
        doc = hub.common.config()["doc"]
        if b.source == "synthetic":
            origin = {"fictive": True, "aggressor": "signé", "rights": True, "dataset": "synthetic"}
            base = R.spec(sessions=b.sessions, doc=doc, roots=b.instruments)
        else:
            m = hub.data.meta(b.source)
            if m["level"] == "C":
                raise ValueError("Des bougies seules ne permettent pas de calculer les six indicateurs : aucun modèle possible")
            origin = {"fictive": bool(m.get("fictive")), "aggressor": "signé" if m["level"] == "A" and m.get("signed_by_source") else "estimé", "rights": bool(m.get("rights")), "dataset": b.source, "version": m["version"]}
            base = R.spec(source=b.source, doc=doc, roots=b.instruments)
        return {"id": hub.jobs.models(base, origin, b.instruments, b.horizons)}

    @app.get("/models")
    def models():
        return [{k: v for k, v in m.items() if k not in ("coef", "mean", "std", "day_scores")} for m in hub.common.models()]

    @app.get("/models/coefficients")
    def model_coef(inst: Inst, horizon: int):
        return hub.common.model(inst, horizon) or {}

    # --- Laboratoire ----------------------------------------------------------------------------
    @app.post("/backtests")
    def backtests(b: BacktestIn):
        doc = hub.common.config(b.config_id)["doc"]
        base = R.spec(source=b.source, sessions=b.sessions, exit_mode=b.exit_mode, roots=b.roots, doc=doc, **{"from": b.date_from, "to": b.date_to})
        if b.plan == "ohlcv":
            if b.source == "synthetic":
                raise ValueError("La variante OHLCV s'applique à un jeu de bougies importé")
            return {"id": hub.jobs.ohlcv(b.source, doc)}
        if b.source != "synthetic" and hub.data.meta(b.source)["level"] == "C":
            raise ValueError("Jeu de bougies seules : la stratégie stricte est désactivée. Choisissez la variante OHLCV simplifiée.")
        if b.plan == "optimize":
            return {"id": hub.jobs.optimize(base)}
        names = {"single": "Test simple", "exits": "Comparaison des sorties", "macro": "Apport du filtre macro", "ablation": "Apport de chaque filtre", "stress": "Coûts et délais", "neighbors": "Paramètres voisins", "personal": "Seuils par actif ou communs"}
        return {"id": hub.jobs.backtest(b.plan, base, names[b.plan])}

    @app.get("/backtests")
    def bt_list():
        return hub.jobs.list()

    @app.get("/backtests/{i}")
    def bt_get(i: str):
        j = hub.jobs.get(i)
        if not j:
            raise HTTPException(404, "Tâche inconnue")
        return j

    @app.post("/compare-exits")
    def compare_exits(mode: Mode = "demo"):
        """Trois gestions de sortie à partir des mêmes entrées, sur le scénario courant."""
        from ..engine.factory import scenario_engine, run
        rt = hub.rt(mode)
        if rt.src.get("type") != "scenario":
            raise ValueError("Comparaison disponible sur les scénarios ; pour un jeu importé, utilisez le laboratoire")
        out = []
        for m, n in (("scalping", "Scalping"), ("day", "Day trading"), ("hybrid", "Hybride")):
            e, ev = scenario_engine(rt.src["key"], rt.eng.doc, isolated=True, exit_mode=m, run_id="iso")
            e.command("start")
            run(e, ev)
            out.append({"mode": m, "name": n, "net": sum(t.net_cents() for t in e.closed), "trades": [{"id": t.trade_id, "inst": t.inst, "side": t.side, "t_open": t.t_open, "t_close": t.t_close, "avg": SPECS[t.inst].price(t.avg), "stop0": SPECS[t.inst].price(t.stop0), "qty": t.entry_qty, "net": t.net_cents(), "r": t.r_net, "why": t.exit_reason, "exits": [[x[0], SPECS[t.inst].price(x[2]), x[3], x[4]] for x in t.exits]} for t in e.closed]})
        same = len({tuple((t["id"], t["avg"]) for t in x["trades"]) for x in out}) == 1
        return {"scenario": rt.src["key"], "results": out, "same_entries": same, "note": "Portefeuilles isolés de 4 contrats, sans contrainte commune. Le scénario complet est utilisé, y compris la suite que le replay ne montre pas encore."}

    # --- Imports --------------------------------------------------------------------------------
    @app.post("/imports/validate")
    async def imp_validate(file: UploadFile = File(...)):
        ext = Path(file.filename or "").suffix.lower()
        if ext not in (".csv", ".txt", ".parquet", ".pq", ".ics"):
            raise ValueError("Formats acceptés : CSV, Parquet et ICS")
        for old in hub.uploads.glob("*"):
            if time.time() - old.stat().st_mtime > 86400:
                old.unlink(missing_ok=True)
        tok = uuid.uuid4().hex + ext
        with (hub.uploads / tok).open("wb") as f:
            while b := await file.read(1 << 20):
                f.write(b)
        if ext == ".ics":
            ev = MS.decode_ics((hub.uploads / tok).read_bytes())
            return {"token": tok, "kind": "ics", "count": len(ev), "sample": ev[:12]}
        return {"token": tok, "name": file.filename, **await asyncio.to_thread(FL.preview, hub.uploads / tok)}

    def _upload(tok):
        p = hub.uploads / Path(tok).name
        if not p.exists():
            raise ValueError("Fichier expiré : sélectionnez-le de nouveau")
        return p

    @app.post("/imports")
    def imports(b: ImportIn):
        p = _upload(b.token)
        miss = [f for f in FL.KINDS[b.kind]["req"] if not b.mapping.get(f)]
        if miss:
            raise ValueError("Colonnes à associer : " + ", ".join(miss))
        cols, rep = FL.parse(p, b.kind, b.mapping, b.timezone)
        if not rep["valid"]:
            return JSONResponse({"ok": False, "report": rep, "error": "Aucune ligne valide"}, 422)
        cal = b.calendar
        if cal:
            from ..calendars.market import MarketCalendar
            MarketCalendar.from_dict(cal)
        m = hub.data.save(b.name, b.kind, cols, rep, {"source": b.source, "rights": b.rights, "signed_by_source": b.signed_by_source, "delay_s": b.delay_s, "contracts": b.contracts, "calendar": cal, "sequence_contiguous": b.sequence_contiguous, "fictive": b.fictive, "provenance": p.name[-12:]}, b.dataset)
        p.unlink(missing_ok=True)
        return {"ok": True, "report": rep, "dataset": m}

    @app.get("/datasets")
    def datasets():
        return hub.data.list()

    @app.get("/datasets/{d}/plan")
    def ds_plan(d: str):
        p = hub.data.plan(d)
        return {"contracts": {r: {str(k): v for k, v in m.items()} for r, m in p["contracts"].items()}, "block": p["block"], "rolls": p["rolls"], "days": [str(x) for x in p["days"]]}

    @app.delete("/datasets/{d}")
    def ds_del(d: str):
        hub.data.meta(d)
        hub.data.remove(d)
        return {"ok": True}

    @app.get("/imports/template/{kind}")
    def template(kind: str):
        T = {"transactions": "event_time_utc,received_at_utc,venue,instrument_id,sequence,trade_id,price,quantity,aggressor_side,flags\n2026-03-17T14:30:00.120Z,2026-03-17T14:30:00.140Z,CME,MESM6,1,T1,6900.25,3,BUY,\n",
             "cotations": "event_time_utc,received_at_utc,instrument_id,sequence,best_bid,bid_size,best_ask,ask_size\n2026-03-17T14:30:00.100Z,2026-03-17T14:30:00.120Z,MESM6,1,6900.00,12,6900.25,9\n",
             "bougies": "start_utc,end_utc,instrument_id,timeframe,open,high,low,close,volume,is_final\n2026-03-17T14:30:00Z,2026-03-17T14:31:00Z,MESM6,1,6900.00,6901.25,6899.75,6901.00,640,true\n",
             "macro": "event_id;family;title;period;unit;transform;scheduled;timezone;source;kind;previous;consensus;consensus_at;label\ncpi-2026-03;CPI;CPI mensuel;mars 2026;%;variation mensuelle CVS;2026-04-14T08:30;America/New_York;https://www.bls.gov;major;0.2;0.3;2026-04-13T12:00;estimation personnelle\n",
             "options": "option_id,kind,strike,expiry,timezone,multiplier,style,open_interest,oi_date,oi_available_at,implied_volatility,rate,gamma,gamma_unit,value_time,net_dealer,net_method,net_time,source_contract,underlying,underlying_time\nESM6-C6900,C,6900,2026-03-20T16:00,America/New_York,50,european,1200,2026-03-16,2026-03-17T07:00,0.16,0.04,,,2026-03-17T09:59,,,,ESM6,6898.5,2026-03-17T09:59\n",
             "flux": "type,event_time,received_at,instrument,sequence,trade_id,price,quantity,side\nQ,2026-03-17T14:30:00.100Z,,MES-DEMO,1,6900.00,12,6900.25,9\nT,2026-03-17T14:30:00.120Z,,MES-DEMO,2,T1,6900.25,3,BUY\n"}
        if kind not in T:
            raise KeyError("modèle")
        return PlainTextResponse(T[kind], media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="modele-{kind}.csv"'})

    # --- Macro ----------------------------------------------------------------------------------
    @app.get("/macro/calendar")
    def macro_calendar(mode: Mode = "demo"):
        """Événements du jeu courant (séparés) et calendrier public ou importé."""
        rt = hub.rt(mode)
        with rt.lock:
            now = rt.eng.now
            ev = [e.as_dict() for e in rt.eng.macro.events.values()]
            stat = {r: rt._macro(r) for r in rt.eng.states}
            cfg = rt.eng.cfg["MES"] if "MES" in rt.eng.cfg else next(iter(rt.eng.cfg.values()))
            win = {e.event_id: e.window(cfg) for e in rt.eng.macro.events.values()}
        hist = _surprises()
        for e in ev:
            w = win[e["event_id"]]
            e["window"] = None if not w else {"start": w[0], "end": w[1], "note": w[2]}
            e["standardized"] = standardized([s for t, s in hist.get(e["family"], []) if t < (e["scheduled"] or 0)], e["surprise"]) if e["surprise"] is not None else None
        pub = sorted(hub.common.calendar(), key=lambda e: e["scheduled"])
        return {"now": now, "status": stat, "events": sorted(ev, key=lambda e: e["scheduled"] or 0), "public": pub, "links": MS.LINKS}

    def _surprises():
        """Surprises fictives antérieures, par famille, pour la standardisation de la démo."""
        from ..adapters.synthetic import macro_day
        from ..engine.factory import CAL
        if not hasattr(hub, "_sur"):
            out: dict = {}
            for d in CAL.trading_days(DEMO_DAY.replace(day=16), -160):
                e = macro_day("demo", d)
                if e:
                    out.setdefault(e["family"], []).append((at(d, e["hhmm"]), round(e["value"] - e["consensus"], 6)))
            hub._sur = out
        return hub._sur

    @app.post("/macro/events")
    def macro_event(b: MacroIn):
        """Saisie ou correction horodatée. « manual_clear » exige une note."""
        d = dict(b.data)
        if b.kind == "manual_clear" and not str(d.get("note", "")).strip():
            raise ValueError("Une note de vérification est exigée pour lever une suspension")
        if b.kind in ("consensus", "release", "revision"):
            d["value"] = float(d["value"])
        if b.kind == "consensus":
            d["label"] = "estimation personnelle"
        if b.kind == "schedule":
            d = {k: v for k, v in d.items() if k in ("family", "title", "kind", "unit", "transform", "period", "scheduled", "country", "source", "link", "conference", "prev_initial", "instruments")}
            d["scheduled"] = int(d["scheduled"])
        ok, msg = hub.rt(b.mode).command("macro", event_id=b.event_id, kind=b.kind, data=d)
        return {"ok": ok, "message": msg}

    @app.post("/macro/import")
    def macro_import(token: str, mode: Mode | None = None):
        """Calendrier ICS ou CSV. Une prévision garde son heure de saisie et son étiquette."""
        p = _upload(token)
        if p.suffix == ".ics":
            return {"ok": True, "count": hub.common.calendar_put("Import ICS", MS.decode_ics(p.read_bytes()))}
        from zoneinfo import ZoneInfo
        cols, rows = FL.read_rows(p)
        ev, msgs, err = [], [], []
        for n, r in enumerate(rows, 2):
            try:
                z = ZoneInfo(r.get("timezone") or "America/New_York")
                t = parse_iso(r["scheduled"], z)
                k = r.get("kind") or MS.classify(r["title"])[1]
                if k not in ("major", "fomc", "high", "low"):
                    raise ValueError(f"importance « {k} » inconnue")
                e = {"uid": r["event_id"], "title": r["title"], "scheduled": t, "precision": "minute", "family": r["family"], "kind": k, "unit": r.get("unit", ""), "period": r.get("period", ""), "transform": r.get("transform", ""), "link": r.get("source", "")}
                f = lambda x: float(str(x).replace(",", ".")) if x not in (None, "") else None
                e["prev_initial"], c = f(r.get("previous")), f(r.get("consensus"))
                if c is not None:
                    e["consensus"], e["consensus_at"], e["consensus_label"] = c, parse_iso(r["consensus_at"], z), r.get("label") or "estimation personnelle"
                ev.append(e)
            except Exception as ex:
                err.append({"line": n, "message": str(ex) or type(ex).__name__})
        return {"ok": bool(ev), "count": hub.common.calendar_put("Import CSV", ev), "errors": err}

    @app.get("/macro/releases")
    def macro_releases():
        return {"news": hub.common.news(), "sync": hub.sync}

    @app.get("/macro/series")
    def macro_series(ids: str = "", how: Literal["niveau", "mensuel", "annuel", "variation"] = "niveau"):
        L = hub.common.series_list()
        meta = {k: {"label": v[0], "theme": v[1], "unit": v[2], "freq": v[3], "sa": v[4], "source": "BLS", "link": f"https://data.bls.gov/timeseries/{k}"} for k, v in MS.SERIES.items()}
        meta |= {k: {"label": v[0], "theme": v[1], "unit": "%", "freq": "quotidien", "sa": None, "source": "Trésor US", "link": "https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics"} for k, v in MS.TREASURY.items()}
        out = {}
        for i in filter(None, ids.split(",")):
            if i in ("SPREAD_10_2", "BREAKEVEN_10"):
                out[i] = MS.curve_metrics(hub.common)["spread_10_2_bp" if i == "SPREAD_10_2" else "breakeven_10"]
            else:
                rows = hub.common.series_get(i)
                out[i] = MS.transform(rows, how) if i in MS.SERIES else rows
        return {"available": [{**x, **meta.get(x["id"], {"theme": "import", "unit": "", "freq": "", "sa": None})} for x in L], "derived": [{"id": "SPREAD_10_2", "label": "Écart 10 ans moins 2 ans", "unit": "points de base", "theme": "taux nominaux"}, {"id": "BREAKEVEN_10", "label": "Compensation d'inflation 10 ans (approchée)", "unit": "%", "theme": "taux réels"}],
                "expected": [{"id": k, **v} for k, v in meta.items() if k not in {x["id"] for x in L}], "unavailable": [dict(zip(("label", "theme", "how", "link"), u)) for u in MS.UNAVAILABLE], "data": out}

    @app.post("/macro/sync")
    def macro_sync(auto_min: int | None = None, run: bool = True):
        if auto_min is not None:
            hub.sync["auto_min"] = max(0, min(1440, auto_min))
            hub.common.set("macro_auto", hub.sync["auto_min"])
        if run:
            hub.do_sync()
        return hub.sync

    @app.get("/macro/sync")
    def macro_sync_state():
        return hub.sync

    @app.post("/macro/sources/{sid}/reset")
    def macro_reset(sid: str):
        MS.BY_ID[sid]
        hub.fetch.reset(sid)
        return {"ok": True}

    @app.get("/macro/events/{eid}/reaction")
    def macro_reaction(eid: str, mode: Mode = "demo", anchor: Literal["official", "received"] = "official"):
        rt = hub.rt(mode)
        with rt.lock:
            e = rt.eng.macro.events.get(eid)
            if not e:
                raise HTTPException(404, "Événement inconnu")
            t0 = e.official_at if anchor == "official" else e.received_at
            near = [x.title for x in rt.eng.macro.events.values() if x is not e and x.scheduled and e.scheduled and abs(x.scheduled - e.scheduled) <= 60 * MIN and x.status != "annulé"]
            res = {i: reaction(st, t0, rt.eng.now) for i, st in rt.eng.states.items()}
        return {"event": e.as_dict(), "anchor": anchor, "t0": t0, "insts": res, "concurrent": near, "note": "Observation descriptive. Simultanéité ne vaut pas causalité."}

    @app.get("/macro/brief")
    def macro_brief(mode: Mode = "demo"):
        """Résumé par règles locales, sans IA. Reste hors du moteur de décision."""
        rt = hub.rt(mode)
        with rt.lock:
            now = rt.eng.now
            ev = sorted(rt.eng.macro.events.values(), key=lambda e: e.scheduled or 0)
            L = []
            f = lambda x, u: "N/D" if x is None else f"{x:g}".replace(".", ",") + (" %" if u == "%" else f" {u}")
            for e in ev:
                c = e.frozen_consensus()
                if e.received_at:
                    s = e.surprise()
                    L.append({"t": e.received_at, "text": f"{e.title} : {f(e.first_value, e.unit)}" + (f" contre {f(c[1], e.unit)} ({c[2]}), surprise {s:+g} {'point de pourcentage' if e.unit == '%' else e.unit}".replace(".", ",") if s is not None else ", surprise N/D (aucun consensus préalable)") + (f". Précédent révisé de {f(e.prev_initial, e.unit)} à {f(e.prev_revised, e.unit)}" if e.revision() else ""), "source": e.source})
                elif e.scheduled and e.scheduled > now:
                    w = e.window(rt.eng.cfg[next(iter(rt.eng.cfg))])
                    L.append({"t": e.scheduled, "text": f"{hm(e.scheduled)} New York : {e.title}" + (f", attendu {f(c[1], e.unit)} ({c[2]})" if c else ", aucun consensus") + (f". Entrées suspendues dès {hm(w[0])}." if w else "."), "source": e.source})
        m = MS.curve_metrics(hub.common)
        if m["spread_10_2_bp"] and not rt.fictive:
            x = m["spread_10_2_bp"][-1]
            L.append({"t": None, "text": f"Écart US 10 ans moins 2 ans : {x['value']:g} points de base au {x['period']} (donnée quotidienne).", "source": "Trésor US"})
        return {"generated": now, "badge": rt.badge(), "lines": L or [{"t": None, "text": "Aucune information vérifiée disponible.", "source": ""}]}

    # --- Sources et latence ---------------------------------------------------------------------
    @app.get("/feeds/status")
    def feeds():
        rows = []
        for m, rt in hub.rts.items():
            for i, st in rt.eng.states.items():
                rows.append({"mode": m, "inst": i, "contract": st.contract_id, "provider": "Générateur MACROFLOW" if rt.src.get("type") == "scenario" else "Import local" if rt.src.get("type") == "dataset" else "Fichier local en continu", "status": "DÉMO" if rt.fictive else "HISTORIQUE" if rt.src.get("type") == "dataset" else "NON VÉRIFIÉ",
                             "depth": "transactions signées + meilleures cotations" if st.signed else "bougies OHLCV", "feed": st.status, "last": max(x for x in (st.last_recv, st.q_recv, 0) if x is not None) or None, "now": rt.eng.now, "queue": 0 if rt.tail else None, "delay": 0 if rt.fictive else rt.src.get("delay_s"), "issues": st.issues,
                             "message": "réception confirmée" if st.last_recv else "connecté sans message vérifié", "authorization": "données fictives" if rt.fictive else "déclarée par l'utilisateur"})
        return {"market": rows, "macro": hub.fetch.status(), "sync": hub.sync, "allowed_domains": sorted(MS.ALLOWED), "contacted": sorted(hub.fetch.contacted), "datasets": hub.data.list(),
                "real_time": "Aucune source gratuite, officielle et autorisée de transactions CME ou COMEX en temps réel n'a été identifiée. Aucune n'est donc activée."}

    @app.get("/latency")
    def latency():
        return {"w60": hub.meter.view(60), "w900": hub.meter.view(900), "display": hub.display, "hardware": {"cpu": os.cpu_count(), "machine": platform.machine(), "system": platform.system(), "python": platform.python_version()}, "version": __version__,
                "note": "Durées locales mesurées sur données fictives ou fichiers locaux. Elles ne disent rien de la vitesse d'un marché réel."}

    @app.post("/feeds/test")
    def feed_test(sid: str):
        """Vérifie une source publique choisie, dans les limites de son quota."""
        t = time.perf_counter()
        try:
            key = "CUSR0000SA0" if sid == "bls_api" else str(datetime.now(NY).year) if sid.startswith("ust") else ""
            raw, _ = hub.fetch.get(sid, key, url=MS.BY_ID[sid]["url"] + key if sid == "bls_api" else None)
            n = len(MS.decode_bls(raw)) if sid == "bls_api" else len(MS.decode_treasury(raw)) if sid.startswith("ust") else len(MS.decode_ics(raw)) if sid == "bls_ics" else len(MS.decode_rss(raw))
            return {"ok": n > 0, "message": f"Réception confirmée : {n} élément(s) décodé(s)", "ms": round(1000 * (time.perf_counter() - t))}
        except MS.SourceError as e:
            return {"ok": False, "message": str(e), "ms": round(1000 * (time.perf_counter() - t))}

    @app.post("/feeds/reconnect")
    def feed_reconnect(mode: Mode = "paper"):
        rt = hub.rt(mode)
        with rt.lock:
            if rt.tail is None:
                return {"ok": True, "message": "Source locale lue depuis le disque : rien à reconnecter"}
            rt.eng._control(next(iter(rt.eng.states)), rt.eng.states[next(iter(rt.eng.states))], "resync")
        return {"ok": True, "message": "Lecture reprise au dernier point de contrôle"}

    # --- GEX ------------------------------------------------------------------------------------
    @app.get("/gex")
    def gex(inst: Inst, mode: Mode = "demo"):
        rt = hub.rt(mode)
        ch, snap, cfg, now = hub.analysis.gex_snapshot(rt, inst)
        st, why = G.assess(ch, now, cfg, snap, False, "aucun modèle enrichi validé")
        return {"inst": inst, "now": now, "status": st, "reason": why, "snapshot": snap, "chain": None if ch is None else {k: v for k, v in asdict(ch).items() if k != "options"} | {"n": len(ch.options)}, "refresh": {"strikes": cfg.gex_strike_s, "levels": cfg.gex_level_s}, "convention": "USD d'équivalent notionnel de couverture pour 1 % du sous-jacent"}

    @app.post("/gex/demo")
    def gex_demo(mode: Mode = "demo"):
        rt = hub.rt(mode)
        if not rt.fictive:
            raise ValueError("Une chaîne fictive ne s'attache qu'à des données fictives")
        with rt.lock:
            for i, st in rt.eng.states.items():
                hub.analysis.chains.setdefault(mode, {})[i] = G.demo_chain(i, st.last * st.spec.tick, rt.eng.now, rt.day)
        return {"ok": True, "message": "Chaînes GEX FICTIVES chargées pour les trois actifs"}

    @app.delete("/gex")
    def gex_clear(mode: Mode = "demo", inst: Inst | None = None):
        c = hub.analysis.chains.get(mode, {})
        c.pop(inst, None) if inst else c.clear()
        return {"ok": True}

    @app.post("/gex/import")
    def gex_import(token: str, inst: Inst, mode: Mode = "replay", source: str = "Import local", matched: bool = False, fictive: bool = False, oi_universe: float | None = None):
        ch, rep = parse_chain(_upload(token), inst, source, matched, fictive, oi_universe)
        if ch.options:
            hub.analysis.chains.setdefault(mode, {})[inst] = ch
        return {"ok": bool(ch.options), "report": rep}

    # --- Exports --------------------------------------------------------------------------------
    @app.get("/exports/{kind}")
    def exports(kind: Literal["journal", "trades", "config", "decisions"], mode: Mode = "demo", fmt: Literal["json", "csv"] = "json"):
        rt = hub.rt(mode)
        head = {"application": "MACROFLOW", "version": __version__, "mode": mode, "donnees_fictives": rt.fictive, "source": rt.badge()["text"], "run": rt.run, "configuration": rt.eng.version, "exporte_le": datetime.now().astimezone().isoformat(timespec="seconds")}
        with rt.lock:
            data = hub.common.config()["doc"] if kind == "config" else trades(mode) if kind == "trades" else rt.eng.decisions if kind == "decisions" else list(rt.eng.journal)
        name = f"macroflow-{kind}-{mode}"
        if fmt == "json" or kind in ("config", "decisions"):
            return Response(json.dumps(data if kind == "config" else {**head, "donnees": data}, ensure_ascii=False, indent=1, default=str), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{name}.json"'})
        o = io.StringIO()
        w = csv.writer(o, delimiter=";")
        E = lambda t: iso(t) if t else ""
        if kind == "trades":
            w.writerow("trade;actif;sens;strategie;gestion;ouverture_utc;cloture_utc;quantite;prix_moyen;stop_initial;prix_sortie_moyen;brut_usd;frais_usd;net_usd;r_net;risque_usd;mae_points;mfe_points;motif_entree;motif_sortie;commentaire;configuration;donnees_fictives".split(";"))
            for t in data:
                w.writerow([t["trade_id"], t["inst"], "achat" if t["side"] > 0 else "vente", t["strategy"], t["mode"], E(t["t_open"]), E(t["t_close"]), t["entry_qty"], t["avg_price"], t["stop0_price"], t["exit_price"], t["gross"] / 100, t["fees"] / 100, t["net"] / 100, round(t["r_net"], 3) if t["r_net"] is not None else "", round(t["risk_cents"] / 100, 2), t["mae_points"], t["mfe_points"], t["entry_reason"], t["exit_reason"], _safe(t["comment"]), t["config"], rt.fictive])
        else:
            w.writerow(["n", "heure_utc", "type", "actif", "message", "donnees"])
            for j in data:
                w.writerow([j["n"], E(j["t"]), j["type"], j["inst"] or "", j["msg"], json.dumps({k: v for k, v in j["data"].items() if k != "conditions"}, ensure_ascii=False, default=str)])
        return PlainTextResponse("\ufeff" + o.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})

    def _safe(s):
        """Un commentaire ne doit pas devenir une formule de tableur."""
        return "'" + s if s[:1] in "=+-@" else s

    # --- Flux d'affichage -----------------------------------------------------------------------
    @app.websocket("/stream")
    async def stream(ws: WebSocket):
        o = ws.headers.get("origin")
        if (o and urlparse(o).hostname not in OK) or (ws.headers.get("host") or "").rsplit(":", 1)[0].strip("[]") not in OK:
            await ws.close(4403); return
        await ws.accept()
        opt = {"mode": ws.query_params.get("mode", "demo"), "ms": 50}
        if opt["mode"] not in MODES:
            await ws.close(4404); return
        cid = uuid.uuid4().hex[:6]
        seq = 0

        async def reader():
            while True:
                m = await ws.receive_json()
                if m.get("type") == "ping":
                    await ws.send_json({"ch": "pong", "c0": m.get("c0"), "s1": time.time() * 1000})
                elif m.get("type") == "rate":
                    opt["ms"] = max(20, min(1000, int(m.get("ms", 50))))
                elif m.get("type") == "resync":
                    opt["full"] = True
                elif m.get("type") == "lat":            # mesures du navigateur, décalage d'horloge estimé et son incertitude
                    hub.display[cid] = {k: m.get(k) for k in ("rtt_ms", "offset_ms", "uncertainty_ms", "display", "at")}
                    for v in (m.get("samples") or [])[:200]:
                        hub.meter.add("serveur_affichage_estime_ms", float(v))
        rd = asyncio.create_task(reader())
        last: dict = {}
        jn = None
        try:
            rt = await asyncio.to_thread(hub.rt, opt["mode"])
            rev = -1
            while not rd.done():
                t0 = time.perf_counter()
                if rt.rev != rev or opt.get("full") or not last:
                    rev = rt.rev
                    s = await asyncio.to_thread(rt.state)
                    full = not last or opt.pop("full", False) or s["run"] != last.get("run")
                    n = s["journal_n"]
                    if jn is None or n < jn or n - jn > 400 or full:
                        jn, trunc = max(0, n - 200), True      # client lent : reprise par instantané
                    else:
                        trunc = False
                    d = s if full else {k: v for k, v in s.items() if k != "insts" and last.get(k) != v}
                    if not full:
                        ch = {i: {a: b for a, b in v.items() if last["insts"].get(i, {}).get(a) != b} for i, v in s["insts"].items()}
                        ch = {i: v for i, v in ch.items() if v}
                        if ch:
                            d["insts"] = ch
                    J = [{**j, "data": {k: v for k, v in j["data"].items() if k != "conditions"}, "has_conditions": "conditions" in j["data"]} for j in rt.eng.journal[jn:n]]
                    jn = n
                    if d or J:
                        seq += 1
                        b = time.perf_counter()
                        await ws.send_text(json.dumps({"ch": "snapshot" if full else "market", "seq": seq, "ts": time.time() * 1000, "d": d, "journal": J, "journal_reset": trunc}, separators=(",", ":"), ensure_ascii=False))
                        hub.meter.add("envoi_ms", (time.perf_counter() - b) * 1000)
                        hub.meter.add("photographie_ms", (b - t0) * 1000)
                    last = s
                    # alerte critique : pas d'attente
                    if any(j["type"] in ("RISQUE", "FLUX", "MACRO") for j in J):
                        continue
                await asyncio.sleep(max(.004, opt["ms"] / 1000 - (time.perf_counter() - t0)))
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            rd.cancel()
            hub.display.pop(cid, None)

    @app.get("/channels")
    def channels():
        return {"stream": "/stream : snapshot, market (différentiel), pong", "macro": "journal type MACRO", "risk": "journal type RISQUE", "health": "journal type FLUX et /latency"}

    if DIST.exists():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            f = (DIST / path).resolve()
            return FileResponse(f if path and f.is_file() and DIST.resolve() in f.parents else DIST / "index.html")
    return app


def parse_chain(p: Path, inst, source, matched, fictive, universe):
    """Import d'une chaîne d'options, diagnostic ligne par ligne."""
    from zoneinfo import ZoneInfo
    _, rows = FL.read_rows(p)
    now = int(time.time() * SEC)
    opts, err, src, und, uat = [], [], "", None, None
    for n, r in enumerate(rows, 2):
        try:
            z = ZoneInfo((r.get("timezone") or "America/New_York"))
            f = lambda k: float(str(r[k]).replace(",", ".")) if r.get(k) not in (None, "") else None
            t = lambda k: (parse_iso(str(r[k]), z) if r.get(k) not in (None, "") else None)
            k = str(r["kind"]).upper()[:1]
            if k not in "CP":
                raise ValueError("kind : C ou P attendu")
            if len(str(r["expiry"])) <= 10:
                raise ValueError("expiry : heure exacte d'échéance attendue")
            st = (r.get("style") or "").lower()
            if st not in ("european", "american"):
                raise ValueError("style : european ou american attendu")
            if f("multiplier") is None or f("strike") is None:
                raise ValueError("strike et multiplier obligatoires")
            opts.append(G.Opt(str(r["option_id"]), k, f("strike"), t("expiry"), f("multiplier"), st, f("open_interest"), f("implied_volatility"), f("rate") or 0.0, f("gamma"), r.get("gamma_unit") or "", f("net_dealer"), r.get("net_method") or "", str(r.get("oi_date") or ""), t("oi_available_at"), t("value_time"), t("net_time")))
            src = r.get("source_contract") or src
            und, uat = f("underlying") or und, t("underlying_time") or uat
        except Exception as ex:
            err.append({"line": n, "message": str(ex) if str(ex) and not isinstance(ex, KeyError) else f"colonne absente : {ex}"})
    ok = matched and src.upper().startswith(inst)
    ch = G.Chain("IMP-" + uuid.uuid4().hex[:6], inst, src, opts, und, uat, max([x for o in opts for x in (o.oi_at, o.vol_at) if x] or [now]), source, max((o.oi_date for o in opts), default=""), fictive, ok, "" if ok else f"contrat source {src or 'inconnu'} : référence distincte, strikes non transposés", universe)
    return ch, {"rows": len(opts) + len(err), "valid": len(opts), "errors": len(err), "error_lines": err[:200], "source_contract": src, "matched": ok}
