"""Serveur local MACROFLOW. Écoute sur la boucle locale, sans compte, sans clé, sans passerelle d'exécution réelle."""
from __future__ import annotations
import asyncio, csv, io, json, os, platform, re, shutil, sqlite3, tempfile, threading, time, uuid
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import date, datetime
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
from ..instruments import SPECS, ROOTS, demo_contract, expected_last_trade, month_of
from ..timeutil import SEC, MIN, iso, at, parse_iso, to_us, NY, hm, zone, number, ny_date
from ..storage.db import ModeDB, CommonDB
from ..engine.factory import VAR
from ..adapters.scenarios import SCENARIOS
from ..adapters.synthetic import DEMO_DAY
from ..adapters import files as FL, formats as FM
from ..telemetry.meter import Meter
from ..analysis.service import AnalysisService
from ..macro_releases import sources as MS
from ..macro_calendar.model import MacroEvent, standardized
from ..event_study.reaction import reaction
from ..gex import core as G
from ..backtest import runner as R
from .runtime import Runtime, MODES
from .jobs import Jobs
try:
    from ..adapters import bulk as BK
except ImportError:                                  # version navigateur : ni lecteur CSV d'Arrow, ni DuckDB ; lecture ligne par ligne
    BK = None

ROOT = Path(__file__).resolve().parents[3]
DIST = ROOT / "web" / "dist"
Mode = Literal["demo", "replay", "paper"]
MAX_UPLOAD = 8 << 30
Inst = Literal["MES", "MNQ", "MGC"]


# famille -> (série BLS, transformation affichée, facteur vers l'unité de l'annonce)
RELEASE = {"CPI": ("CUSR0000SA0", "mensuel", 1), "PPI": ("WPSFD4", "mensuel", 1), "NFP": ("CES0000000001", "variation", 1000), "JOLTS": ("JTS000000000000000JOL", "niveau", 1000), "RETAIL": ("CEN_RS", "mensuel", 1)}


class M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AnalysisIn(M):
    mode: Mode = "demo"
    instruments: list[Inst] = Field(default_factory=lambda: list(ROOTS), min_length=1, max_length=3)
    horizons: list[Literal[5, 30]] = Field(default_factory=lambda: [5, 30], min_length=1, max_length=2)
    include_gex: bool = False
    config_id: int | None = None


class ContactIn(M):
    contact: str = Field("", max_length=120)


class SandboxIn(M):
    inst: Inst
    mode: Mode = "demo"
    call_share: float = Field(ge=-1, le=1)
    put_share: float = Field(ge=-1, le=1)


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
    inst: Inst | None = None
    incident: Literal["coupure", "trou", "spread", "fige", "saut"] | None = None
    seconds: int = Field(60, ge=5, le=1800)
    ticks: int = Field(4, ge=-400, le=400)
    policy: Literal["observation", "assisted", "auto"] | None = None
    signal_id: str | None = None
    trade_id: str | None = None
    comment: str | None = Field(None, max_length=2000)


class BacktestIn(M):
    plan: Literal["single", "exits", "macro", "ablation", "stress", "neighbors", "personal", "intrabar", "optimize", "walkforward", "study", "ohlcv"] = "single"
    source: str = "synthetic"
    sessions: int = Field(15, ge=5, le=250)
    exit_mode: Literal["scalping", "day", "hybrid"] | None = None
    roots: list[Inst] = Field(default_factory=lambda: list(ROOTS))
    date_from: str | None = None
    date_to: str | None = None
    config_id: int | None = None
    view: Literal["observed", "corrected"] = "observed"
    train: int = Field(60, ge=5, le=200)
    test: int = Field(20, ge=5, le=100)


