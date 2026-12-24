"""Exécution d'un mode (démo, replay, simulation) : horloge, commandes, reprise déterministe et photographies d'écran.

Le fil de décision ne fait ni HTTP, ni base analytique, ni appel macro distant. L'interface peut être fermée.
"""
from __future__ import annotations
import threading, time, uuid
from bisect import bisect_left, bisect_right
from itertools import islice
from dataclasses import replace
from datetime import date
from ..config import effective, digest, BY_KEY
from ..instruments import ROOTS, SPECS, demo_contract
from ..timeutil import MIN, SEC, at, hm, ny_date
from ..engine.core import Engine, GRACE
from ..engine import factory as F
from ..macro_calendar.model import MacroBook
from ..adapters.scenarios import SCENARIOS, INCIDENTS, macro_demo, inject
from ..adapters.synthetic import DEMO_DAY
from ..analysis.scoring import outcome
from ..analysis.scanner import span
from ..indicators import core as I
from ..market_data.state import whole
from ..portfolio.trade import split_lots
from ..config import Eff

RECV = lambda e: e[0]
MODES = {"demo": "Démo", "replay": "Replay", "paper": "Simulation continue"}


class Runtime:
    def __init__(self, mode, db, common, meter, datasets, prep=None):
        self.mode, self.db, self.common, self.meter, self.datasets = mode, db, common, meter, datasets
        self.lock = threading.RLock()
        self.wake = threading.Event()
        self.playing, self.speed = False, 1.0
        self.cmds: list = []
        self.saved_n = self.saved_closed = 0
        self.eng = None
        self.ev: list = []
        self.i = 0
        self.src: dict = {}
        self.pending_outcomes: list = []
        self.rev = 0
        self.stop_flag = False
        self.tail = None
        self.error = None
        self.prep = prep if prep is not None else {}
        self.prep.update(state="vide", progress=0.0, seconds=None, cache=None, sessions=0)
        self.alerts = 0                          # incrémenté à chaque changement critique : réveille l'affichage
        self.prev_label = None
        self._behind = None
        self.thread = threading.Thread(target=self._loop, name=f"moteur-{mode}", daemon=True)
        self.thread.start()

    # --- source ---------------------------------------------------------------------------------
    def load(self, src: dict, resume: dict | None = None):
        """src : {type: scenario|dataset|tail, key, day, seed}. Un changement de source ouvre une nouvelle séquence."""
        doc = resume["doc"] if resume else self.common.config()["doc"]
        t0 = time.perf_counter()
        self.prep.update(state="préparation", progress=0.0, seconds=None, cache=F.warm_status(doc) if src["type"] == "scenario" else "lecture du jeu importé")
        if src["type"] == "scenario":            # long calcul hors verrou : l'écran courant reste servi
            F.warm_states(doc, progress=lambda p: self.prep.__setitem__("progress", round(p, 3)))
        with self.lock:
            self.playing = False
            if self.src:
                self.prev_label = self.badge()["text"]
            self.src = dict(src)
            self.run = resume["run"] if resume else f"{self.mode}-{src.get('key')}-{uuid.uuid4().hex[:6]}"
            self.doc = doc
            self.cmds = []
            self.tail, self.error = None, None
            self._fresh()
            if self.tail:
                self._catch_up(resume)
                if not resume:
                    self.eng.advance(max(self.eng.now, self._start_time()))
            else:
                self._run_to(resume["now"] if resume else self._start_time(), resume["cmds"] if resume else [])
            self.speed = 1.0
            self.saved_n = self.saved_closed = 0
            self.pending_outcomes = [a for a in self.db.analyses(100) if a["run"] == self.run and any(r["outcome"] is None and r["band"] for r in a["rows"])]
            self.prep.update(state="prêt", progress=1.0, seconds=round(time.perf_counter() - t0, 2), sessions=max((len(x.sessions) for x in self.eng.states.values()), default=0))
            self.persist(True)
            self.rev += 1
            self.alerts += 1

    def _start_time(self):
        s = self.src
        if s["type"] == "scenario":
            return at(DEMO_DAY, SCENARIOS[s["key"]].start) + GRACE + 1
        if s["type"] == "dataset":
            w = [x for x in (self.eng.calendar.window(self.day, self.eng.cfg[r]) for r in self.eng.states) if x]
            return min(x.start for x in w)
        return int(time.time() * SEC) - self.delay

    # --- préparation des états ------------------------------------------------------------------
    def _dataset(self, key, day=None):
        """Contrats actifs, calendrier et séances antérieures d'un jeu importé."""
        ds, pl = self.datasets, self.datasets.plan(key)
        cal, _ = ds.calendar(key)
        if not pl["days"]:
            raise ValueError("Aucune séance exploitable dans ce jeu")
        d = date.fromisoformat(day) if day else pl["days"][-1]
        return ds.meta(key), pl, cal, d

    def _warm(self, doc):
        s = self.src
        if s["type"] == "scenario" or s["type"] == "tail" and s.get("fictive"):
            return F.warm_states(doc)
        from ..backtest.runner import warm_from_dataset
        key, view = (s["key"], s.get("view", "observed")) if s["type"] == "dataset" else (s.get("reference"), "observed")
        if not key:                              # fichier continu sans séances de référence : aucun préchauffage inventé
            z = F.InstrumentState
            return {r: z(SPECS[r], effective(doc, r), s.get("contracts", {}).get(r, r)) for r in ROOTS}
        meta, pl, cal, day = self._dataset(key, s.get("day"))
        if s["type"] == "tail":
            act, past = {r: m[max(m)] for r, m in pl["contracts"].items()}, pl["days"][-30:]
        else:
            act, past = {r: m[day] for r, m in pl["contracts"].items() if day in m}, [d for d in pl["days"] if d < day][-30:]
        if not act:
            raise ValueError("Aucun contrat exploitable ce jour-là")
        return {r: warm_from_dataset(self.datasets, key, r, act[r], past, doc, cal, view) for r in ROOTS if r in act}

    def _rebuild(self, doc, t):
        """Agrégats de marché recalculés avec d'autres réglages, depuis les mêmes événements reçus avant t."""
        st = self._warm(doc)
        for r, x in st.items():
            x.log_ticks, x.event_time = True, self.eng.states[r].event_time
        e = Engine(doc, st, self.eng.calendar, trading=False, record=False, run_id="recalcul")
        for ev in self.ev[:bisect_left(self.ev, t, key=RECV)]:
            e.process(ev)
        e.advance(t)
        return st

    def _public_messages(self):
        """Calendrier public ou importé, pour une lecture au présent seulement. Chaque message garde son heure de réception."""
        out, old = [], int((time.time() - 2 * 86400) * SEC)
        for e in self.common.calendar():
            if e["scheduled"] < old:
                continue
            t = int(e["received"] * SEC)
            out.append((t, e["uid"], "schedule", {k: e.get(k) for k in ("family", "title", "kind", "unit", "transform", "period", "scheduled", "precision", "tz", "country", "instruments", "conference", "provider_id", "provider_estimate", "link", "source", "prev_initial") if e.get(k) is not None}))
            if e.get("consensus") is not None:
                out.append((max(t, e["consensus_at"]), e["uid"], "consensus", {"value": e["consensus"], "label": e.get("consensus_label", "estimation personnelle")}))
        return out

    def _fresh(self):
        """Reconstruit le moteur à l'état de préchauffage. Les séances passées sont partagées et immuables."""
        s = self.src
        kw = dict(mode=self.mode, run_id=self.run, policy="auto")
        st = self._warm(self.doc)
        if s["type"] == "scenario":
            self.ev = F.scenario_events(s["key"])
            self.eng = Engine(self.doc, st, F.CAL, macro=MacroBook(SCENARIOS[s["key"]].macro or macro_demo()), **kw)
            self.day, self.fictive = DEMO_DAY, True
        elif s["type"] == "dataset":
            meta, pl, cal, self.day = self._dataset(s["key"], s.get("day"))
            act = {r: x.contract_id for r, x in st.items()}
            ws = [cal.window(self.day, effective(self.doc, r)) for r in act]
            self.ev = self.datasets.events(s["key"], act, min(w.start for w in ws) - 90 * MIN, max(w.end for w in ws) + 10 * MIN, s.get("view", "observed"))
            if not self.ev:
                raise ValueError("Aucun événement dans la fenêtre de cette séance")
            msgs = [tuple(m) for m in meta.get("macro_messages") or []]
            self.fictive = bool(meta.get("fictive"))
            self.eng = Engine(self.doc, st, cal, macro=MacroBook(msgs), block_auto=pl["block"], macro_known=bool(msgs) or self.fictive, **kw)
        else:
            from ..market_local.tail import Tail
            self.ev = []
            self.tail = Tail(s["path"], s.get("offset", 0))
            self.fictive, block = bool(s.get("fictive")), {}
            if not self.fictive:
                block = self._dataset(s["reference"])[1]["block"] if s.get("reference") else {r: "Fichier sans séances de référence ni référentiel d'échéance : analyse seule" for r in ROOTS}
            pub = [] if self.fictive else self._public_messages()
            self.eng = Engine(self.doc, st, F.CAL, macro=MacroBook(pub), block_auto=block, macro_known=self.fictive or bool(pub), **kw)
            self.delay = max(0, int(float(s.get("delay_s") or 0))) * SEC      # retard annoncé : l'horloge du jeu suit les données, pas le poste
            self.day = ny_date(int(time.time() * SEC) - self.delay)
            self._wall, self._mono = time.time(), time.monotonic()
        for x in self.eng.states.values():
            x.log_ticks = True
        self.eng.market_rebuilder = None if self.tail else self._rebuild
        self.eng.hooks.append(self._on_minute)
        self.i = 0
        self.t0 = self.ev[0][0] if self.ev else int(time.time() * SEC) - (self.delay if self.tail else 0)
        self.t1 = self.ev[-1][0] if self.ev else self.t0
        self.eng.now = self.t0 - 1
        self.eng.log("FLUX", None, f"Source : {self.badge()['text']}" + (f" (précédente : {self.prev_label})" if self.prev_label else ""), source=s)

    # --- avance ---------------------------------------------------------------------------------
    def _run_to(self, t, cmds=()):
        """Rejoue jusqu'à t en réinsérant les commandes à leur instant exact."""
        for c in sorted(cmds, key=lambda c: c[0]):
            if c[0] > t:
                break
            self._to(c[0])
            self._do(c[1], c[2])
            self.cmds.append(c)
        self._to(t)

    def _do(self, name, kw):
        if name != "incident":
            return self.eng.command(name, **kw)
        self.ev = inject(self.ev, self.i, self.eng.now, kw["root"], kw["kind"], kw.get("seconds", 60), kw.get("ticks", 4))
        self.t1 = self.ev[-1][0]
        self.eng.log("FLUX", kw["root"], f"Incident simulé : {INCIDENTS[kw['kind']].lower()}" + (f", {kw.get('seconds', 60)} s" if kw["kind"] != "saut" else f", {kw.get('ticks', 4):+d} ticks"))
        return True, "Incident programmé"

    def _to(self, t, stop=None, measure=False):
        e, ev, i, n = self.eng, self.ev, self.i, len(self.ev)
        p, pc = e.process, time.perf_counter
        while i < n and ev[i][0] <= t:
            if measure and not i & 15:           # un événement sur seize est chronométré, par actif
                a = pc()
                p(ev[i])
                self.meter.add(f"calcul:{ev[i][2]}", (pc() - a) * 1000, 16)
            else:
                p(ev[i])
            i += 1
            if stop and stop():
                self.i = i
                return True
        self.i = i
        if not stop:
            e.advance(t)
        return False

    def seek(self, t):
        with self.lock:
            if self.tail:
                raise ValueError("Retour arrière impossible sur un fichier lu en continu")
            t = max(self.t0, min(t, self.t1))
            if t < self.eng.now:
                cmds, n = self.cmds, len(self.eng.journal)
                self.cmds = []
                self._fresh()
                self._run_to(t, cmds)
                self.saved_n = min(self.saved_n, len(self.eng.journal))
                self.db.journal_cut(self.run, len(self.eng.journal))
                self.db.q("DELETE FROM trades WHERE run=? AND t>?", self.run, t)
                self.saved_closed = 0
            else:
                self._to(t)
            self.persist(True)
            self.rev += 1

    def step(self, kind, inst=None):
        """tick | bar | signal | refusal. Renvoie faux, sans bouger, si aucun autre signal ou refus n'existe avant la fin."""
        with self.lock:
            self.playing = False
            e = self.eng
            if kind == "tick":
                if self.i < len(self.ev):
                    e.process(self.ev[self.i]); self.i += 1
            elif kind == "bar":
                self._to(min(self.t1, (e.now - GRACE) // MIN * MIN + MIN + GRACE))
            else:
                n, t = len(e.journal), e.now
                typ = "SIGNAL" if kind == "signal" else "REFUS"
                seen = [n]

                def hit():
                    k = seen[0]
                    if len(e.journal) == k:
                        return False
                    new = e.journal[k:]
                    seen[0] = len(e.journal)
                    return any(j["type"] == typ and (inst is None or j["inst"] == inst) for j in new)
                if not self._to(self.t1, hit):
                    if self.tail is None:             # rien trouvé : retour exact à l'instant de départ, par rejeu
                        self.seek(t)
                    return False
            self.persist()
            self.rev += 1
            return True

    def play(self, on, speed=None):
        with self.lock:
            if speed:
                self.speed = 1.0 if self.mode == "paper" else max(.1, min(1000.0, float(speed)))
            self.playing = bool(on)
            self._w0, self._s0 = time.perf_counter(), self.eng.now
            self.rev += 1
        self.wake.set()

    def _loop(self):
        while not self.stop_flag:
            if not self.playing or self.eng is None:
                self.wake.wait(.25)
                self.wake.clear()
                continue
            a = time.perf_counter()
            self.beat(a)
            time.sleep(max(.002, .015 - (time.perf_counter() - a)))

    def beat(self, a):
        """Un battement d'horloge : traite les événements dus à l'instant a. Appelé par le fil du moteur ou, dans la version navigateur, par sa boucle."""
        with self.lock:
            if not self.playing:
                return
            try:
                n0 = self.eng.n_events
                if self.tail:
                    self._poll_tail()
                else:
                    target = self._s0 + int((a - self._w0) * self.speed * SEC)
                    # tranche bornée : l'interface et les commandes gardent la main à grande vitesse
                    self._to(min(target, self.eng.now + 20 * SEC if self.speed > 50 else target, self.t1), measure=True)
                    self._queue(bisect_right(self.ev, min(target, self.t1), key=RECV) - self.i)
                    if self.eng.now < target - 30 * SEC * max(1, self.speed / 20):
                        self._w0, self._s0 = a, self.eng.now
                    if self.eng.now >= self.t1:
                        self.playing = False
                k = self.eng.n_events - n0
                b = time.perf_counter()
                if k:
                    self.meter.add("calcul_lot_ms", (b - a) * 1000, k)
                    self.meter.add("calcul_evenement_ms", (b - a) * 1000 / k, k)
                self.persist()
                self.rev += 1
            except Exception as ex:                    # incident : on bloque, on ne masque pas
                self.playing = False
                self.error = f"{type(ex).__name__} : {ex}"
                self.eng.killed = True
                import traceback; traceback.print_exc()

    def _queue(self, n):
        """Profondeur de file et temps de rattrapage."""
        self.meter.add("file_attente", n)
        if n > 0 and self._behind is None:
            self._behind = time.perf_counter()
        elif n == 0 and self._behind is not None:
            self.meter.add("rattrapage_ms", (time.perf_counter() - self._behind) * 1000)
            self._behind = None

    def _poll_tail(self):
        w, m = time.time(), time.monotonic()
        jump = (w - self._wall) - (m - self._mono)
        self._wall, self._mono = w, m
        if abs(jump) > 1:                        # horloge murale déplacée : durées incomparables, entrées bloquées
            for r, st in self.eng.states.items():
                st.status, st.seq_gap = "gap", False
                self.eng._cancel_intents(r, "saut d'horloge")
            self.eng.log("FLUX", None, f"Saut d'horloge de {jump:+.1f} s : entrées bloquées jusqu'à resynchronisation")
        now = max(int(w * SEC) - self.delay, self.eng.now)
        a = time.perf_counter()
        L = self.tail.poll()
        if L:
            self.meter.add("decodage_ms", (time.perf_counter() - a) * 1000 / len(L), len(L))
        for e in L:
            self.meter.add(f"evenement_serveur:{e[2]}", max(0.0, (now - e[3]) / 1000))
            if e[0] != e[3]:
                self.meter.add(f"fournisseur_serveur:{e[2]}", max(0.0, (now - e[0]) / 1000))
            a = time.perf_counter()
            self.eng.process((now,) + e[1:])     # l'heure de réception est celle de la lecture sur ce poste
            self.meter.add(f"calcul:{e[2]}", (time.perf_counter() - a) * 1000)
        self._queue(-(-self.tail.backlog // 64))
        self.eng.advance(now)
        self.t1 = now

    def _catch_up(self, ck=None):
        """Lit le contenu déjà présent dans le fichier, sans aucune décision. Avec un point de contrôle, recharge aussi le portefeuille."""
        off, eng, T = ck.get("offset") if ck else None, self.eng, self.tail
        e = Engine(self.doc, eng.states, eng.calendar, trading=False, record=False, run_id="rattrapage")
        T.offset, T.buf = 0, b""
        while off is None or T.checkpoint < off:
            was = T.offset
            for x in T.poll(1 << 20 if off is None else min(1 << 20, max(1, off - T.offset))):
                e.process((max(x[0], e.now),) + x[1:])
            if T.offset == was:                  # fin du fichier
                break
        for r, st in eng.states.items():
            st.cfg = eng.cfg[r]
        eng.seq, eng.seen = e.seq, e.seen
        if not ck:
            return
        S = ck["snapshot"]
        pb = eng.restore(S, [t for t in self.db.trades(self.run) if t["trade_id"] in set(S["closed"])])
        eng.paused = True
        eng.log("ETAT", None, "Reprise au dernier point de contrôle, bot en pause" if not pb else "Reprise bloquée : " + " ; ".join(pb))

    # --- commandes ------------------------------------------------------------------------------
    def command(self, name, **kw):
        if name == "config" and self.src.get("type") == "scenario":
            F.warm_states(kw["doc"])             # recalcul éventuel hors verrou ; l'application attend la prochaine minute close
        if name == "incident" and (not self.fictive or self.tail):
            raise ValueError("Un incident ne se simule que sur un scénario ou un jeu fictif")
        with self.lock:
            t = self.eng.now
            ok, msg = self._do(name, kw)
            self.cmds.append((t, name, kw))
            self.persist(True)
            self.rev += 1
            self.alerts += 1
        self.wake.set()
        return ok, msg

    def _on_minute(self, eng, tm, fresh):
        for a in list(self.pending_outcomes):
            ch = False
            for r in a["rows"]:
                if r["outcome"] is None and r["band"] and r["end_time"] and tm >= r["end_time"] and r["inst"] in eng.states:
                    st = eng.states[r["inst"]]
                    ms = (st.cur or (st.sessions[-1] if st.sessions else None))
                    seg = [m for m in ms.minutes if r["p0_time"] <= m.start < r["end_time"]] if ms else []
                    if st.contract_id != r["contract"] or len(seg) != r.get("minutes", r["horizon"]) or not whole(seg):
                        r["outcome"] = {"class": None, "reason": "fenêtre incomplète ou interrompue"}
                    else:
                        t = st.spec.tick
                        r["outcome"] = {"class": outcome(r["p0_ticks"], r["band"]["ticks"], seg[-1].c), "close": round(seg[-1].c * t, 4), "high": round(max(m.h for m in seg) * t, 4), "low": round(min(m.l for m in seg) * t, 4), "observed_at": tm}
                    ch = True
            if ch:
                self.db.analysis_put(a)
            if all(r["outcome"] is not None or not r["band"] for r in a["rows"]):
                self.pending_outcomes.remove(a)

    # --- persistance ----------------------------------------------------------------------------
    def persist(self, force=False):
        e = self.eng
        if len(e.journal) > self.saved_n:
            if any(j["type"] in ("RISQUE", "FLUX", "MACRO", "ALERTE") for j in e.journal[self.saved_n:]):
                self.alerts += 1
            self.db.journal_add(self.run, e.journal[self.saved_n:])
            self.saved_n = len(e.journal)
            force = True
        while self.saved_closed < len(e.closed):
            self.db.trade_put(self.run, e.closed[self.saved_closed].to_dict() | {"mode_run": self.mode})
            self.saved_closed += 1
        if force:
            self.db.set("checkpoint", {"run": self.run, "src": self.src, "now": e.now, "cmds": self.cmds, "doc": self.doc, "snapshot": e.snapshot(), "offset": self.tail.checkpoint if self.tail else None})

    def resume(self) -> bool:
        """Reprise après arrêt : relecture déterministe puis comparaison compte, positions et protections."""
        ck = self.db.get("checkpoint")
        if not ck:
            return False
        try:
            self.load(ck["src"], {**ck, "cmds": [(a, b, c) for a, b, c in ck["cmds"]]})
        except Exception:
            return False
        if self.tail:
            return True
        S, N = ck["snapshot"], self.eng.snapshot()
        key = lambda s: (s["closed_net"], sorted((t["trade_id"], t["open_qty"], t["stop"]) for t in s["trades"]), sorted((o["order_id"], o["rem"]) for o in s["orders"]), s["risk"]["entries"], s["risk"]["locked"])
        if key(S) != key(N):
            self.eng.killed = True
            self.eng.log("RISQUE", None, "Reprise bloquée : l'état relu diffère du dernier état enregistré")
        else:
            self.eng.log("ETAT", None, "Reprise vérifiée : compte, positions, ordres et protections identiques")
        return True

    # --- photographies --------------------------------------------------------------------------
    def badge(self):
        if self.src.get("type") == "dataset":
            return {"text": f"REPLAY DU {self.day:%d/%m/%Y}" + (" · FICTIF" if self.fictive else ""), "kind": "replay"}
        if self.src.get("type") == "tail":
            d = float(self.src.get("delay_s") or 0)
            return {"text": f"FICHIER LOCAL · DIFFÉRÉ DE {d / 60:g} MIN".replace(".", ",") if d else "FICHIER LOCAL · NON VÉRIFIÉ EN DIRECT", "kind": "file"}
        return {"text": {"paper": "SYNTHÉTIQUE · DONNÉES FICTIVES", "replay": "REPLAY · DONNÉES FICTIVES"}.get(self.mode, "DÉMO FICTIVE"), "kind": "demo"}

    def inst_state(self, r):
        e = self.eng
        st, sp = e.states[r], SPECS[r]
        P = lambda x: None if x is None else round(x * sp.tick, 4)
        s = st.cur or (st.sessions[-1] if st.sessions else None)
        m = s.minutes[-1] if s and s.minutes else None
        acc = st.accs.get(st.next_close) if st.cur else None
        vw = I.vwap_stats(st.cur.W + (acc.v if acc else 0), st.cur.PV + (acc.pv if acc else 0), st.cur.P2V + (acc.p2v if acc else 0)) if st.cur else (None, None)
        b5 = st.last_tf(5)
        pc = st.sessions[-1].minutes[-1].c if st.sessions else None
        L = [(k, v) for k, v in (("POC veille", st.prev_levels["poc_mid"]), ("VAH veille", st.prev_levels["vah"]), ("VAL veille", st.prev_levels["val"]))] if st.prev_levels else []
        if vw[0]:
            L.append(("VWAP", vw[0]))
        nl = min(L, key=lambda x: abs(x[1] - st.last)) if L and st.last is not None else None
        state, why = e.decision_state(r)
        tr = next((x for x in e.trades.values() if x.inst == r and x.entry_qty), None)
        return {"inst": r, "name": sp.name, "group": sp.group, "exposure": None if tr is None else {"side": tr.side, "qty": tr.open_qty, "risk": round(tr.risk_cents * tr.open_qty / tr.entry_qty)}, "contract": st.contract_id, "last": P(st.last), "bid": P(st.bid), "ask": P(st.ask), "bid_size": st.bsz, "ask_size": st.asz, "spread": st.spread, "change": P(st.last - pc) if pc is not None and st.last is not None else None,
                "change_pct": round(100 * (st.last / pc - 1), 3) if pc and st.last else None, "vwap": P(vw[0]), "sigma": P(vw[1]), "slope": None if not b5 or b5.S is None else round(b5.S, 3), "level": None if not nl else {"name": nl[0], "price": P(nl[1]), "ticks": round(nl[1] - st.last, 1)},
                "d3": None if not m or m.d3 is None else round(m.d3, 3), "rvol": None if not m or m.rvol is None else round(m.rvol, 2), "rvol_cum": None if not m or m.rvol_cum is None else round(m.rvol_cum, 2), "atr1": P(st.atr[1].value), "atr5": P(st.atr[5].value),
                "cvd": None if not m or m.cvd is None else m.cvd + ((acc.buy - acc.sell) if acc and acc.buy is not None else 0), "coverage": None if not m else round(m.cov or 0, 1), "feed": st.status, "updated": st.last_recv, "quote_time": st.q_recv,
                "state": state, "why": why, "session": bool(st.cur), "bars": len(s.minutes) if s else 0, "live": None if not acc else [acc.start, P(acc.o), P(acc.h), P(acc.l), P(acc.c), acc.v], "tick": sp.tick, "decimals": sp.decimals, "issues": st.issues,
                "macro": self._macro(r), "auto_blocked": e.block_auto.get(r)}

    def _macro(self, r):
        return self.eng.macro.status(r, self.eng.now, self.eng.cfg[r])

    def _advice(self):
        """Réglages étudiés par le scénario et absents du profil actif : sans eux, l'effet annoncé ne se voit pas."""
        w = SCENARIOS[self.src["key"]].config if self.src.get("type") == "scenario" else {}
        return [{"key": k, "label": BY_KEY[k].label, "value": v} for k, v in w.items() if any(getattr(c, k) != v for c in self.eng.cfg.values())]

    def state(self):
        with self.lock:
            e = self.eng
            eq = e.equity()
            P = lambda r, x: None if x is None else round(x * SPECS[r].tick, 4)
            pos = []
            for t in e.trades.values():
                if not t.entry_qty:
                    continue
                k = e._children(t)
                pos.append({"trade_id": t.trade_id, "inst": t.inst, "side": t.side, "qty": t.open_qty, "initial_qty": t.entry_qty, "avg": P(t.inst, t.avg), "stop": P(t.inst, t.stop), "stop0": P(t.inst, t.stop0), "protected": sum(o.rem for o in k if o.role == "stop"), "mode": t.mode, "label": t.label,
                            "tps": [{"role": o.role, "price": P(t.inst, o.px), "qty": o.rem} for o in k if o.typ == "limit"], "opened": t.t_open, "unrealized": t.net_cents(e.liq(t), e.cfg[t.inst].fee_side_cents) - t.net_cents(), "fees": t.fees, "risk_open": round(t.open_qty * max(0, t.side * (t.avg - t.stop) * t.tick_cents + e.cfg[t.inst].slippage * t.tick_cents + 2 * e.cfg[t.inst].fee_side_cents)), "notional": round(t.open_qty * (e.liq(t) or 0) * t.tick_cents), "realized": t.gross_cents() - t.fees, "fees": t.fees, "risk": t.risk_cents,
                            "r": round(t.side * (e.liq(t) - t.avg) / t.r_ticks, 2) if t.r_ticks > 0 else None, "exiting": any(o.role == "exit" for o in k), "waiting": any(o.waiting for o in k), "trail": t.trail_on, "exits": len(t.exits), "strategy": t.strategy})
            S = e.risk.s
            return {"mode": self.mode, "mode_label": MODES[self.mode], "run": self.run, "source": self.src, "badge": self.badge(), "fictive": self.fictive, "title": SCENARIOS[self.src["key"]].title if self.src.get("type") == "scenario" else self.src.get("key"),
                    "now": e.now, "t0": self.t0, "t1": self.t1, "day": str(self.day), "playing": self.playing, "speed": self.speed, "bot": {"running": e.running, "paused": e.paused, "killed": e.killed, "policy": e.policy, "status": "ARRÊT D'URGENCE" if e.killed else "NON DÉMARRÉ" if not e.running else "PAUSE" if e.paused else "ACTIF"},
                    "equity": eq, "start_equity": e.start_equity, "day_pnl": eq - S.day_start_equity, "realized": e.closed_net, "risk": {"open": round(e.open_risk()), "reserved": round(sum(r["cents"] for r in S.reservations.values())), "daily_limit": round(e.risk.daily_limit), "locked": S.locked, "reason": S.lock_reason,
                    "entries": S.entries, "max_entries": e.risk.g.max_entries_day, "losses": S.consec_losses, "budget": round(max(0, e.budget()["budget"]))}, "insts": {r: self.inst_state(r) for r in e.states}, "positions": pos, "macro_known": e.macro_known,
                    "orders": [{"order_id": o.order_id, "inst": o.inst, "role": o.role, "type": o.typ, "side": o.side, "qty": o.qty, "rem": o.rem, "price": P(o.inst, o.px), "status": o.status, "expires": o.t_expire, "trade_id": o.trade_id} for w in e.broker.work.values() for o in w],
                    "proposals": [{"signal_id": k, "inst": p["inst"], "side": p["signal"].side, "qty": p["signal"].qty, "trigger": P(p["inst"], p["signal"].trigger), "stop": P(p["inst"], p["signal"].stop), "expires": p["expires"]} for k, p in e.proposals.items()],
                    "journal_n": len(e.journal), "closed_n": len(e.closed), "config": e.version, "prep": self.prep, "error": self.error, "incomplete": e.incomplete, "advice": self._advice(), "horizons": {h: span(next(iter(e.cfg.values())), h) for h in (5, 30)}}

    def _plan(self, r):
        """Ordre ou position en cours : risque, contrats, distance au stop et plan de sortie."""
        e, sp = self.eng, SPECS[r]
        P = lambda x: None if x is None else round(x * sp.tick, 4)
        for t in e.trades.values():
            if t.inst == r and t.entry_qty:
                return {"kind": "position", "qty": t.entry_qty, "risk": t.risk_cents, "stop": P(t.stop0), "stop_points": P(t.r_ticks), "entry": P(t.avg), "mode": t.mode, "label": t.label, "config": t.config,
                        "lots": [[a, b, c, P(t.target(b))] for a, b, c in split_lots(t.mode, t.entry_qty, Eff(t.rules))]}
        for x in e.intents.values():
            if x["inst"] == r:
                s, c = x["signal"], e.cfg[r]
                m = e.exit_mode or c.exit_mode
                return {"kind": "ordre", "qty": s.qty, "risk": x["cents"], "stop": P(s.stop), "stop_points": P(s.dist), "entry": P(s.trigger), "mode": m, "label": "", "config": e.version, "lots": [[a, b, k, P(s.trigger + s.side * b * s.dist)] for a, b, k in split_lots(m, s.qty, c)]}
        return None

    def _info(self, r):
        """Mesures facultatives : elles éclairent la lecture et ne bloquent rien."""
        e = self.eng
        st, c = e.states[r], e.cfg[r]
        s = st.cur
        if s is None or not s.minutes:
            return []
        m, sp = s.minutes[-1], SPECS[r]
        f = lambda x, n=2: "N/D" if x is None else f"{x:.{n}f}"
        wk = st.week_vwap()[0]
        dv = st.divergences()
        ab = next((x for x in reversed(s.minutes[-3:]) if x.ab_cand), None)
        L = [("VWAP hebdomadaire", "N/D" if wk is None else f"prix {'au-dessus' if m.c > wk else 'au-dessous'}, {sp.price(wk):.2f}"),
             ("RVOL cumulé, pour la continuation", f"{f(m.rvol_cum)} pour {c.rvol_cum_min:.2f}"),
             ("Dernière divergence du CVD", f"{dv[-1]['sens']}, confirmée à {hm(dv[-1]['confirmed_at'])}" if dv else "aucune"),
             ("Absorption", "aucune" if ab is None else f"{'achat' if ab.ab_cand > 0 else 'vente'} possible à {hm(ab.start)}" + ("" if ab is m else ", non confirmée" if not s.minutes[ab.slot + 1].ab_conf else ", confirmée"))]
        return [{"label": a, "value": b} for a, b in L]

    def conditions(self, r):
        """« Pourquoi le bot attend-il ? » : contexte, contrôles obligatoires, portefeuille et mesures facultatives."""
        with self.lock:
            e = self.eng
            busy = [x.inst for x in e.trades.values()], [x["inst"] for x in e.intents.values()]
            s, why = e.decision_state(r)
            seen = e.cond_since[r]

            def dated(L, at=None):               # dernière transition observée à la clôture d'une minute, et heure de la mesure
                return [{**c, "since": seen[c["key"]][1] if c["key"] in seen and seen[c["key"]][0] == c["ok"] else None, "at": at or e.now} for c in L]
            return {"inst": r, "t": e.now, "state": s, "why": why, "side": e.strat.view_side[r], "setup": dated(e.strat.conds[r], e.cond_at[r]), "gates": dated(e.gates(r)), "risk": dated(e.risk.blocks(r, e.now, *busy)), "info": self._info(r), "plan": self._plan(r),
                    "budget": e.budget(), "config": e.version,
                    "last_transition": next(({"t": j["t"], "msg": j["msg"]} for j in reversed(e.journal) if j["inst"] == r and j["type"] in ("ETAT", "REFUS", "SIGNAL", "MACRO")), None)}

    def chart(self, r, tf=1, n=420):
        """Barres closes et indicateurs calculés par le moteur, en tableaux compacts."""
        with self.lock:
            e = self.eng
            st, sp = e.states[r], SPECS[r]
            P = lambda x: None if x is None else round(x * sp.tick, 4)
            c = st.cfg
            ses = st.sessions[-3:] + ([st.cur] if st.cur else [])
            rows = []
            R = lambda x, k=3: None if x is None else round(x, k)
            if tf == 1:
                atr = st.atr1_list
                allm = [m for s in ses for m in s.minutes][-n:]
                off = len(atr) - len(allm)
                for i, m in enumerate(allm):
                    rows.append([m.start, P(m.o), P(m.h), P(m.l), P(m.c), m.v, P(m.vwap), P(m.sigma), m.cvd, m.delta, R(m.rvol), R(m.rvol_cum), P(atr[off + i]) if off + i >= 0 else None, R(m.d3), 1 if m.stk_b else -1 if m.stk_s else 0, m.ab_cand, m.ab_conf, int(m.empty), None if m.cvd is None else m.cvd - m.delta + m.dh, None if m.cvd is None else m.cvd - m.delta + m.dl, None if m.buy is None or not m.v else round(100 * (m.buy + m.sell) / m.v, 1)])
            else:
                mm = {m.end: m for s in ses for m in s.minutes}
                days = {s.day for s in ses}
                for b in [b for b in st.bars[tf] if b.ses in days][-n:]:
                    m = mm.get(b.end)
                    inner = [mm[k] for k in range(b.start + MIN, b.end + 1, MIN) if k in mm]
                    cv = [(x.cvd - x.delta + x.dh, x.cvd - x.delta + x.dl) for x in inner if x.cvd is not None]
                    rows.append([b.start, P(b.o), P(b.h), P(b.l), P(b.c), b.v, P(b.vwap), P(m.sigma) if m else None, m.cvd if m else None, b.delta, R(b.rvol), R(m.rvol_cum) if m else None, P(b.atr), R(m.d3) if m else None, 0, 0, 0, 0, max((x[0] for x in cv), default=None), min((x[1] for x in cv), default=None), round(100 * sum(x.buy + x.sell for x in inner) / b.v, 1) if b.v and inner and all(x.buy is not None for x in inner) else None])
            k = c.profile_row_ticks
            prof = lambda px: [[P(p), v] for p, v in sorted(I.rows_of(px, k).items())] if px else []
            lv = lambda L: None if not L else {"poc": P(L["poc_mid"]), "poc_lo": P(L["poc"]), "poc_hi": P(L["poc_hi"]), "vah": P(L["vah"]), "val": P(L["val"])}
            cur = st.cur or (st.sessions[-1] if st.sessions else None)
            dpx = dict(cur.px) if cur else {}
            fl = [{"t": t, "price": P(p), "qty": q, "side": x.side, "kind": "entry", "trade": x.trade_id} for x in [*e.closed, *e.trades.values()] if x.inst == r for t, p, q in x.entries] + \
                 [{"t": t, "price": P(p), "qty": q, "side": -x.side, "kind": role, "trade": x.trade_id, "why": w} for x in [*e.closed, *e.trades.values()] if x.inst == r for t, role, p, q, w in x.exits]
            anc = []
            for i in (1, 2):
                a = st.anchor_time(i) if st.cur else None
                if a:
                    v = [[m.end, P(I.vwap_stats(m.W - b[0], m.PV - b[1], m.P2V - b[2])[0])] for j in [max(0, (a - st.cur.w.start) // MIN)] for b in [((lambda q: (q.W, q.PV, q.P2V))(st.cur.minutes[j - 1]) if j and j <= len(st.cur.minutes) else (0, 0, 0))] for m in st.cur.minutes[j:]]
                    anc.append({"i": i, "t": a, "line": v})
            hv, lvn = I.nodes(dpx, k) if c.nodes_enabled else ([], [])
            return {"inst": r, "tf": tf, "rows": rows, "profile": prof(dpx), "profile_prev": prof(st.sessions[-1].px if st.sessions and st.cur else {}), "row": k * sp.tick, "levels": {"prev": lv(st.prev_levels), "dev": lv(st._levels(dpx)) if dpx else None, "comp": lv(st.comp_levels)}, "nodes": {"hvn": [P(x) for x in hv], "lvn": [P(x) for x in lvn]},
                    "bands": [c.band_1, c.band_2, c.band_3], "fills": fl, "anchors": anc, "divergences": [{**d, "p1": P(d["p1"]), "p2": P(d["p2"])} for d in (st.divergences() if st.cur else [])], "tick": sp.tick, "decimals": sp.decimals, "approx": bool(cur and cur.approx), "session_start": cur.w.start if cur else None,
                    "week_vwap": P(st.week_vwap()[0]) if st.cur else None, "ext": [[x[0], *map(P, x[1:5]), x[5]] for x in st.ext if cur and x[0] < cur.w.start], "macro": [{"t": x.scheduled, "recv": x.received_at, "title": x.title, "kind": x.kind} for x in e.macro.events.values() if x.scheduled and x.level(c) != "low" and r in x.instruments]}

    def tape(self, r, n=120, least=1):
        """Transactions de marché reçues, les plus récentes d'abord. À ne pas confondre avec les exécutions du bot."""
        with self.lock:
            st, sp = self.eng.states[r], SPECS[r]
            out = []
            for t, p, q, s in islice(reversed(st.tlog), 50_000):          # lecture bornée : le moteur n'attend jamais cette vue
                if q >= least:
                    out.append([t, round(p * sp.tick, 4), q, s])
                    if len(out) >= n:
                        break
            return {"inst": r, "contract": st.contract_id, "decimals": sp.decimals, "signed": st.signed, "rows": out}

    def executions(self):
        """Exécutions simulées, chacune avec son identifiant unique, du journal du moteur."""
        with self.lock:
            return [{"exec_id": j["data"].get("exec_id"), "order_id": j["data"].get("order"), "trade_id": j["data"].get("trade"), "t": j["t"], "inst": j["inst"], "role": j["data"]["role"], "side": j["data"].get("side"), "price": round(j["data"]["px"] * SPECS[j["inst"]].tick, 4),
                     "qty": j["data"]["qty"], "fee": j["data"].get("fee"), "fictive": self.fictive} for j in self.eng.journal if j["type"] == "EXEC"]

    def reference(self, rights="", source=""):
        """Fiche de chaque contrat suivi : caractéristiques, séance d'étude, hypothèses de simulation, provenance."""
        with self.lock:
            e, out = self.eng, []
            known = self.datasets.contracts(self.src["key"]) if self.src.get("type") == "dataset" else {}
            for r, sp in SPECS.items():
                st = e.states.get(r)
                c = e.cfg.get(r) or effective(self.doc, r)
                con = demo_contract(r) if self.src.get("type") == "scenario" else known.get(st.contract_id) if st else None
                w = st.cur.w if st and st.cur else None
                out.append({"root": r, "contract": st.contract_id if st else None, "provider_id": con.provider_id if con else None, "month": con.month if con else None, "last_trade": str(con.last_trade) if con and con.last_trade else None,
                            "first_notice": str(con.first_notice) if con and con.first_notice else None, "missing": con.missing() if con else ["contrat absent de ce jeu"], "name": sp.name, "venue": sp.venue, "currency": sp.currency, "unit": sp.unit, "qty_unit": "contrat", "qty_step": sp.qty_step,
                            "tick": sp.tick, "decimals": sp.decimals, "tick_usd": sp.tick_cents / 100, "point_usd": sp.point_cents / 100, "group": sp.group, "timezone": "America/New_York", "calendar": e.calendar.name, "session": [c.session_start, c.session_end], "entries": [c.first_entry, c.last_entry], "flat": c.force_flat,
                            "early": bool(w and w.early), "fee_side_usd": c.fee_side_cents / 100, "slippage": c.slippage, "latency_ms": c.latency_ms, "margin_usd": c.margin_cents / 100, "costs_confirmed": c.costs_confirmed, "auto_blocked": e.block_auto.get(r), "source": source, "delay_s": self.src.get("delay_s") or 0, "rights": rights, "fictive": self.fictive})
            return out

    def footprint(self, r, n=14):
        with self.lock:
            st, sp = self.eng.states[r], SPECS[r]
            P = lambda x: round(x * sp.tick, 4)
            k = st.cfg.fp_row_ticks
            out = []
            s = st.cur or (st.sessions[-1] if st.sessions else None)
            ms = s.minutes[-n:] if s else []
            live = st.accs.get(st.next_close) if st.cur else None
            for m in ms + ([live] if live else []):
                if m.buy is None or not m.px:
                    out.append({"t": m.start, "rows": None, "o": P(m.o), "c": P(m.c), "h": P(m.h), "l": P(m.l)}); continue
                rows = I.fp_rows(m.px, k)
                B, S = (m.imb_b, m.imb_s) if m is not live else I.imbalances(rows, k, st.cfg.fp_ratio, st.cfg.fp_min_dominant)
                sb = {x for a, b, _ in (m.stk_b if m is not live else []) for x in range(a, b + 1, k)}
                ss = {x for a, b, _ in (m.stk_s if m is not live else []) for x in range(a, b + 1, k)}
                poc = max(rows, key=lambda q: (sum(rows[q]), -q))
                out.append({"t": m.start, "o": P(m.o), "h": P(m.h), "l": P(m.l), "c": P(m.c), "live": m is live, "v": m.v, "delta": m.buy - m.sell, "unk": m.unk, "poc": P(poc), "ab": 0 if m is live else m.ab_cand, "abc": 0 if m is live else m.ab_conf, "ex": [0, 0] if m is live else [int(m.ex_hi), int(m.ex_lo)],
                            "rows": [[P(q), v[1], v[0], v[2], (2 if q in sb else 1 if q in B else 0), (2 if q in ss else 1 if q in S else 0)] for q, v in sorted(rows.items(), reverse=True)]})
            return {"inst": r, "row": k * sp.tick, "ratio": st.cfg.fp_ratio, "min_dom": st.cfg.fp_min_dominant, "stack": st.cfg.fp_stack, "decimals": sp.decimals, "bars": out}
