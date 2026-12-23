"""Exécution d'un mode (démo, replay, simulation) : horloge, commandes, reprise déterministe et photographies d'écran.

Le fil de décision ne fait ni HTTP, ni base analytique, ni appel macro distant. L'interface peut être fermée.
"""
from __future__ import annotations
import threading, time, uuid
from bisect import bisect_right
from datetime import date
from ..config import effective, digest
from ..instruments import ROOTS, SPECS
from ..timeutil import MIN, SEC, at, hm, iso, ny_date, from_us, NY, to_us
from ..engine.core import Engine, GRACE
from ..engine import factory as F
from ..macro.model import MacroBook
from ..adapters.scenarios import SCENARIOS, macro_demo
from ..adapters.synthetic import DEMO_DAY
from ..analysis.scoring import outcome
from ..indicators import core as I

MODES = {"demo": "Démo", "replay": "Replay", "paper": "Simulation continue"}


class Runtime:
    def __init__(self, mode, db, common, meter, datasets):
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
        self.prep = {"state": "vide", "progress": 0.0, "seconds": None}
        self.thread = threading.Thread(target=self._loop, name=f"moteur-{mode}", daemon=True)
        self.thread.start()

    # --- source ---------------------------------------------------------------------------------
    def load(self, src: dict, resume: dict | None = None):
        """src : {type: scenario|dataset|tail, key, day, seed}."""
        with self.lock:
            self.playing = False
            t0 = time.perf_counter()
            self.prep = {"state": "préparation", "progress": 0.0, "seconds": None}
            self.src = dict(src)
            self.run = resume["run"] if resume else f"{self.mode}-{src.get('key')}-{uuid.uuid4().hex[:6]}"
            self.doc = resume["doc"] if resume else self.common.config()["doc"]
            self.cmds = []
            self.tail, self.error = None, None
            self._fresh()
            cold = time.perf_counter() - t0
            start = self._start_time()
            self._run_to(resume["now"] if resume else start, resume["cmds"] if resume else [])
            self.speed = 1.0
            self.saved_n = self.saved_closed = 0
            self.pending_outcomes = [a for a in self.db.analyses(100) if a["run"] == self.run and any(r["outcome"] is None and r["band"] for r in a["rows"])]
            self.prep = {"state": "prêt", "progress": 1.0, "seconds": round(cold, 2)}
            self.persist(True)
            self.rev += 1

    def _start_time(self):
        s = self.src
        if s["type"] == "scenario":
            return at(DEMO_DAY, SCENARIOS[s["key"]].start) + GRACE + 1
        if s["type"] == "dataset":
            w = [x for x in (self.eng.calendar.window(self.day, self.eng.cfg[r]) for r in self.eng.states) if x]
            return min(x.start for x in w)
        return int(time.time() * SEC)

    def _fresh(self):
        """Reconstruit le moteur à l'état de préchauffage. Les séances passées sont partagées et immuables."""
        s = self.src
        kw = dict(mode=self.mode, run_id=self.run, policy="auto")
        prog = lambda p: self.prep.__setitem__("progress", round(p, 3))
        if s["type"] == "scenario":
            sc = SCENARIOS[s["key"]]
            st = F.warm_states(self.doc, progress=prog)
            self.ev = F.scenario_events(s["key"], self.doc, st)
            self.eng = Engine(self.doc, st, F.CAL, macro=MacroBook(sc.macro or macro_demo()), **kw)
            self.day, self.fictive = DEMO_DAY, True
        elif s["type"] == "dataset":
            from ..backtest.runner import warm_from_dataset
            ds, pl = self.datasets, self.datasets.plan(s["key"])
            cal, _ = ds.calendar(s["key"])
            self.day = date.fromisoformat(s["day"]) if s.get("day") else pl["days"][-1]
            act = {r: m[self.day] for r, m in pl["contracts"].items() if self.day in m}
            if not act:
                raise ValueError("Aucun contrat exploitable ce jour-là")
            st = {r: warm_from_dataset(ds, s["key"], r, act[r], [d for d in pl["days"] if d < self.day][-30:], self.doc, cal) for r in ROOTS if r in act}
            ws = [cal.window(self.day, effective(self.doc, r)) for r in act]
            self.ev = ds.events(s["key"], act, min(w.start for w in ws) - 90 * MIN, max(w.end for w in ws) + 10 * MIN)
            meta = ds.meta(s["key"])
            self.eng = Engine(self.doc, st, cal, macro=MacroBook([tuple(m) for m in meta.get("macro_messages") or []]), block_auto=pl["block"], **kw)
            self.fictive = bool(meta.get("fictive"))
        else:
            from ..adapters.files import Tail
            st = F.warm_states(self.doc) if s.get("fictive") else {r: F.warm_states(self.doc, 1)[r].__class__(SPECS[r], effective(self.doc, r), s.get("contracts", {}).get(r, r)) for r in ROOTS}
            self.ev = []
            self.tail = Tail(s["path"], s.get("offset", 0))
            self.eng = Engine(self.doc, st, F.CAL, macro=MacroBook([]), block_auto={} if s.get("fictive") else {r: "Flux de fichier sans référentiel d'échéance vérifié" for r in ROOTS}, **kw)
            self.day, self.fictive = ny_date(int(time.time() * SEC)), bool(s.get("fictive"))
        for x in self.eng.states.values():
            x.log_ticks = True
        self.eng.hooks.append(self._on_minute)
        self.i = 0
        self.t0 = self.ev[0][0] if self.ev else int(time.time() * SEC)
        self.t1 = self.ev[-1][0] if self.ev else self.t0

    # --- avance ---------------------------------------------------------------------------------
    def _run_to(self, t, cmds=()):
        """Rejoue jusqu'à t en réinsérant les commandes à leur instant exact."""
        for c in sorted(cmds, key=lambda c: c[0]):
            if c[0] > t:
                break
            self._to(c[0])
            self.eng.command(c[1], **c[2])
            self.cmds.append(c)
        self._to(t)

    def _to(self, t, stop=None):
        e, ev, i, n = self.eng, self.ev, self.i, len(self.ev)
        p = e.process
        while i < n and ev[i][0] <= t:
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
        """tick | bar | signal | refusal"""
        with self.lock:
            self.playing = False
            e = self.eng
            if kind == "tick":
                if self.i < len(self.ev):
                    e.process(self.ev[self.i]); self.i += 1
            elif kind == "bar":
                self._to(min(self.t1, (e.now - GRACE) // MIN * MIN + MIN + GRACE))
            else:
                n = len(e.journal)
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
                    e.advance(self.t1)
            self.persist()
            self.rev += 1
            return e.now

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
            with self.lock:
                if not self.playing:
                    continue
                try:
                    n0 = self.eng.n_events
                    if self.tail:
                        self._poll_tail()
                    else:
                        target = self._s0 + int((a - self._w0) * self.speed * SEC)
                        # tranche bornée : l'interface et les commandes gardent la main à grande vitesse
                        self._to(min(target, self.eng.now + 20 * SEC if self.speed > 50 else target, self.t1))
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
            time.sleep(max(.002, .015 - (time.perf_counter() - a)))

    def _poll_tail(self):
        now = int(time.time() * SEC)
        for e in self.tail.poll():
            self.meter.add(f"evenement_serveur_ms:{e[2]}", (now - e[3]) / 1000)
            self.eng.process((max(now, self.eng.now),) + e[1:])
        self.eng.advance(now)
        self.t1 = now

    # --- commandes ------------------------------------------------------------------------------
    def command(self, name, **kw):
        with self.lock:
            ok, msg = self.eng.command(name, **kw)
            if name in ("kill", "pause", "resume", "start", "policy", "confirm", "reconcile", "config", "macro", "comment"):
                self.cmds.append((self.eng.now, name, kw))
            if name == "config":
                self.doc_live = kw["doc"]
            self.persist(True)
            self.rev += 1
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
                    if st.contract_id != r["contract"] or len(seg) != r["horizon"] or any(m.empty or not m.tradable for m in seg):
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
        if not ck or ck["src"]["type"] == "tail":
            return False
        try:
            self.load(ck["src"], {"run": ck["run"], "now": ck["now"], "cmds": [(a, b, c) for a, b, c in ck["cmds"]], "doc": ck["doc"]})
        except Exception:
            return False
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
            return {"text": "FICHIER LOCAL · NON VÉRIFIÉ EN DIRECT", "kind": "file"}
        return {"text": "SYNTHÉTIQUE · DONNÉES FICTIVES" if self.mode == "paper" else "DÉMO FICTIVE", "kind": "demo"}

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
        return {"inst": r, "name": sp.name, "contract": st.contract_id, "last": P(st.last), "bid": P(st.bid), "ask": P(st.ask), "bid_size": st.bsz, "ask_size": st.asz, "spread": st.spread, "change": P(st.last - pc) if pc is not None and st.last is not None else None,
                "change_pct": round(100 * (st.last / pc - 1), 3) if pc and st.last else None, "vwap": P(vw[0]), "sigma": P(vw[1]), "slope": None if not b5 or b5.S is None else round(b5.S, 3), "level": None if not nl else {"name": nl[0], "price": P(nl[1]), "ticks": round(nl[1] - st.last, 1)},
                "d3": None if not m or m.d3 is None else round(m.d3, 3), "rvol": None if not m or m.rvol is None else round(m.rvol, 2), "rvol_cum": None if not m or m.rvol_cum is None else round(m.rvol_cum, 2), "atr1": P(st.atr[1].value), "atr5": P(st.atr[5].value),
                "cvd": None if not m or m.cvd is None else m.cvd + ((acc.buy - acc.sell) if acc and acc.buy is not None else 0), "coverage": None if not m else round(m.cov or 0, 1), "feed": st.status, "updated": st.last_recv, "quote_time": st.q_recv,
                "state": state, "why": why, "session": bool(st.cur), "bars": len(s.minutes) if s else 0, "live": None if not acc else [acc.start, P(acc.o), P(acc.h), P(acc.l), P(acc.c), acc.v], "tick": sp.tick, "decimals": sp.decimals, "issues": st.issues,
                "macro": self._macro(r), "auto_blocked": e.block_auto.get(r)}

    def _macro(self, r):
        return self.eng.macro.status(r, self.eng.now, self.eng.cfg[r])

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
                            "tps": [{"role": o.role, "price": P(t.inst, o.px), "qty": o.rem} for o in k if o.typ == "limit"], "opened": t.t_open, "unrealized": t.net_cents(e.liq(t), e.cfg[t.inst].fee_side_cents) - t.net_cents(), "realized": t.gross_cents() - t.fees, "fees": t.fees, "risk": t.risk_cents,
                            "r": round(t.side * (e.liq(t) - t.avg) / t.r_ticks, 2) if t.r_ticks > 0 else None, "exiting": any(o.role == "exit" for o in k), "waiting": any(o.waiting for o in k), "trail": t.trail_on, "exits": len(t.exits), "strategy": t.strategy})
            S = e.risk.s
            return {"mode": self.mode, "mode_label": MODES[self.mode], "run": self.run, "source": self.src, "badge": self.badge(), "fictive": self.fictive, "title": SCENARIOS[self.src["key"]].title if self.src.get("type") == "scenario" else self.src.get("key"),
                    "now": e.now, "t0": self.t0, "t1": self.t1, "day": str(self.day), "playing": self.playing, "speed": self.speed, "bot": {"running": e.running, "paused": e.paused, "killed": e.killed, "policy": e.policy, "status": "ARRÊT D'URGENCE" if e.killed else "NON DÉMARRÉ" if not e.running else "PAUSE" if e.paused else "ACTIF"},
                    "equity": eq, "start_equity": e.start_equity, "day_pnl": eq - S.day_start_equity, "realized": e.closed_net, "risk": {"open": round(e.open_risk()), "reserved": round(sum(r["cents"] for r in S.reservations.values())), "daily_limit": round(e.risk.daily_limit), "locked": S.locked, "reason": S.lock_reason,
                    "entries": S.entries, "max_entries": e.risk.g.max_entries_day, "losses": S.consec_losses, "budget": round(max(0, e.risk.budget(eq, e.open_risk())["budget"]))}, "insts": {r: self.inst_state(r) for r in e.states}, "positions": pos,
                    "orders": [{"order_id": o.order_id, "inst": o.inst, "role": o.role, "type": o.typ, "side": o.side, "qty": o.qty, "rem": o.rem, "price": P(o.inst, o.px), "status": o.status, "expires": o.t_expire, "trade_id": o.trade_id} for w in e.broker.work.values() for o in w],
                    "proposals": [{"signal_id": k, "inst": p["inst"], "side": p["signal"].side, "qty": p["signal"].qty, "trigger": P(p["inst"], p["signal"].trigger), "stop": P(p["inst"], p["signal"].stop), "expires": p["expires"]} for k, p in e.proposals.items()],
                    "journal_n": len(e.journal), "closed_n": len(e.closed), "config": e.version, "prep": self.prep, "error": self.error, "incomplete": e.incomplete}

    def conditions(self, r):
        """« Pourquoi le bot attend-il ? » : contexte, contrôles obligatoires, portefeuille."""
        with self.lock:
            e = self.eng
            busy = [x.inst for x in e.trades.values()], [x["inst"] for x in e.intents.values()]
            s, why = e.decision_state(r)
            return {"inst": r, "t": e.now, "state": s, "why": why, "side": e.strat.view_side[r], "setup": e.strat.conds[r], "gates": e.gates(r), "risk": e.risk.blocks(r, e.now, *busy), "budget": e.risk.budget(e.equity(), e.open_risk()), "config": e.version,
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
                    rows.append([m.start, P(m.o), P(m.h), P(m.l), P(m.c), m.v, P(m.vwap), P(m.sigma), m.cvd, m.delta, R(m.rvol), R(m.rvol_cum), P(atr[off + i]) if off + i >= 0 else None, R(m.d3), 1 if m.stk_b else -1 if m.stk_s else 0, m.ab_cand, m.ab_conf, int(m.empty)])
            else:
                mm = {}
                for s in ses:
                    for m in s.minutes:
                        mm[m.end] = m
                days = {s.day for s in ses}
                for b in [b for b in st.bars[tf] if b.ses in days][-n:]:
                    m = mm.get(b.end)
                    rows.append([b.start, P(b.o), P(b.h), P(b.l), P(b.c), b.v, P(b.vwap), P(m.sigma) if m else None, m.cvd if m else None, b.delta, R(b.rvol), R(m.rvol_cum) if m else None, P(b.atr), R(m.d3) if m else None, 0, 0, 0, 0])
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
                    "week_vwap": P(st.week_vwap()[0]) if st.cur else None, "ext": [[x[0], *map(P, x[1:5]), x[5]] for x in st.ext if cur and x[0] < cur.w.start], "macro": [{"t": x.scheduled, "recv": x.received_at, "title": x.title, "kind": x.kind} for x in e.macro.events.values() if x.scheduled and x.kind != "low" and r in x.instruments]}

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
                out.append({"t": m.start, "o": P(m.o), "h": P(m.h), "l": P(m.l), "c": P(m.c), "live": m is live, "v": m.v, "delta": m.buy - m.sell, "unk": m.unk, "poc": P(poc), "ab": 0 if m is live else m.ab_cand, "abc": 0 if m is live else m.ab_conf,
                            "rows": [[P(q), v[1], v[0], v[2], (2 if q in sb else 1 if q in B else 0), (2 if q in ss else 1 if q in S else 0)] for q, v in sorted(rows.items(), reverse=True)]})
            return {"inst": r, "row": k * sp.tick, "ratio": st.cfg.fp_ratio, "min_dom": st.cfg.fp_min_dominant, "stack": st.cfg.fp_stack, "decimals": sp.decimals, "bars": out}