class ModelIn(M):
    include_gex: bool = False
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
    since: str | None = Field(None, max_length=10)
    keep_timezone: bool = False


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
        self.preps: dict[str, dict] = {m: {"state": "vide", "progress": 0.0, "seconds": None, "cache": None, "sessions": 0} for m in MODES}
        self.lock = threading.RLock()
        self.analysis = AnalysisService(self.rt, self.common, self.meter)
        self.jobs = Jobs(self.common)
        self.fetch = MS.Fetcher(var / "cache" / "sources")
        self.fetch.contact = self.common.get("macro_contact", "")
        self.fetch.enabled = set(self.common.get("macro_options", []))
        self.importing: dict | None = None
        self.uploads = var / "tmp"
        self.uploads.mkdir(parents=True, exist_ok=True)
        self.sync = {"running": False, "report": None, "at": None, "auto_min": self.common.get("macro_auto", 0)}
        self.done: OrderedDict = OrderedDict()
        self.display: dict = {}
        self.boot = time.time()
        self.closing = False
        threading.Thread(target=self._macro_loop, daemon=True).start()
        threading.Thread(target=self._gex_loop, daemon=True).start()

    def rt(self, mode) -> Runtime:
        with self.lock:
            if mode not in self.rts:
                r = Runtime(mode, self.dbs[mode], self.common, self.meter, self.data, self.preps[mode])
                if not r.resume():
                    if mode == "replay":
                        r.load({"type": "scenario", "key": "rebond"})
                    else:
                        r.load({"type": "scenario", "key": "demo"})
                self.rts[mode] = r
            return self.rts[mode]

    def do_sync(self, only=None):
        if self.sync["running"]:
            return
        self.sync["running"] = True

        def go():
            try:
                self.sync["report"] = MS.sync(self.fetch, self.common, only=only)
                self.link_releases()
            except sqlite3.ProgrammingError:
                if not self.closing:                  # base fermée pendant l'arrêt : la synchronisation en cours est abandonnée
                    raise
            finally:
                self.sync["running"], self.sync["at"] = False, time.time()
        threading.Thread(target=go, daemon=True).start()

    def link_releases(self):
        """En lecture au présent, rattache une publication reçue à l'annonce prévue. L'heure officielle reste inconnue si la source ne la donne pas."""
        rt = self.rts.get("paper")
        if rt is None or rt.tail is None:
            return 0
        with rt.lock:
            due = [(e.event_id, e.family, e.scheduled) for e in rt.eng.macro.events.values() if e.received_at is None and e.status in ("prévu", "reporté") and e.scheduled and e.scheduled <= rt.eng.now]
        n = 0
        for eid, fam, t in due:
            d = None
            if fam in ("FOMC", "FOMC_MIN"):
                key = "fomc statement" if fam == "FOMC" else "minutes of the federal open market"
                x = next((x for x in self.common.news(200) if x["feed"] == "fed_monetary" and key in x["title"].lower() and x["published"] and abs(x["published"] - t) <= 6 * 3600 * SEC), None)
                d = {"value": None, "official_at": x["published"]} if x else None
            elif fam in RELEASE:
                sid, how, k = RELEASE[fam]
                raw = self.common.series_get(sid)
                if raw and raw[-1]["version"] == 1 and raw[-1]["received"] * SEC >= t:
                    v = MS.transform(raw, how)
                    d = {"value": round(v[-1]["value"] * k, 6), "official_at": None} if v and v[-1]["period"] == raw[-1]["period"] else None
            if d:
                rt.command("macro", event_id=eid, kind="release", data=d)
                n += 1
        return n

    def _macro_loop(self):
        """Rafraîchissement facultatif, dans un fil séparé du moteur."""
        while not self.closing:
            time.sleep(5)
            a = self.sync["auto_min"]
            if a and time.time() - (self.sync["at"] or 0) > max(5, a) * 60:
                self.do_sync()

    def _gex_loop(self):
        """Suivi des niveaux gamma hors de la boucle de décision, seulement si une chaîne est chargée et que l'horloge avance."""
        while not self.closing:
            time.sleep(1)
            self.gex_beat()

    def gex_beat(self):
        for m, ch in list(self.analysis.chains.items()):
            rt = self.rts.get(m)
            if rt and rt.playing:
                for i in list(ch):
                    try:
                        self.analysis.gex_live(rt, i)
                    except Exception:             # facultatif : une erreur ici ne doit rien interrompre
                        pass

    def close(self):
        self.closing = True
        for r in list(self.rts.values()):
            r.stop_flag = True
            with r.lock:
                r.playing = False
                r.persist(True)
            r.thread.join(2)
        self.jobs.close()
        for d in (self.common, *self.dbs.values()):   # referme proprement les fichiers : var/ peut être copié ou supprimé
            d.close()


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
        """Version, mémoire, processeur consommé, matériel et domaines contactés depuis le démarrage."""
        p = psutil.Process()
        return {"name": "MACROFLOW", "version": __version__, "pid": os.getpid(), "status": "ok", "uptime_s": round(time.time() - hub.boot), "memory_mb": round(p.memory_info().rss / 1e6), "cpu_s": round(sum(p.cpu_times()[:2]), 3), "python": platform.python_version(), "os": platform.platform(), "cpu": os.cpu_count(),
                "real_trading": False, "cost_eur": 0, "network_contacted": sorted(hub.fetch.contacted)}

    @app.get("/prep")
    def prep(mode: Mode = "demo"):
        """Avancement de la préparation à froid, lisible pendant le calcul."""
        return hub.preps[mode] | {"wanted": 25, "minimum": 10}

    @app.get("/instruments")
    def instruments(mode: Mode = "demo"):
        """Référentiel des trois contrats dans ce mode : échéance, tick, valeurs, séance, hypothèses de frais, provenance et droits."""
        rt = hub.rt(mode)
        ds = hub.data.meta(rt.src["key"]) if rt.src.get("type") == "dataset" else {}
        src = {"scenario": "Générateur MACROFLOW", "tail": "Fichier local en continu"}.get(rt.src.get("type"), ds.get("source") or "Import local")
        return rt.reference("données fictives" if rt.fictive else "déclarés par l'utilisateur" if ds.get("rights") else "non confirmés", src)

    @app.get("/scenarios")
    def scenarios():
        """Scénarios fictifs disponibles, avec leur description et les réglages qu'ils étudient."""
        return [{"key": s.key, "title": s.title, "desc": s.desc, "start": s.start, "config": s.config, "learn": s.learn} for s in SCENARIOS.values()]

    @app.get("/state")
    def state(mode: Mode = "demo"):
        """État complet d'un mode : horloge, bot, risque, trois actifs, positions, ordres, propositions."""
        return hub.rt(mode).state()

    @app.get("/conditions")
    def conditions(inst: Inst, mode: Mode = "demo"):
        """Conditions d'entrée de l'actif : valeur, seuil, résultat et date de la dernière transition."""
        rt = hub.rt(mode)
        if inst not in rt.eng.states:
            raise HTTPException(404, "Actif absent de ce jeu de données")
        return rt.conditions(inst)

    @app.get("/chart")
    def chart(inst: Inst, tf: int = 1, n: int = Query(420, ge=10, le=3000), mode: Mode = "demo"):
        """Bougies closes et calques du graphique en 1, 5, 15 ou 60 minutes."""
        if tf not in (1, 5, 15, 60):
            raise ValueError("Unité de temps : 1, 5, 15 ou 60 minutes")
        return hub.rt(mode).chart(inst, tf, n)

    @app.get("/footprint")
    def footprint(inst: Inst, n: int = Query(14, ge=1, le=60), mode: Mode = "demo"):
        """Footprint des dernières minutes closes : ventes au bid, achats à l'ask, inconnu, déséquilibres."""
        return hub.rt(mode).footprint(inst, n)

    @app.get("/signals")
    def signals(mode: Mode = "demo", limit: int = 300):
        """Signaux détectés, avec leur statut et leurs conditions."""
        rt = hub.rt(mode)
        with rt.lock:
            return [s.to_dict() | {"trigger_price": SPECS[s.inst].price(s.trigger), "stop_price": SPECS[s.inst].price(s.stop)} for s in rt.eng.signals[-limit:]]

    @app.get("/journal")
    def journal(mode: Mode = "demo", since: int = 0, limit: int = Query(600, le=5000), types: str = ""):
        """Journal du mode, filtrable par type et à partir d'un numéro."""
        rt = hub.rt(mode)
        T = set(filter(None, types.split(",")))
        with rt.lock:
            J = [j for j in rt.eng.journal[since:] if not T or j["type"] in T]
        return [{**j, "data": {k: v for k, v in j["data"].items() if k != "conditions"}, "has_conditions": "conditions" in j["data"]} for j in J[-limit:]]

    @app.get("/decisions/{n}")
    def decision(n: int, mode: Mode = "demo"):
        """Une entrée du journal avec la copie de ses conditions."""
        rt = hub.rt(mode)
        if not 0 <= n < len(rt.eng.journal):
            raise HTTPException(404, "Décision inconnue")
        return rt.eng.journal[n]

    @app.get("/decision-at")
    def decision_at(inst: Inst, t: int, mode: Mode = "demo"):
        """Dernière décision de l'actif connue à un instant."""
        L = hub.rt(mode).eng.decisions.get(inst, [])
        return next((d for d in reversed(L) if d["t"] <= t), None)

    @app.get("/trades")
    def trades(mode: Mode = "demo", all_runs: bool = False):
        """Trades clos : prix moyen, sorties partielles, frais, résultat net et en R."""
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
        """Positions simulées ouvertes, avec leur protection et leurs objectifs restants."""
        return hub.rt(mode).state()["positions"]

    @app.get("/orders")
    def orders(mode: Mode = "demo"):
        """Ordres simulés : statut, prix, quantité restante, exécutions."""
        rt = hub.rt(mode)
        with rt.lock:
            return [o.to_dict() | {"price": None if o.px is None else SPECS[o.inst].price(o.px)} for o in list(rt.eng.broker.orders.values())[-400:]]

    @app.get("/executions")
    def executions(mode: Mode = "demo"):
        """Exécutions simulées du bot : identifiant unique, ordre, trade, prix, quantité, frais."""
        return hub.rt(mode).executions()

    @app.get("/tape")
    def tape(inst: Inst, mode: Mode = "demo", n: int = Query(120, ge=1, le=1000), least: int = Query(1, ge=1)):
        """Transactions de marché reçues, avec leur agresseur. Distinctes des ordres et des exécutions du bot."""
        rt = hub.rt(mode)
        if inst not in rt.eng.states:
            raise HTTPException(404, "Actif absent de ce jeu de données")
        return rt.tape(inst, n, least)

    @app.get("/equity")
    def equity(mode: Mode = "demo"):
        """Courbe de capital du mode."""
        rt = hub.rt(mode)
        L = rt.eng.equity_curve
        return L[:: max(1, len(L) // 800)]

    # --- Configuration --------------------------------------------------------------------------
    @app.get("/configs")
    def configs():
        """Configuration active et versions enregistrées."""
        c = hub.common.config()
        return {"active": c, "list": hub.common.configs()}

    @app.get("/configs/schema")
    def cfg_schema():
        """Registre des paramètres : libellés, aide, formules, bornes. Seule source des seuils de l'interface."""
        return {"params": schema(), "families": FAMILIES, "default": default_doc(), "common": default_doc("Configuration commune", True)}

    @app.get("/configs/{i}")
    def cfg_get(i: int):
        """Une version de configuration et ses valeurs effectives par actif."""
        c = hub.common.config(i)
        return c | {"effective": {r: effective(c["doc"], r) for r in ROOTS}}

    @app.post("/configs/validate")
    def cfg_validate(b: ConfigIn):
        """Contrôle une configuration sans l'enregistrer et montre son effet sur un trade témoin."""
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
        """Enregistre une version et, par défaut, l'active au prochain cycle."""
        i = hub.common.config_add(b.doc)
        c = hub.common.config(i)
        if b.activate:
            hub.common.set("active", i)
            for m, rt in list(hub.rts.items()):
                if b.mode in (None, m) and rt.eng.version != c["version"]:
                    rt.command("config", doc=c["doc"])
        return c

    @app.post("/configs/{i}/activate")
    def cfg_activate(i: int):
        """Active une version déjà enregistrée."""
        c = hub.common.config(i)
        hub.common.set("active", i)
        for rt in list(hub.rts.values()):
            if rt.eng.version != c["version"]:
                rt.command("config", doc=c["doc"])
        return c

    @app.get("/profile")
    def profile_get():
        """Préférences d'affichage, dont le choix d'inclure le GEX."""
        return hub.common.get("ui", {"include_gex": False, "show_gex_levels": False})

    @app.post("/profile")
    def profile_set(b: dict):
        """Enregistre des préférences d'affichage."""
        p = {**hub.common.get("ui", {}), **{k: v for k, v in b.items() if isinstance(k, str) and len(json.dumps(v)) < 20000}}
        hub.common.set("ui", p)
        return p

    # --- Bot et replay --------------------------------------------------------------------------
    @app.post("/bot/{action}")
    def bot(action: Literal["start", "pause", "resume", "kill", "reconcile", "policy", "confirm", "comment", "incident"], b: BotIn):
        """Commande du bot simulé : démarrer, pause, reprise, arrêt d'urgence, contrôle, politique, confirmation, commentaire, incident."""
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
        if action == "incident":
            if not b.inst or not b.incident:
                raise ValueError("Actif et type d'incident attendus")
            kw = {"root": b.inst, "kind": b.incident, "seconds": b.seconds, "ticks": b.ticks}
        ok, msg = rt.command(action, **kw)
        if action == "comment":
            for t in rt.eng.closed:
                if t.trade_id == b.trade_id:
                    rt.db.trade_put(rt.run, t.to_dict() | {"mode_run": rt.mode})
        return {"ok": ok, "message": msg, "bot": rt.state()["bot"]}

    @app.post("/replay")
    def replay(b: ReplayIn):
        """Chargement et lecture d'une source : lecture, pause, pas à pas, vitesse, déplacement dans le temps."""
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
                if not 0 <= float(s.get("delay_s") or 0) <= 86400:
                    raise ValueError("Retard annoncé : entre 0 et 24 heures")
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
            if not rt.step(b.step or "bar", b.inst):
                return rt.state() | {"message": f"Aucun autre {'signal' if b.step == 'signal' else 'refus'} d'ici la fin. L'heure affichée n'a pas changé."}
        elif a == "seek":
            if b.t is None:
                raise ValueError("Instant manquant")
            rt.seek(b.t)
        return rt.state()

    # --- Analyse --------------------------------------------------------------------------------
    @app.post("/analyses")
    def analyses_post(b: AnalysisIn):
        """Lance « Analyser maintenant ». Aucun ordre n'est créé, modifié ou annulé."""
        rt = hub.rt(b.mode)
        if b.config_id is not None and hub.common.config(b.config_id)["version"] != rt.eng.version:
            raise ValueError("Cette configuration n'est pas active dans ce mode : activez-la avant d'analyser")
        i = hub.analysis.start(b.mode, b.instruments, b.horizons, b.include_gex)
        return {"id": i}

    @app.get("/analyses")
    def analyses_list(mode: Mode = "demo", limit: int = Query(100, le=500)):
        """Historique des analyses archivées, avec leur résultat une fois l'échéance atteinte."""
        L = hub.dbs[mode].analyses(limit)
        return [{**{k: a[k] for k in ("id", "t_ref", "created", "badge", "fictive", "config", "include_gex", "total_ms", "run")}, "rows": [{k: r.get(k) for k in ("inst", "horizon", "minutes", "status", "scores", "dominant", "undecided", "contradictory", "p0", "band", "end_time", "outcome", "probabilities", "gex_status", "gex_reason")} for r in a["rows"]]} for a in L]

    @app.get("/analyses/export")
    def analyses_export(mode: Mode = "demo", fmt: Literal["json", "csv"] = "json"):
        """Export de l'historique des analyses en JSON ou CSV."""
        L = hub.dbs[mode].analyses(5000)
        if fmt == "json":
            return Response(json.dumps(L, ensure_ascii=False), media_type="application/json", headers={"Content-Disposition": 'attachment; filename="macroflow-analyses.json"'})
        o = io.StringIO()
        w = csv.writer(o, delimiter=";")
        w.writerow("analyse;heure_reference_utc;mode;donnees_fictives;version_parametres;version_scores;actif;echeance;horizon_min;statut;hausse;baisse;range;part_hausse;part_baisse;part_range;scenario;indecis;contradictoire;p0;demi_bande;fin_utc;prob_hausse;prob_baisse;prob_range;raisons;macro_bloquante;gex_demande;gex_statut;gex_utilise;gex_motif;resultat;cloture_finale".split(";"))
        for a in L:
            for r in a["rows"]:
                s, p, q, u = r.get("scores") or {}, r.get("parts") or {}, (r.get("probabilities") or {}).get("exact", {}), r.get("outcome") or {}
                w.writerow([a["id"], iso(a["t_ref"]), a["mode"], a["fictive"], a["config"], a["score_version"], r["inst"], r["contract"], r.get("minutes", r["horizon"]), r["status"], *[s.get(k, "N/D") for k in ("hausse", "baisse", "range")], *[p.get(k, "N/D") for k in ("hausse", "baisse", "range")], r.get("dominant") or "N/D", r.get("undecided"), r.get("contradictory"), r.get("p0"),
                            (r.get("band") or {}).get("points"), iso(r["end_time"]) if r.get("end_time") else "", *[q.get(k, "N/D") for k in ("hausse", "baisse", "range")], " | ".join(r["arguments"] or r["missing"]), (r.get("macro") or {}).get("blocked"), r["gex_requested"], r["gex_status"], r["gex_used_in_model"], r["gex_reason"], u.get("class") or u.get("reason") or "en attente", u.get("close", "")])
        return PlainTextResponse("\ufeff" + o.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="macroflow-analyses.csv"'})

    @app.get("/analyses/{i}")
    def analyses_get(i: str, mode: Mode | None = None):
        """Une analyse : lignes par actif et horizon, fiches des six indicateurs, statut du GEX."""
        r = hub.analysis.get(i)
        if r is None:
            r = next((a for m in ([mode] if mode else MODES) if (a := hub.dbs[m].analysis(i))), None)
        if r is None:
            raise HTTPException(404, "Analyse inconnue")
        return r

    @app.post("/analyses/{i}/cancel")
    def analyses_cancel(i: str):
        """Annule seulement l'analyse en cours."""
        return {"ok": hub.analysis.cancel(i)}

    @app.post("/analyses/{i}/gex")
    def analyses_gex(i: str, b: GexIn):
        """Inclut ou retire le GEX d'une analyse déjà calculée, au même instant de référence."""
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
                k = (r["inst"], r.get("minutes", r["horizon"]))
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
        """Prépare les probabilités : entraînement, calibration et contrôles, hors du bouton rapide."""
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
        if b.include_gex and b.source != "synthetic" and not hub.data.gex_chains(b.source):
            raise ValueError("Aucune chaîne d'options datée n'est attachée à ce jeu : importez-la depuis l'onglet Options · GEX")
        return {"id": hub.jobs.models(base, origin, b.instruments, b.horizons, b.include_gex)}

    @app.get("/models")
    def models():
        """Modèles préparés, avec le motif de chaque refus."""
        return [{k: v for k, v in m.items() if k not in ("coef", "mean", "std", "day_scores")} for m in hub.common.models()]

    @app.get("/models/coefficients")
    def model_coef(inst: Inst, horizon: int):
        """Coefficients du modèle courant d'un actif et d'un horizon."""
        return hub.common.model(inst, horizon) or {}

    # --- Laboratoire ----------------------------------------------------------------------------
    @app.post("/backtests")
    def backtests(b: BacktestIn):
        """Lance une étude du laboratoire dans des processus séparés."""
        doc = hub.common.config(b.config_id)["doc"]
        base = R.spec(source=b.source, sessions=b.sessions, exit_mode=b.exit_mode, roots=b.roots, doc=doc, view=b.view, **{"from": b.date_from, "to": b.date_to})
        if b.plan == "ohlcv":
            if b.source == "synthetic":
                raise ValueError("La variante OHLCV s'applique à un jeu de bougies importé")
            return {"id": hub.jobs.ohlcv(b.source, doc)}
        if b.source != "synthetic" and hub.data.meta(b.source)["level"] == "C":
            raise ValueError("Jeu de bougies seules : la stratégie stricte est désactivée. Choisissez la variante OHLCV simplifiée.")
        if b.plan == "optimize":
            return {"id": hub.jobs.optimize(base)}
        if b.plan == "walkforward":
            return {"id": hub.jobs.walkforward(base, b.train, b.test)}
        if b.plan == "study":
            return {"id": hub.jobs.study(base)}
        names = {"single": "Test simple", "exits": "Comparaison des sorties", "macro": "Apport du filtre macro", "ablation": "Apport de chaque filtre", "stress": "Coûts et délais", "neighbors": "Paramètres voisins", "personal": "Seuils par actif ou communs", "intrabar": "Déclenchement intrabougie"}
        return {"id": hub.jobs.backtest(b.plan, base, names[b.plan])}

    @app.get("/lab/period")
    def lab_period(source: str = "synthetic", sessions: int = Query(12, ge=5, le=250)):
        """Séances et actifs disponibles pour une étude : bornes des sélecteurs du laboratoire."""
        if source == "synthetic":
            days, roots = R.synth_days(R.spec(sessions=sessions)), list(ROOTS)
        else:
            p = hub.data.plan(source)
            days, roots = p["days"], [r for r in ROOTS if r in p["contracts"]]
        return {"n": len(days), "from": str(days[0]) if days else None, "to": str(days[-1]) if days else None, "days": [str(d) for d in days], "roots": roots}

    @app.get("/backtests/{i}/export")
    def bt_export(i: str, fmt: Literal["json", "csv"] = "json"):
        """Étude complète en JSON, ou trades de toutes ses variantes en CSV."""
        j = hub.jobs.get(i)
        if not j:
            raise HTTPException(404, "Tâche inconnue")
        if j["status"] == "en cours":
            raise HTTPException(409, "Étude en cours : exportez-la une fois terminée")
        if fmt == "json":
            return Response(json.dumps({"application": "MACROFLOW", "version": __version__, "etude": j}, ensure_ascii=False, default=str), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="macroflow-{i}.json"'})
        o = io.StringIO()
        w = csv.writer(o, delimiter=";")
        w.writerow("variante;trade;actif;sens;strategie;gestion;ouverture_utc;cloture_utc;contrats;net_usd;frais_usd;r_net;sortie;donnees_fictives".split(";"))
        for r in j["results"] if isinstance(j["results"], list) else []:
            for t in r.get("trades", []) if isinstance(r, dict) else []:
                w.writerow([r["label"], t["trade_id"], t["inst"], "achat" if t["side"] > 0 else "vente", t["strategy"], t["mode"], iso(t["t_open"]), iso(t["t_close"]) if t["t_close"] else "", t["entry_qty"], t["net"] / 100, t["fees"] / 100, t["r_net"], t["exit_reason"], r["fictive"]])
        return PlainTextResponse("\ufeff" + o.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="macroflow-{i}.csv"'})

    @app.get("/backtests")
    def bt_list():
        """Études en cours et archivées."""
        return hub.jobs.list()

    @app.get("/backtests/{i}")
    def bt_get(i: str):
        """Avancement ou résultats d'une étude."""
        j = hub.jobs.get(i)
        if not j:
            raise HTTPException(404, "Tâche inconnue")
        return j

    @app.post("/backtests/{i}/open-test")
    def bt_open(i: str):
        """Lève le scellé du test final, une seule fois."""
        hub.jobs.open_test(i)
        return {"ok": True}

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
        """Reçoit un fichier et renvoie l'aperçu, le type reconnu et l'association proposée des colonnes. Le fichier reste sur le poste."""
        ext = Path(file.filename or "").suffix.lower()
        if ext not in (".csv", ".txt", ".parquet", ".pq", ".ics", ".zip", ".scid"):
            raise ValueError("Formats acceptés : CSV, TXT, Parquet, SCID et ICS, ou ZIP officiel de la Réserve fédérale pour une série")
        for old in hub.uploads.glob("*"):
            if time.time() - old.stat().st_mtime > (600 if old.suffix in (".valide", ".cotations", ".part") else 86400):
                old.unlink(missing_ok=True)
        tok = f"{uuid.uuid4().hex}-{re.sub(r'[^A-Za-z0-9 ._!-]', '_', Path(file.filename or '').stem)[:80]}{ext}"          # le nom d'origine peut donner le contrat
        size = 0
        with (hub.uploads / tok).open("wb") as f:
            while b := await file.read(1 << 20):
                size += len(b)
                if size > MAX_UPLOAD:
                    f.close(); (hub.uploads / tok).unlink()
                    raise ValueError("Fichier trop volumineux : 8 Go au maximum, découpez-le par période")
                f.write(b)
        if ext == ".ics":
            ev = MS.decode_ics((hub.uploads / tok).read_bytes())
            return {"token": tok, "kind": "ics", "count": len(ev), "sample": ev[:12]}
        if ext == ".zip":
            return {"token": tok, "kind": "fed", "name": file.filename}
        from ..economic_series.series import FLAT
        with (hub.uploads / tok).open("rb") as f:
            if f.read(len(FLAT)) == FLAT:
                return {"token": tok, "kind": "bea_flat", "name": file.filename}
        v = await asyncio.to_thread(FL.preview, hub.uploads / tok)
        con = (v["mapping"].get("instrument_id") or "")
        syms = {con[1:]} if con.startswith("=") else {str(r.get(con) or "").strip() for r in v["sample"]}
        near = date.today().year
        return {"token": tok, "name": file.filename, **v, "size": size, "contracts": {s: {"last_trade": str(d) if (d := expected_last_trade(s, near)) else None} for s in sorted(syms) if FL.root_of(s)}}

    def _upload(tok):
        p = hub.uploads / Path(tok).name
        if not p.exists():
            raise ValueError("Fichier expiré : sélectionnez-le de nouveau")
        return p

    @app.post("/imports")
    def imports(b: ImportIn):
        """Contrôle ligne par ligne puis enregistre le fichier dans un jeu local."""
        p = _upload(b.token)
        miss = [f for f in FL.KINDS[b.kind]["req"] if (b.mapping.get(f) or "=") == "="]
        if miss:
            raise ValueError("Colonnes à associer : " + ", ".join(miss))
        fmt = FM.recognise(p) if p.suffix.lower() not in (".parquet", ".pq") else None
        since, cols = parse_iso(b.since, NY, "depuis le") if b.since else None, None
        hub.importing = {"part": 0.0, "name": b.name}
        try:
            if BK is not None and BK.usable(p, b.kind, fmt):
                try:
                    cols = hub.uploads / f"{uuid.uuid4().hex}.valide"
                    rep = BK.run(p, b.kind, b.mapping, b.timezone, cols, since, lambda x: hub.importing.update(part=round(x, 3)))
                except BK.Correction:
                    cols = None
            if cols is None:
                cols, rep = FL.parse(p, b.kind, b.mapping, b.timezone, since=since)
        finally:
            hub.importing = None
        joined = rep.pop("joined", None)
        if not rep["valid"]:
            return JSONResponse({"ok": False, "report": rep, "error": "Aucune ligne valide"}, 422)
        z = rep.get("timezone") or {}
        if z.get("ok") is False and not b.fictive and not b.keep_timezone:       # rien n'est enregistré tant que le fuseau n'est pas confirmé
            return {"ok": False, "timezone": z}
        if b.kind == "trades":
            if b.sequence_contiguous and not rep["sequence"]["numbered"]:
                raise ValueError("Numérotation continue déclarée, mais aucun numéro de séquence n'a été lu : associez la colonne « sequence »")
            if b.sequence_contiguous and rep["sequence"]["gaps"] > 5000:
                raise ValueError(f"{rep['sequence']['gaps']} sauts de numérotation : cette source ne numérote sans doute pas chaque transaction du contrat. Importez sans cette déclaration.")
            rep["sequence"]["declared"] = b.sequence_contiguous
            if not b.sequence_contiguous:
                rep.pop("holes")
        cal = b.calendar
        if cal:
            from ..calendars.market import MarketCalendar
            MarketCalendar.from_dict(cal)
        m = hub.data.save(b.name, b.kind, cols, rep, {"source": b.source, "rights": b.rights, "signed_by_source": b.signed_by_source, "delay_s": b.delay_s, "contracts": b.contracts, "calendar": cal, "sequence_contiguous": b.sequence_contiguous, "fictive": b.fictive, "provenance": p.name[-12:]}, b.dataset)
        if joined and joined["rows"]:                # bid et ask notés avec chaque transaction : cotations du même jeu
            q = joined.pop("cols")
            m = hub.data.save(b.name, "quotes", q, {"kind": "quotes", "valid": joined["rows"], "errors": 0, "warnings": {}, "joined": True, **joined}, {}, m["id"])
            rep["joined"] = joined
        p.unlink(missing_ok=True)
        return {"ok": True, "report": {k: v for k, v in rep.items() if k != "holes"}, "dataset": m}

    @app.get("/imports/contract")
    def import_contract(symbol: str = Query(max_length=40)):
        """Actif, mois d'échéance et date de dernière négociation proposée d'un symbole saisi à la main."""
        s = symbol.strip()
        d = expected_last_trade(s, date.today().year)
        return {"symbol": s, "root": FL.root_of(s), "month": month_of(s, date.today().year), "last_trade": str(d) if d else None}

    @app.get("/imports/progress")
    def import_progress():
        """Avancement de l'import en cours, entre 0 et 1, ou null."""
        return hub.importing

    @app.get("/datasets")
    def datasets():
        """Jeux de données importés, avec leur niveau de qualité et leurs capacités par actif."""
        return hub.data.list()

    @app.get("/datasets/{d}/plan")
    def ds_plan(d: str):
        """Séances, échéances choisies et changements d'échéance d'un jeu."""
        p, m = hub.data.plan(d), hub.data.meta(d)
        rp = [w for f in m["files"].get("trades", []) for w in f["report"]["warnings"]]
        hs = [h for f in m["files"].get("trades", []) for h in f["report"].get("holes") or []] if m.get("sequence_contiguous") else []
        return {"holes": {"n": len(hs), "missing": sum(h[4] for h in hs), "days": sorted({str(ny_date(h[3])) for h in hs})}, "agreement": hub.data.check_sides(d), "macro_events": len({x[1] for x in m.get("macro_messages") or []}), "macro_note": m.get("macro_note", ""), "gex": {r: len(c.options) for r, c in hub.data.gex_chains(d).items()}, "corrected": any("corrig" in w or "annul" in w for w in rp), "contracts": {r: {str(k): v for k, v in m.items()} for r, m in p["contracts"].items()}, "block": p["block"], "expiries": p["expiries"], "rolls": p["rolls"], "days": [str(x) for x in p["days"]]}

    @app.delete("/datasets/{d}")
    def ds_del(d: str):
        """Supprime un jeu importé."""
        hub.data.meta(d)
        hub.data.remove(d)
        return {"ok": True}

    @app.get("/imports/template/{kind}")
    def template(kind: str):
        """Modèle CSV à remplir."""
        T = {"transactions": "event_time_utc,received_at_utc,venue,instrument_id,sequence,trade_id,price,quantity,aggressor_side,flags\n2026-03-17T14:30:00.120Z,2026-03-17T14:30:00.140Z,CME,MESM6,1,T1,6900.25,3,BUY,\n",
             "cotations": "event_time_utc,received_at_utc,instrument_id,sequence,best_bid,bid_size,best_ask,ask_size\n2026-03-17T14:30:00.100Z,2026-03-17T14:30:00.120Z,MESM6,1,6900.00,12,6900.25,9\n",
             "bougies": "start_utc,end_utc,instrument_id,timeframe,open,high,low,close,volume,is_final\n2026-03-17T14:30:00Z,2026-03-17T14:31:00Z,MESM6,1,6900.00,6901.25,6899.75,6901.00,640,true\n",
             "macro": "event_id;family;title;period;unit;transform;scheduled;timezone;source;country;kind;instruments;previous;previous_revised;consensus;consensus_at;label;known_at;value;official_at;received_at;conference;conference_end;precision;provider_id;provider_estimate;link\ncpi-exemple;CPI;CPI mensuel (exemple);mars 2026;%;variation mensuelle CVS;2026-04-14T08:30;America/New_York;https://www.bls.gov;US;major;MES|MNQ|MGC;0.2;0.3;0.3;2026-04-13T12:00;estimation personnelle;2026-01-05T09:00;0.4;2026-04-14T08:30:00;2026-04-14T08:30:02;;;minute;;;https://www.bls.gov/schedule/news_release/\n",
             "series": "series_id,label,theme,unit,period,value,source\nPCE_M,PCE mensuel (exemple),inflation,%,2026-02,0.3,tableau importé\n",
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
            for e in rt.eng.macro.events.values():
                if e.received_at is not None and e.displayed_at is None:
                    e.displayed_at = now
            ev = [e.as_dict() for e in rt.eng.macro.events.values()]
            stat = {r: rt._macro(r) for r in rt.eng.states}
            cfg = rt.eng.cfg["MES"] if "MES" in rt.eng.cfg else next(iter(rt.eng.cfg.values()))
            win = {e.event_id: {r: e.window(c) if r in e.instruments else None for r, c in rt.eng.cfg.items()} for e in rt.eng.macro.events.values()}
        hist = _surprises()
        for e in ev:
            f = lambda w: None if not w else {"start": w[0], "end": w[1], "note": w[2]}
            e["windows"] = {r: f(w) for r, w in win[e["event_id"]].items()}
            e["window"] = next((w for w in e["windows"].values() if w), None)
            e["standardized"] = standardized([s for t, s in hist.get(e["family"], []) if t < (e["scheduled"] or 0)], e["surprise"]) if e["surprise"] is not None else None
        pub = sorted(hub.common.calendar(), key=lambda e: e["scheduled"])
        return {"now": now, "known": rt.eng.macro_known, "filter": cfg.macro_filter, "status": stat, "events": sorted(ev, key=lambda e: e["scheduled"] or 0), "public": pub, "links": MS.LINKS}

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
    def macro_import(token: str, dataset: str | None = None):
        """Calendrier ICS ou CSV. Avec `dataset`, il devient le calendrier historique de ce jeu et de lui seul."""
        p = _upload(token)
        if p.suffix == ".ics":
            if dataset:
                raise ValueError("Un calendrier ICS ne contient ni chiffre ni heure de réception : utilisez le modèle CSV pour un jeu historique")
            return {"ok": True, "count": hub.common.calendar_put("Import ICS", MS.decode_ics(p.read_bytes())), "errors": []}
        ev, msgs, err, note = read_macro_csv(p)
        if dataset:
            if msgs:
                hub.data.set_macro(dataset, msgs, note)
            return {"ok": bool(msgs), "count": len({m[1] for m in msgs}), "errors": err, "note": note}
        return {"ok": bool(ev), "count": hub.common.calendar_put("Import CSV", ev) if ev else 0, "errors": err, "note": ""}

    @app.post("/macro/import-series")
    def macro_import_series(token: str, lines: str = "", theme: str = "import"):
        """Série au modèle CSV, tableau ou fichier complet du BEA, ZIP de la Réserve fédérale : aperçu d'abord, import des lignes choisies ensuite."""
        from ..economic_series.series import parse_series_csv, parse_columns, parse_bea, parse_bea_flat, parse_fed, FLAT, THEMES, DATES
        p = _upload(token)
        want = {int(x) for x in lines.split(",") if x.strip().isdigit()}
        show = lambda t, kind: {"ok": True, "kind": kind, "title": t["title"], "unit": t["unit"], "lines": [{"line": x["line"], "label": x["label"], "unit": x.get("unit"), "theme": x.get("theme"), "n": len(x["rows"]), "last": x["rows"][-1]} for x in t["lines"]]}
        with p.open("rb") as f:
            flat = f.read(len(FLAT)) == FLAT
        if p.suffix == ".zip" or flat:
            t, kind, src = (parse_bea_flat(p), "bea_flat", "BEA") if flat else (parse_fed(p), "fed", "Réserve fédérale")
            if not want:
                return show(t, kind)
            return {"ok": True, "kind": kind, "errors": [], "imported": {x["id"]: hub.common.series_import(x["id"], {**x, "source": f"{src}, {t['title'][:60]}"}) for x in t["lines"] if x["line"] in want}}
        cols, rows = FL.read_rows(p)
        if "series_id" in cols:
            S, err = parse_series_csv(rows)
            return {"ok": bool(S), "kind": "csv", "imported": {k: hub.common.series_import(k, v) for k, v in S.items()}, "errors": err}
        if len(cols) > 1 and cols[0].strip().lower() in DATES:
            t = parse_columns(cols, rows)
            if not want:
                return show(t, "columns")
            return {"ok": True, "kind": "columns", "errors": [], "imported": {x["id"]: hub.common.series_import(x["id"], {**x, "source": "Fichier importé"}) for x in t["lines"] if x["line"] in want}}
        t = parse_bea(p.read_text("utf-8-sig", "replace"))
        if not want:
            return show(t, "bea")
        import hashlib
        h = hashlib.sha256(t["title"].encode()).hexdigest()[:6]
        free = lambda x: (f"BEA_{h}_{x['line']}", {"label": f"{x['label']} ({t['title'][:60]})", "theme": theme if theme in THEMES else "import", "unit": t["unit"]})
        pick = [((x["id"], x) if "id" in x else free(x), x["rows"]) for x in t["lines"] if x["line"] in want]
        done = {sid: hub.common.series_import(sid, {**d, "source": "BEA, tableau importé", "rows": rows}) for (sid, d), rows in pick}
        return {"ok": bool(done), "kind": "bea", "imported": done, "errors": []}

    @app.get("/macro/releases")
    def macro_releases():
        """Publications officielles reçues."""
        return {"news": [{**x, "source": MS.feed_name(x["feed"])} for x in hub.common.news()], "sync": hub.sync}

    @app.get("/macro/series")
    def macro_series(ids: str = "", how: Literal["niveau", "mensuel", "annuel", "variation"] = "niveau"):
        """Séries économiques reçues ou importées, niveau ou variation, et séries indisponibles."""
        from ..economic_series.series import FED, BEA, applicable
        L = hub.common.series_list()
        meta = {k: {"label": v[0], "theme": v[1], "unit": v[2], "freq": v[3], "sa": v[4], "source": "BLS", "link": f"https://data.bls.gov/timeseries/{k}"} for k, v in MS.SERIES.items()}
        meta |= {k: {"label": v[0], "theme": v[1], "unit": "%", "freq": "quotidien", "sa": None, "source": "Trésor US", "link": "https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics"} for k, v in MS.TREASURY.items()}
        meta |= {k: {"label": v[0], "theme": "Fed", "unit": "%", "freq": "quotidien", "sa": None, "source": "Fed de New York", "link": "https://www.newyorkfed.org/markets/reference-rates/effr"} for k, v in MS.NYFED.items()}
        meta |= {k: {"label": v[0], "theme": "activité", "unit": "millions USD", "freq": "mensuel", "sa": v[2], "source": "Census", "link": "https://www.census.gov/retail/index.html"} for k, v in MS.CENSUS.items()}
        have = {x["id"] for x in L}
        meta |= {k: {"label": v, "theme": "autres banques centrales", "unit": "%", "freq": "quotidien", "sa": None, "source": "BCE", "link": "https://data.ecb.europa.eu/data/datasets/FM/FM.D.U2.EUR.4F.KR.DFR.LEV"} for k, v in MS.ECB.items() if k in have or "ecb_rates" in hub.fetch.enabled}
        meta |= hub.common.series_meta()
        for k, (_, _, _, freq, sa, page) in FED.items():
            if "FED_" + k in meta:
                meta["FED_" + k] |= {"freq": freq, "sa": sa, "link": f"https://www.federalreserve.gov/releases/{page}/"}
        for k, v in BEA.items():
            if "BEA_" + k in meta:
                meta["BEA_" + k] |= {"freq": v[3], "sa": True, "link": "https://apps.bea.gov/iTable/?reqid=19&step=4&isuri=1&nipa_table_list=1&categories=flatfiles"}
        stale = {k: x["stale"] for k, x in zip([y["id"] for y in hub.fetch.status()], hub.fetch.status())}
        old = {"BLS": stale["bls_api"], "Trésor US": stale["ust_nominal"], "Fed de New York": stale["nyfed_effr"], "BCE": stale["ecb_rates"], "Census": stale["census_retail"]}
        out, applied = {}, {}
        for i in filter(None, ids.split(",")):
            if i in ("SPREAD_10_2", "BREAKEVEN_10"):
                out[i] = MS.curve_metrics(hub.common)["spread_10_2_bp" if i == "SPREAD_10_2" else "breakeven_10"]
            else:
                rows = hub.common.series_get(i)
                h, pts = applicable(rows, (meta.get(i) or {}).get("unit") or "", how)
                out[i], applied[i] = MS.transform(rows, h, pts), {"how": h, "points": pts}
        return {"available": [{**x, **meta.get(x["id"], {"theme": "import", "unit": "", "freq": "", "sa": None}), "stale": old.get(x["source"], False)} for x in L], "derived": [{"id": "SPREAD_10_2", "label": "Écart 10 ans moins 2 ans", "unit": "points de base", "theme": "taux nominaux"}, {"id": "BREAKEVEN_10", "label": "Compensation d'inflation 10 ans (approchée)", "unit": "%", "theme": "taux réels"}],
                "expected": [{"id": k, **v} for k, v in meta.items() if k not in {x["id"] for x in L}], "unavailable": [dict(zip(("label", "theme", "how", "link"), u)) for u in MS.UNAVAILABLE if u[4] not in have], "data": out, "applied": applied,
                "notice": MS.NYFED_NOTICE if have & set(MS.NYFED) else None}

    @app.post("/macro/sync")
    def macro_sync(auto_min: int | None = None, run: bool = True):
        """Synchronise les sources gratuites et règle le rafraîchissement automatique."""
        if auto_min is not None:
            hub.sync["auto_min"] = max(0, min(1440, auto_min))
            hub.common.set("macro_auto", hub.sync["auto_min"])
        if run:
            hub.do_sync()
        return hub.sync

    @app.get("/macro/sync")
    def macro_sync_state():
        """État de la dernière synchronisation."""
        return hub.sync

    @app.post("/macro/contact")
    def macro_contact(b: ContactIn):
        """Contact facultatif, conservé sur ce poste et transmis au seul BLS, dont le site refuse les programmes anonymes."""
        hub.common.set("macro_contact", hub.fetch.set_contact(b.contact))
        return {"contact": hub.fetch.contact}

    @app.post("/macro/sources/{sid}/enable")
    def macro_enable(sid: str, on: bool = True):
        """Active ou désactive une source en option (BCE, Banque d'Angleterre, Banque du Japon). Désactivée, elle n'est plus jamais contactée ; les données reçues restent."""
        if not MS.BY_ID[sid].get("optional"):
            raise HTTPException(422, "Cette source n'est pas une option")
        hub.fetch.enabled = hub.fetch.enabled | {sid} if on else hub.fetch.enabled - {sid}
        hub.common.set("macro_options", sorted(hub.fetch.enabled))
        return {"enabled": sorted(hub.fetch.enabled)}

    @app.post("/macro/sources/{sid}/reset")
    def macro_reset(sid: str):
        """Réactive une source arrêtée après vérification de ses conditions."""
        MS.BY_ID[sid]
        hub.fetch.reset(sid)
        return {"ok": True}

    @app.get("/macro/events/{eid}/reaction")
    def macro_reaction(eid: str, mode: Mode = "demo", anchor: Literal["official", "received"] = "official"):
        """Réaction des trois actifs autour d'une annonce, depuis l'heure officielle ou la réception."""
        rt = hub.rt(mode)
        with rt.lock:
            e = rt.eng.macro.events.get(eid)
            if not e:
                raise HTTPException(404, "Événement inconnu")
            t0 = e.official_at if anchor == "official" else e.received_at
            near = [x.title for x in rt.eng.macro.events.values() if x is not e and x.scheduled and e.scheduled and abs(x.scheduled - e.scheduled) <= 60 * MIN and x.status != "annulé"]
            res = {i: reaction(st, t0, rt.eng.now) for i, st in rt.eng.states.items()}
        return {"event": e.as_dict(), "anchor": anchor, "t0": t0, "insts": res, "concurrent": near, "note": "Observation descriptive. Simultanéité ne vaut pas causalité.", "hypothesis": _hypothesis(e)}

    def _hypothesis(e):
        """Explication possible, étiquetée comme hypothèse et sans effet sur le moteur."""
        s = e.surprise()
        if s is None or s == 0:
            return None
        t = {"CPI": ("une inflation plus forte que prévu peut faire craindre des taux plus élevés", "une inflation plus faible que prévu peut éloigner la crainte de taux plus élevés"), "NFP": ("un emploi plus fort peut signaler une activité solide, ou des taux plus élevés", "un emploi plus faible peut signaler un ralentissement, ou des taux plus bas"),
             "RETAIL": ("une consommation plus forte peut soutenir les bénéfices, ou les taux", "une consommation plus faible peut peser sur les bénéfices, ou sur les taux")}.get(e.family)
        return None if t is None else f"Hypothèse non testée : {t[0] if s > 0 else t[1]}. D'autres causes ont pu jouer au même moment."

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

    @app.get("/macro/morning")
    def macro_morning():
        """Résumé du matin à la demande : annonces publiques du jour, créneaux de suspension, dernières valeurs, révisions, manques. Données réelles seulement."""
        from ..macro_calendar.morning import morning
        doc = hub.common.config()["doc"]
        return morning(hub.common, {r: effective(doc, r) for r in ROOTS}, int(time.time() * 1e6))

    # --- Sources et latence ---------------------------------------------------------------------
    @app.get("/feeds/status")
    def feeds():
        """Provenance, fraîcheur, droits et quotas de chaque flux."""
        rows = []
        for m, rt in list(hub.rts.items()):
            for i, st in rt.eng.states.items():
                rows.append({"mode": m, "inst": i, "contract": st.contract_id, "provider": "Générateur MACROFLOW" if rt.src.get("type") == "scenario" else "Import local" if rt.src.get("type") == "dataset" else "Fichier local en continu", "status": "DÉMO" if rt.fictive else "HISTORIQUE" if rt.src.get("type") == "dataset" else "DIFFÉRÉ" if rt.src.get("delay_s") else "NON VÉRIFIÉ",
                             "depth": "transactions signées + meilleures cotations" if st.signed else "bougies OHLCV", "feed": st.status, "last": max(x for x in (st.last_recv, st.q_recv, 0) if x is not None) or None, "now": rt.eng.now, "queue": 0 if rt.tail else None, "delay": 0 if rt.fictive else rt.src.get("delay_s"), "issues": st.issues,
                             "message": ("réception confirmée" if st.last_recv else "connecté sans message vérifié") + {"calme": ", actif calme", "muet": ", silence de tous les actifs"}.get(rt.eng.quiet(i) if st.last_recv else None, ""), "authorization": "données fictives" if rt.fictive else "droits déclarés" if rt.src.get("type") == "dataset" and hub.data.meta(rt.src["key"]).get("rights") else "non confirmée",
                             "catchup": "sans objet" if not rt.tail else "à jour" if rt.tail.backlog == 0 else f"{rt.tail.backlog} octets à lire", "lost": st.issues.get("trou de séquence", 0) + st.issues.get("séquence hors ordre", 0)})
        return {"market": rows, "imports": _imports(), "macro": hub.fetch.status(), "contact": hub.fetch.contact, "sync": hub.sync, "allowed_domains": sorted(MS.ALLOWED), "contacted": sorted(hub.fetch.contacted), "datasets": hub.data.list(),
                "real_time": "Aucune source gratuite, officielle et autorisée de transactions CME ou COMEX en temps réel n'a été identifiée. Aucune n'est donc activée."}

    def _imports():
        """Ce que l'utilisateur a importé : jeux de marché, séries, calendriers. Jamais présenté comme un flux."""
        meta, G = hub.common.series_meta(), {}
        for x in hub.common.series_list():
            if x["id"] in meta:
                g = G.setdefault(("Série économique", meta[x["id"]]["source"]), [0, 0, ""])
                g[0] += 1; g[1] = max(g[1], x["received"]); g[2] = max(g[2], x["last"])
        for e in hub.common.calendar():
            if e["source"] != "BLS":
                g = G.setdefault(("Calendrier", e["source"]), [0, 0, ""])
                g[0] += 1; g[1] = max(g[1], e["received"]); g[2] = max(g[2], iso(e["scheduled"])[:10])
        out = [{"what": k, "source": s, "status": "IMPORT", "detail": f"{n} {'série' if k[0] == 'S' else 'événement'}{'s' if n > 1 else ''}, dernière date {last}", "received": at_} for (k, s), (n, at_, last) in G.items()]
        return out + [{"what": "Données de marché", "source": f"{d['name']} · {d.get('source') or 'source non précisée'}", "status": "DÉMO" if d.get("fictive") else "HISTORIQUE", "detail": f"niveau {d['level']}, droits {'déclarés' if d.get('rights') else 'non confirmés'}", "received": d.get("created")} for d in hub.data.list()]

    @app.get("/latency")
    def latency():
        """Mesures de latence locales sur 60 secondes et 15 minutes, par actif."""
        d = hub.meter.drift_ms()
        return {"w60": hub.meter.view(60), "w900": hub.meter.view(900), "display": hub.display, "clock": {"drift_ms": d, "stable": abs(d) < 1000}, "hardware": {"cpu": os.cpu_count(), "machine": platform.machine(), "system": platform.system(), "python": platform.python_version()}, "version": __version__,
                "macro": [{"id": x["id"], "name": x["name"], "http_ms": x["http_ms"], "last_ok": x["last_ok"]} for x in hub.fetch.status()], "note": "Durées locales mesurées sur données fictives ou fichiers locaux. Elles ne disent rien de la vitesse d'un marché réel."}

    @app.post("/feeds/test")
    def feed_test(sid: str):
        """Vérifie une source publique choisie, dans les limites de son quota."""
        t = time.perf_counter()
        try:
            n = MS.probe(hub.fetch, sid)
            return {"ok": n > 0, "message": f"Réception confirmée : {n} élément(s) décodé(s)", "ms": round(1000 * (time.perf_counter() - t))}
        except MS.SourceError as e:
            return {"ok": False, "message": str(e), "ms": round(1000 * (time.perf_counter() - t))}

    @app.post("/feeds/reconnect")
    def feed_reconnect(mode: Mode = "paper"):
        """Reprend la lecture d'un fichier continu au dernier point de contrôle."""
        rt = hub.rt(mode)
        with rt.lock:
            if rt.tail is None:
                return {"ok": True, "message": "Source locale lue depuis le disque : rien à reconnecter"}
            for i, st in rt.eng.states.items():
                if st.status != "ok":
                    rt.eng._control(i, st, "resync")
            rt.alerts += 1
            rt.rev += 1
        return {"ok": True, "message": "Lecture reprise au dernier point de contrôle"}

    # --- GEX ------------------------------------------------------------------------------------
    @app.get("/gex")
    def gex(inst: Inst, mode: Mode = "demo"):
        """Exposition gamma de l'actif : par strike, par échéance, murs, Gamma Flip, âge des entrées."""
        rt = hub.rt(mode)
        if inst not in rt.eng.states:
            raise HTTPException(404, "Actif absent de ce jeu de données")
        ch, snap, cfg, now = hub.analysis.gex_live(rt, inst)
        st, why = G.assess(ch, now, cfg, snap, False, "aucun modèle enrichi validé")
        return {"inst": inst, "now": now, "status": st, "reason": why, "snapshot": snap, "chain": None if ch is None else {k: getattr(ch, k) for k in ("chain_id", "source", "source_contract", "published", "received_at", "fictive", "matched", "match_note", "oi_universe", "delayed")} | {"n": len(ch.options)},
                "history": hub.analysis.gex_history(rt, inst), "categories": G.CATS, "refresh": {"strikes": cfg.gex_strike_s, "levels": cfg.gex_level_s}, "convention": "USD d'équivalent notionnel de couverture pour 1 % du sous-jacent"}

    @app.post("/gex/demo")
    def gex_demo(mode: Mode = "demo"):
        """Charge une chaîne d'options fictive pour les trois actifs."""
        rt = hub.rt(mode)
        if not rt.fictive:
            raise ValueError("Une chaîne fictive ne s'attache qu'à des données fictives")
        with rt.lock:
            for i, st in rt.eng.states.items():
                hub.analysis.chains.setdefault(mode, {})[i] = G.demo_chain(i, st.last * st.spec.tick, rt.eng.now, rt.day)
        return {"ok": True, "message": "Chaînes GEX FICTIVES chargées pour les trois actifs"}

    @app.delete("/gex")
    def gex_clear(mode: Mode = "demo", inst: Inst | None = None):
        """Retire les chaînes chargées."""
        c = hub.analysis.chains.get(mode, {})
        c.pop(inst, None) if inst else c.clear()
        return {"ok": True}

    @app.post("/gex/sandbox")
    def gex_sandbox(b: SandboxIn):
        """Net et Gamma Flip sous une hypothèse saisie à la main. Rien n'est enregistré."""
        rt = hub.rt(b.mode)
        ch, _, cfg, now = hub.analysis.gex_live(rt, b.inst) if b.inst in rt.eng.states else (None, None, None, None)
        if ch is None:
            raise ValueError("Aucune chaîne d'options pour cet actif : chargez l'exemple fictif ou importez un fichier")
        st = rt.eng.states[b.inst]
        px = st.last * st.spec.tick if st.last is not None and ch.fictive == rt.fictive and ch.matched else ch.underlying
        return G.sandbox(ch, now, px, cfg.gex_flip_range, st.spec.tick, b.call_share, b.put_share)

    @app.post("/gex/import")
    def gex_import(token: str, inst: Inst, mode: Mode = "replay", source: str = "Import local", matched: bool = False, fictive: bool = False, oi_universe: float | None = None, delayed: bool = False, dataset: str | None = None):
        """Importe une chaîne d'options, avec diagnostic ligne par ligne."""
        ch, rep = parse_chain(_upload(token), inst, source, matched, fictive, oi_universe, delayed)
        if ch.options:
            hub.analysis.chains.setdefault(mode, {})[inst] = ch
            if dataset:                                  # relevés datés, pour l'étude comparative des deux modèles
                rep["attached"] = hub.data.save_gex(dataset, inst, ch)
        return {"ok": bool(ch.options), "report": rep}

    # --- Exports --------------------------------------------------------------------------------
    @app.get("/exports/{kind}")
    def exports(kind: Literal["journal", "trades", "executions", "config", "decisions"], mode: Mode = "demo", fmt: Literal["json", "csv"] = "json"):
        """Export du journal, des trades, des décisions ou de la configuration."""
        rt = hub.rt(mode)
        head = {"application": "MACROFLOW", "version": __version__, "mode": mode, "donnees_fictives": rt.fictive, "source": rt.badge()["text"], "run": rt.run, "configuration": rt.eng.version, "exporte_le": datetime.now().astimezone().isoformat(timespec="seconds")}
        with rt.lock:
            data = hub.common.config()["doc"] if kind == "config" else trades(mode) if kind == "trades" else rt.executions() if kind == "executions" else rt.eng.decisions if kind == "decisions" else list(rt.eng.journal)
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
        elif kind == "executions":
            w.writerow("execution;ordre;trade;heure_utc;actif;role;sens;prix;quantite;frais_usd;donnees_fictives".split(";"))
            for x in data:
                w.writerow([x["exec_id"], x["order_id"], x["trade_id"], E(x["t"]), x["inst"], x["role"], "achat" if x["side"] > 0 else "vente", x["price"], x["qty"], x["fee"] / 100, x["fictive"]])
        else:
            w.writerow(["n", "heure_utc", "type", "actif", "message", "donnees"])
            for j in data:
                w.writerow([j["n"], E(j["t"]), j["type"], j["inst"] or "", j["msg"], json.dumps({k: v for k, v in j["data"].items() if k != "conditions"}, ensure_ascii=False, default=str)])
        return PlainTextResponse("\ufeff" + o.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})

    def _safe(s):
        """Un commentaire ne doit pas devenir une formule de tableur."""
        return "'" + s if s[:1] in "=+-@" else s

    # --- Flux d'affichage -----------------------------------------------------------------------
    KEYS = {**dict.fromkeys(("bot", "equity", "day_pnl", "realized", "risk", "positions", "orders", "proposals", "closed_n", "journal_n", "config"), "risk"), "macro_known": "macro", **dict.fromkeys(("prep", "error", "incomplete"), "health")}
    TYPES = {"MACRO": "macro", "ALERTE": "macro", "FLUX": "health"}
    CHANNELS = ("market", "macro", "risk", "health")

    def _slim(j):
        return {**j, "data": {k: v for k, v in j["data"].items() if k != "conditions"}, "has_conditions": "conditions" in j["data"]}

    def _split(last, s, J):
        """Différences réparties sur quatre canaux : un client peut n'en suivre qu'une partie."""
        out = {c: {"d": {}, "journal": []} for c in CHANNELS}
        for k, v in s.items():
            if k != "insts" and last.get(k) != v:
                out[KEYS.get(k, "market")]["d"][k] = v
        for i, v in s["insts"].items():
            o = last["insts"].get(i, {})
            for k, x in v.items():
                if o.get(k) != x:
                    out["macro" if k == "macro" else "market"]["d"].setdefault("insts", {}).setdefault(i, {})[k] = x
        for j in J:
            out[TYPES.get(j["type"], "risk")]["journal"].append(j)
        return {c: x for c, x in out.items() if x["d"] or x["journal"]}

    def _local(ws):
        o = ws.headers.get("origin")
        return not (o and urlparse(o).hostname not in OK) and (ws.headers.get("host") or "").rsplit(":", 1)[0].strip("[]") in OK

    @app.websocket("/stream")
    async def stream(ws: WebSocket):
        if not _local(ws):
            await ws.close(4403); return
        await ws.accept()
        opt = {"mode": ws.query_params.get("mode", "demo"), "ms": 50, "full": False}
        want = [c for c in ws.query_params.get("channels", ",".join(CHANNELS)).split(",") if c in CHANNELS]
        if opt["mode"] not in MODES or not want:
            await ws.close(4404); return
        cid, seq = uuid.uuid4().hex[:6], 0

        async def reader():
            while True:
                m = await ws.receive_json()
                k = m.get("type")
                if k == "ping":
                    await ws.send_json({"ch": "pong", "c0": m.get("c0"), "s1": time.time() * 1000})
                elif k == "rate":
                    opt["ms"] = max(20, min(1000, int(m.get("ms", 50))))
                elif k == "resync":
                    opt["full"] = True
                elif k == "lat":                        # mesures du navigateur, décalage d'horloge estimé et son incertitude
                    hub.display[cid] = {q: m.get(q) for q in ("rtt_ms", "offset_ms", "uncertainty_ms", "at")}
                    for key, name in (("received", "serveur_reception_ms"), ("samples", "serveur_affichage_estime_ms")):
                        for v in (m.get(key) or [])[:200]:
                            hub.meter.add(name, float(v))
        rd = asyncio.create_task(reader())
        last, jn, rev, al = {}, 0, -1, -1

        async def send(ch, d, J, reset):
            nonlocal seq
            seq += 1
            b = time.perf_counter()
            await ws.send_text(json.dumps({"ch": ch, "seq": seq, "ts": time.time() * 1000, "d": d, "journal": J, "journal_reset": reset}, separators=(",", ":"), ensure_ascii=False))
            hub.meter.add("envoi_ms", (time.perf_counter() - b) * 1000)
        try:
            rt = await asyncio.to_thread(hub.rt, opt["mode"])
            while not rd.done():
                t0 = time.perf_counter()
                if rt.rev != rev or opt["full"]:
                    rev, al = rt.rev, rt.alerts
                    s = await asyncio.to_thread(rt.state)
                    hub.meter.add("photographie_ms", (time.perf_counter() - t0) * 1000)
                    n = s["journal_n"]
                    # premier envoi, demande explicite, nouvelle source ou client trop en retard : reprise par instantané
                    if not last or opt["full"] or s["run"] != last["run"] or n < jn or n - jn > 400:
                        opt["full"] = False
                        J = [_slim(j) for j in rt.eng.journal[max(0, n - 200):n]]
                        await send("snapshot", s, J, True)
                    else:
                        for ch, x in _split(last, s, [_slim(j) for j in rt.eng.journal[jn:n]]).items():
                            if ch in want:
                                await send(ch, x["d"], x["journal"], False)
                    last, jn = s, n
                end = t0 + opt["ms"] / 1000
                while rt.alerts == al and (w := end - time.perf_counter()) > 0:      # une alerte critique n'attend pas la cadence visuelle
                    await asyncio.sleep(min(.015, w))
                await asyncio.sleep(.002)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            rd.cancel()
            hub.display.pop(cid, None)

    @app.websocket("/stream/analysis")
    async def stream_analysis(ws: WebSocket):
        """Progression d'une analyse, sur un canal distinct du marché."""
        if not _local(ws):
            await ws.close(4403); return
        await ws.accept()
        i, last = ws.query_params.get("id", ""), None
        try:
            while True:
                r = hub.analysis.get(i)
                if r is None:
                    await ws.send_json({"error": "Analyse inconnue"}); break
                g = [x["gex_status"] for x in r["rows"]]
                k = (r["stage"], r["status"], len(r["rows"]), tuple(g))
                if k != last:
                    last = k
                    await ws.send_text(json.dumps(r, separators=(",", ":"), ensure_ascii=False))
                if r["status"] != "en cours" and (not r["include_gex"] or r["status"] == "annulée" or "en attente" not in g):
                    break
                await asyncio.sleep(.01)
            await ws.close()
        except (WebSocketDisconnect, RuntimeError):
            pass

    @app.post("/shutdown")
    def shutdown():
        """Arrêt propre demandé depuis ce poste : l'état est enregistré avant la fermeture."""
        s = getattr(app.state, "server", None)
        if s is None:
            raise ValueError("Arrêt à distance indisponible : fermez la fenêtre du serveur")
        s.should_exit = True
        return {"ok": True}

    @app.get("/channels")
    def channels():
        """Canaux WebSocket disponibles."""
        return {"/stream": {"parametres": {"mode": list(MODES), "channels": list(CHANNELS)}, "messages": {"snapshot": "état complet", "market": "prix, indicateurs, horloge", "macro": "calendrier et alertes", "risk": "bot, positions, ordres, limites", "health": "préparation et incidents", "pong": "échange d'horloge"}}, "/stream/analysis": {"parametres": {"id": "identifiant d'analyse"}}}

    if DIST.exists():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            f = (DIST / path).resolve()
            return FileResponse(f if path and f.is_file() and DIST.resolve() in f.parents else DIST / "index.html")
    return app


def read_macro_csv(p: Path):
    """(événements pour le calendrier public, messages datés pour un jeu historique, erreurs, note)."""
    _, rows = FL.read_rows(p)
    ev, msgs, err, late, guess = [], [], [], 0, 0
    for n, r in enumerate(rows, 2):
        try:
            z = zone(r.get("timezone") or "America/New_York")
            f = lambda k: number(r[k], k) if r.get(k) not in (None, "") else None
            g = lambda k: parse_iso(str(r[k]), z, k) if r.get(k) not in (None, "") else None
            eid, title = str(r["event_id"]).strip()[:120], str(r["title"]).strip()[:200]
            if not eid or not title:
                raise ValueError("event_id et title obligatoires")
            raw, prec = str(r.get("scheduled") or "").strip(), (r.get("precision") or "").strip().lower()
            if not raw:
                raise ValueError("heure programmée manquante")
            prec = prec or ("jour" if len(raw) <= 10 else "minute")
            if prec not in ("minute", "approximatif", "jour"):
                raise ValueError(f"precision « {prec} » inconnue : minute, approximatif ou jour")
            t = parse_iso(raw[:10], NY, "scheduled") if prec == "jour" else g("scheduled")
            fam = (r.get("family") or MS.classify(title)[0]).strip()
            k = (r.get("kind") or MS.classify(title)[1]).strip()
            if k not in ("major", "fomc", "high", "low"):
                raise ValueError(f"importance « {k} » inconnue : major, fomc, high ou low")
            ins = [x for x in (r.get("instruments") or "").upper().split("|") if x] or list(ROOTS)
            if set(ins) - set(ROOTS):
                raise ValueError("instruments : MES, MNQ ou MGC séparés par |")
            c, ca, v = f("consensus"), g("consensus_at"), f("value")
            if c is not None and ca is None:
                raise ValueError("consensus_at obligatoire : une prévision sans date ne prouve rien")
            lab = (r.get("label") or "estimation personnelle").strip()
            base = {"family": fam, "title": title, "kind": k, "unit": r.get("unit") or "", "period": r.get("period") or "", "transform": r.get("transform") or "", "scheduled": t, "source": r.get("source") or "Import local", "country": (r.get("country") or "US").strip()[:20], "instruments": ins, "prev_initial": f("previous")}
            conf = g("conference_end")
            if (r.get("conference") or "").strip().lower() in ("1", "oui", "true") or conf:
                base["conference"] = True
            link = (r.get("link") or base["source"]).strip()
            base |= {"precision": prec, "tz": z.key, "provider_id": (r.get("provider_id") or "").strip()[:120], "link": link if link.startswith("https://") else "", **({"provider_estimate": f("provider_estimate")} if r.get("provider_estimate") else {})}
            e = {**base, "uid": eid}
            if c is not None:
                e.update(consensus=c, consensus_at=ca, consensus_label=lab)
            ev.append(e)
            kn = g("known_at")
            guess += kn is None
            msgs.append([kn or t - 24 * 60 * MIN, eid, "schedule", base])
            if c is not None:
                msgs.append([ca, eid, "consensus", {"value": c, "label": lab}])
            rc, of = g("received_at"), g("official_at")
            if v is not None and rc is not None:
                msgs.append([rc, eid, "release", {"value": v, "prev_revised": f("previous_revised"), "official_at": of}])
            else:
                late += 1
            if conf:
                msgs.append([conf, eid, "conference_end", {}])
        except Exception as ex:
            err.append({"line": n, "message": f"colonne absente : {ex}" if isinstance(ex, KeyError) else str(ex) or type(ex).__name__})
    note = " ".join(x for x in (f"{late} annonce(s) sans heure de réception : seul le filtre « calendrier seul » est interprétable." if late else "", f"{guess} annonce(s) sans date de programmation : connue 24 h avant par hypothèse." if guess else "") if x)
    return ev, msgs, err, note


def parse_chain(p: Path, inst, source, matched, fictive, universe, delayed=False):
    """Import d'une chaîne d'options, diagnostic ligne par ligne."""
    _, rows = FL.read_rows(p)
    now = int(time.time() * SEC)
    opts, err, src, und, uat = [], [], "", None, None
    for n, r in enumerate(rows, 2):
        try:
            z = zone(r.get("timezone") or "America/New_York")
            f = lambda k: number(r[k], k) if r.get(k) not in (None, "") else None
            t = lambda k: (parse_iso(str(r[k]), z, k) if r.get(k) not in (None, "") else None)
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
    ch = G.Chain("IMP-" + uuid.uuid4().hex[:6], inst, src, opts, und, uat, min([x for o in opts for x in (o.oi_at, o.vol_at) if x] or [now]), source, max((o.oi_date for o in opts), default=""), fictive, ok, "" if ok else f"contrat source {src or 'inconnu'} : référence distincte, strikes non transposés", universe, delayed)
    return ch, {"rows": len(opts) + len(err), "valid": len(opts), "errors": len(err), "error_lines": err[:200], "source_contract": src, "matched": ok}
