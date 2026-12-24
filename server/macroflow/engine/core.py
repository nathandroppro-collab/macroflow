"""Moteur événementiel unique : démo, replay, backtest et simulation continue.

Événements (tuples triés par heure de réception, puis type, puis séquence) :
  (reçu, 0, actif, événement, seq, bid, bsz, ask, asz)          cotation
  (reçu, 1, actif, événement, seq, prix, qté, agresseur, id)    transaction
  (reçu, 2, actif, événement, seq, commande)                    contrôle : disconnect | resync | gap
  (reçu, 3, actif, début, seq, o, h, l, c, v)                   bougie OHLCV finale (niveau C)
À heure égale, la cotation précède la transaction. Une minute T est close à T + GRACE afin de
recevoir les événements horodatés avant T ; la première transaction >= T appartient à la suivante.
Prix en ticks entiers, temps en µs UTC.
"""
from __future__ import annotations
from ..timeutil import MIN, SEC, at, ny_date, hm
from ..config import effective, digest, Eff, STRUCT, EXIT_RULES
from ..instruments import ROOTS
from ..macro_calendar.model import MacroBook
from ..market_data.state import InstrumentState
from ..risk.manager import RiskManager, unit_risk_cents, size
from ..execution.broker import Broker, ROLE
from ..portfolio.trade import Trade, split_lots
from ..strategies.rules import StrategyBook, cond, NIV

GRACE = 100_000
INF = 1 << 62
Q, T, C, B = 0, 1, 2, 3


class Engine:
    def __init__(self, doc: dict, states: dict[str, InstrumentState], calendar, *, policy="auto", macro=None, mode="demo", run_id="run",
                 isolated=False, iso_qty=4, exit_mode=None, record=True, block_auto: dict | None = None, trading=True, skip=(), macro_known=True):
        self.doc, self.version = doc, digest(doc)
        self.cfg = {r: effective(doc, r) for r in states}
        self.states, self.calendar = states, calendar
        for r, s in states.items():
            s.cfg = self.cfg[r]
        self.policy, self.mode, self.run_id = policy, mode, run_id
        self.isolated, self.iso_qty, self.exit_mode, self.record, self.trading = isolated, iso_qty, exit_mode, record, trading
        self.block_auto = block_auto or {}             # actif -> motif (échéance, calendrier, référentiel)
        self.macro: MacroBook = macro or MacroBook()
        self.macro_known = macro_known                 # faux : aucun calendrier fourni pour ce jeu de données
        self.market_rebuilder = None                   # fonction(doc, t) -> états recalculés, fournie par l'exécution d'un mode
        self.start_equity = self.cfg[next(iter(states))].start_equity_cents
        self.risk = RiskManager(self.cfg, self.start_equity)
        self.broker = Broker(self)
        self.strat = StrategyBook(self)
        self.strat.skip = frozenset(skip)              # filtres retirés pour mesurer leur apport (laboratoire)
        self.now = 0
        self.next_min = self.next_sec = None
        self.running = False                           # « Démarrer le bot »
        self.paused = False
        self.killed = False
        self.intents: dict[str, dict] = {}
        self.trades: dict[str, Trade] = {}             # ouverts
        self.closed: list[Trade] = []
        self.closed_net = 0
        self.signals: list = []
        self.proposals: dict[str, dict] = {}
        self.journal: list[dict] = []
        self.decisions: dict[str, list] = {r: [] for r in states}
        self.equity_curve: list = []
        self.windows: dict = {}
        self.macro_blocked = {r: False for r in states}
        self.told: set = set()                        # annonces à heure inconnue déjà signalées
        self.block_end = {r: 0 for r in states}
        self.spread_ok_since = {r: None for r in states}
        self.catchup = {r: False for r in states}
        self.seq = {r: None for r in states}
        self.seen = {r: set() for r in states}
        self.pending_doc = None
        self.n_events = 0
        self.incomplete = False
        self.hooks: list = []                          # observateurs appelés après chaque minute close
        self.cond_since: dict = {r: {} for r in states}   # condition -> (résultat, instant de la dernière transition)
        self.cond_at = {r: None for r in states}

    # --- journal --------------------------------------------------------------------------------
    def log(self, typ, inst, msg, **data):
        if self.record or typ in ("TRADE",):
            self.journal.append({"n": len(self.journal), "t": self.now, "type": typ, "inst": inst, "msg": msg, "data": data})

    # --- horloge --------------------------------------------------------------------------------
    @property
    def active(self):
        return bool(self.trades or self.intents or self.proposals)

    def process(self, ev):
        self.advance(ev[0])
        self.n_events += 1
        k, inst = ev[1], ev[2]
        st = self.states[inst]
        if k == Q:
            if not self._sequence(inst, ev[4], None, ev[3]) or not st.quote(ev[3], ev[0], *ev[5:9]):
                return
            if st.ask - st.bid > st.cfg.spread_max:
                self.spread_ok_since[inst] = None
            elif self.spread_ok_since[inst] is None:
                self.spread_ok_since[inst] = ev[0]
            if self.active:
                self.broker.on_quote(ev[0], inst)
                self._watch(inst)
        elif k == T:
            p, q, side, tid = ev[5:9]
            if not self._sequence(inst, ev[4], tid, ev[3]):
                return
            if q <= 0:
                st.issue("taille invalide")
                return
            if side == 0 and st.cfg.allow_estimated and st.q_recv is not None and ev[3] - st.q_evt <= st.cfg.quote_max_age * SEC:
                side = 1 if p >= st.ask else -1 if p <= st.bid else 0
                st.estimated = True
            st.trade(ev[3], ev[0], p, q, side)
            if self.active:
                self._on_price(inst, st, p, q)
            if st.cfg.strategy_a_intra and self.trading and st.cur is not None and st.status == "ok":
                sig = self.strat.on_tick(inst, st, p, ev[0])
                if sig:
                    self._arbitrate(self._filter_conflicts(inst, [sig]), ev[0])
        elif k == B:
            st.bar_event(ev[3], *ev[5:10])
        else:
            self._control(inst, st, ev[5], ev)

    def _sequence(self, inst, seq, tid, t):
        """Doublons écartés ; trou de séquence = flux bloqué jusqu'à réparation, resynchronisation ou nouvelle séance."""
        st = self.states[inst]
        if tid is not None:
            if tid in self.seen[inst]:
                st.issue("doublon")
                return False
            self.seen[inst].add(tid)
        if seq is None:
            return True
        last = self.seq[inst]
        if last is None or seq == last + 1:
            self.seq[inst] = seq
        elif seq <= last:
            st.issue("séquence hors ordre")
            if seq in st.lost:
                st.lost.discard(seq)
                if not st.lost and st.seq_gap:      # tous les messages manquants sont arrivés
                    st.partial.clear()
                    self._control(inst, st, "repaired")
            return tid is not None
        else:
            st.issue("trou de séquence", seq - last - 1)
            self.seq[inst] = seq
            st.missing(last + 1, seq - 1, t)
            if st.status == "ok":
                st.status = "gap"
                self.log("FLUX", inst, f"Trou de {seq - last - 1} message(s) : nouvelles entrées bloquées", manquants=seq - last - 1)
                self._cancel_intents(inst, "trou de données")
        return True

    def quiet(self, inst, t=None):
        """Silence au-delà du seuil : « calme » si un autre actif reçoit encore, « muet » si plus aucun ne reçoit. None sinon."""
        t = self.now if t is None else t
        seen = {i: max(x for x in (s.q_recv, s.last_recv, 0) if x is not None) for i, s in self.states.items()}
        late = lambda i: not seen[i] or t - seen[i] > self.cfg[i].feed_alert * 1_000_000
        if not late(inst):
            return None
        return "calme" if any(not late(i) for i in self.states if i != inst) else "muet"

    def _control(self, inst, st, cmd, ev=()):
        if cmd == "disconnect":
            st.status = "disconnected"
            self.log("FLUX", inst, "Déconnexion : entrées bloquées, protections conservées")
            self._cancel_intents(inst, "flux déconnecté")
        elif cmd == "hole":                          # trou prouvé dans un fichier : rien ne viendra le combler avant la séance suivante
            a, n = ev[6:8]
            st.issue("trou de séquence", n)
            st.incomplete(a, ev[3])
            st.seq_gap = True
            if st.status == "ok":
                st.status = "gap"
                self.log("FLUX", inst, f"Trou de {n} message(s) dans le fichier : nouvelles entrées bloquées jusqu'à la séance suivante", manquants=n)
                self._cancel_intents(inst, "trou de données")
        elif cmd == "gap":
            st.status = "gap"
            self._cancel_intents(inst, "trou de données")
        elif cmd == "repaired":
            st.status, st.seq_gap = "ok", False
            self.strat.reset(inst)
            self.log("FLUX", inst, "Trou réparé, tous les messages manquants sont arrivés : entrées de nouveau possibles sur nouvelle confirmation")
        elif cmd == "resync":
            st.lost.clear()
            st.seq_gap = False
            self.catchup[inst] = True
            if st.cur:
                while st.next_close + MIN + GRACE <= self.now and st.next_close < st.cur.w.end:
                    st.close_minute(tradable=False)
            self.catchup[inst] = False
            st.status = "ok"
            self.strat.reset(inst)
            self.log("FLUX", inst, "Flux resynchronisé et vérifié : entrées de nouveau possibles sur nouvelle confirmation")

    def advance(self, t):
        """Traite toutes les échéances <= t avant l'événement suivant, y compris sans aucun tick."""
        if self.next_min is None:
            self._start_clock(t)
        while True:
            act = self.active
            nxt = self.next_min
            if act or any(self.macro_blocked.values()):
                if self.next_sec is None:
                    self.next_sec = (self.now // SEC + 1) * SEC
                nxt = min(nxt, self.next_sec)
            else:
                self.next_sec = None
            m = self.macro.next_message()
            nxt = min(nxt, m)
            if nxt > t:
                break
            if act:
                self._exec_due(nxt)
            self.now = max(self.now, nxt)
            if nxt == m:
                for e, kind in self.macro.advance(nxt):
                    self._on_macro(e, kind)
            elif nxt == self.next_min:
                self.next_min += MIN
                self._minute(nxt - GRACE)
                if not self.active and all(s.cur is None for s in self.states.values()) and t - nxt > 2 * MIN:
                    self._start_clock(t)
            else:
                self.next_sec += SEC
                self._second(nxt)
        if self.active:
            self._exec_due(t)
        if t > self.now:
            self.now = t

    def _start_clock(self, t):
        base = (t - GRACE) // MIN * MIN
        self.next_min = base + MIN + GRACE
        self.now = max(self.now, min(t, base + GRACE) if self.now else base)
        self._sessions(base)

    def _exec_due(self, t):
        for i in self.states:
            if self.broker.work[i]:
                self.broker.on_time(t, i)

    def _sessions(self, tm):
        d = ny_date(tm)
        if self.risk.roll_day(tm, self.equity()):
            self.log("RISQUE", None, f"Nouvelle journée de risque {ny_date(tm):%d/%m/%Y}")
        for i, st in self.states.items():
            w = self.windows.get((i, d))
            if (i, d) not in self.windows:
                w = self.windows[(i, d)] = self.calendar.window(d, self.cfg[i])
            if w and st.cur is None and w.start - MIN <= tm < w.end and not (st.sessions and st.sessions[-1].day == d):
                if st.status == "gap" and st.seq_gap:        # la séance du trou reste incomplète ; la suivante repart d'une séquence vérifiée dès son premier message
                    st.status, st.seq_gap, self.seq[i] = "ok", False, None
                    st.lost.clear()
                    self.log("FLUX", i, "Nouvelle séance : nouvelle séquence vérifiée. La séance du trou reste marquée incomplète et sort des références du RVOL.")
                st.open_session(w)
                self.strat.new_session(i)
                self.seen[i] = set()

    # --- cadences -------------------------------------------------------------------------------
    def _minute(self, tm):
        """tm : fin de la minute close. Ordre : clôtures, sorties, signaux, arbitrage."""
        self._sessions(tm)
        self._alerts(tm)
        self._macro_check(tm)
        fresh = {}
        for i, st in self.states.items():
            if st.cur is None:
                continue
            if st.status == "disconnected":
                continue
            ok = st.status == "ok"
            while st.next_close + MIN <= tm and st.next_close < st.cur.w.end:
                fresh[i] = st.close_minute(tradable=ok)
        for i in fresh:
            for tr in [x for x in self.trades.values() if x.inst == i]:
                self._exit_on_close(tr, self.states[i], fresh[i])
        cand = []
        if self.trading:
            for i, b in fresh.items():
                sigs = self.strat.step(i, self.states[i], b)
                cand += self._filter_conflicts(i, sigs)
                self._decision(i, b, tm)
            self._arbitrate(cand, tm)
        for i, st in self.states.items():
            if st.cur and tm >= st.cur.w.end:
                if st.status == "disconnected":
                    st.issue("séance incomplète")
                st.close_session()
                self.strat.new_session(i)
        if self.active:
            self._second(tm)
        if fresh:
            eq = self.equity()
            self.equity_curve.append((tm, eq))
            self._limits(eq)
        for h in self.hooks:
            h(self, tm, fresh)
        if self.pending_doc:
            self._apply_doc()

    def _minor(self, e) -> bool:
        """Annonce secondaire pour tous les actifs, liste personnelle comprise."""
        return all(e.level(c) == "low" for c in self.cfg.values())

    def _alerts(self, tm):
        """Alertes locales à T-30, T-10 et T-1 minute. Information seulement."""
        for e in self.macro.events.values():
            if self._minor(e) or e.scheduled is None or e.status in ("annulé", "publié", "révisé"):
                continue
            if e.precision == "jour":                         # aucun compte à rebours vers une heure inconnue
                if ny_date(tm) == ny_date(e.scheduled) and e.event_id not in self.told:
                    self.told.add(e.event_id)
                    self.log("ALERTE", None, f"{e.title} attendu aujourd'hui, heure inconnue", event=e.event_id, minutes=None)
                continue
            for m in (30, 10, 1):
                if tm <= e.scheduled - m * MIN < tm + MIN:
                    self.log("ALERTE", None, f"{e.title} dans {m} minute{'s' if m > 1 else ''}" + (" environ" if e.precision == "approximatif" else ""), event=e.event_id, minutes=m)

    def _second(self, t):
        self._macro_check(t)
        for k, p in list(self.proposals.items()):
            if t >= p["expires"]:
                self.proposals.pop(k)
                p["signal"].status, p["signal"].reason = "expiré", "proposition périmée"
                self.log("ETAT", p["signal"].inst, "Proposition périmée", signal=k)
        for k, x in list(self.intents.items()):              # entrée non exécutée : un contrôle obligatoire perdu l'annule
            o = x["order"]
            if o.status in ("soumis", "accepté") or o.waiting:
                bad = next((g for g in self.gates(x["inst"], x["signal"].bar_start) if g["mandatory"] and not g["ok"]), None)
                if bad:
                    why = f"blocage apparu : {bad['label']} {bad['value']}, exigé {bad['threshold']} {bad['unit']}".strip()
                    self.broker.cancel(o, why)
                    self._end_intent(k, "annulé", why)
        for i, st in self.states.items():
            w = st.cur.w if st.cur else self.windows.get((i, ny_date(t)))
            if w and t >= w.last_entry:
                self._cancel_intents(i, "fin de la fenêtre d'entrée")
            for tr in [x for x in self.trades.values() if x.inst == i]:
                if w and t >= w.flat:
                    self.request_exit(tr, "clôture forcée de fin de fenêtre")
                elif tr.entry_qty and (tr.mode == "scalping" or (tr.mode == "hybrid" and not tr.tp1_done)) and t >= tr.t_open + tr.rules["scalp_time_min"] * MIN:
                    self.request_exit(tr, "durée maximale du scalp")
        if self.trades:
            self._limits()

    # --- macro ----------------------------------------------------------------------------------
    def _on_macro(self, e, kind):
        txt = {"schedule": "programmée", "release": "publication reçue", "consensus": "consensus reçu", "revision": "révision", "cancel": "annulée",
               "postpone": "reportée", "conference_end": "conférence terminée", "manual_clear": "levée manuelle"}.get(kind, kind)
        if self.n_events or kind not in ("schedule", "consensus"):     # le programme connu avant la séance n'encombre pas le journal
            self.log("MACRO", None, f"{e.title} : {txt}", event=e.event_id, kind=kind)
        if kind == "release":
            if e.version_released == e.version and not self._minor(e):
                c, u = e.frozen_consensus(), " %" if e.unit == "%" else ""
                self.log("ALERTE", None, f"{e.title} : {'communiqué' if e.first_value is None else f'{e.first_value:g}{u}'} reçu, attendu {'N/D' if c is None else f'{c[1]:g}{u}'}", event=e.event_id, minutes=0)
            for i in e.instruments:
                if i in self.states:
                    self.states[i].event_time = -(-self.now // MIN) * MIN
        self._macro_check(self.now)

    def _macro_check(self, t):
        for i in self.states:
            s = self.macro.status(i, t, self.cfg[i])
            if s["blocked"] and not self.macro_blocked[i]:
                self.macro_blocked[i] = True
                self.log("MACRO", i, f"Suspension des entrées : {s['reason']}", until=s["until"], event=s["events"])
                self._cancel_intents(i, "suspension macro")
                self.strat.reset(i)
                if self.cfg[i].macro_flat_before:
                    for tr in [x for x in self.trades.values() if x.inst == i]:
                        self.request_exit(tr, "clôture préventive avant annonce")
            elif not s["blocked"] and self.macro_blocked[i]:
                self.macro_blocked[i] = False
                self.block_end[i] = t
                self.strat.reset(i)
                self.log("MACRO", i, "Fin de suspension : nouvelle confirmation exigée sur une barre entièrement postérieure")

    # --- conditions obligatoires ----------------------------------------------------------------
    def gates(self, inst, bar_start=None, t=None) -> list[dict]:
        t = self.now if t is None else t
        st, c = self.states[inst], self.cfg[inst]
        w = st.cur.w if st.cur else None
        age = None if st.q_recv is None else (t - st.q_recv) / SEC
        last = max(x for x in (st.q_recv, st.last_recv, 0) if x is not None)
        sil = (t - last) / SEC if last else None
        ms = self.macro.status(inst, t, c)
        b = st.cur.minutes[-1] if st.cur and st.cur.minutes else None
        covs = [m.cov for m in st.cur.minutes[-3:]] if st.cur else []
        cov = min([x for x in covs if x is not None], default=None)
        so = self.spread_ok_since[inst]
        need = self.block_end[inst] and t - self.block_end[inst] < 30 * MIN
        P = st.spec.price
        blind = not self.macro_known and c.macro_filter != "off"
        G = [cond("enabled", "Actif négocié", "oui" if c.enabled else "non", "oui", c.enabled, action="Actif analysé seulement : l'activer dans l'atelier de stratégie.", param="enabled"),
             cond("auto", "Contrat et calendrier vérifiés", self.block_auto.get(inst, st.contract_id), "admissible", inst not in self.block_auto, action=self.block_auto.get(inst, "")),
             cond("session", "Fenêtre d'entrée", hm(t), f"{hm(w.first_entry)} à {hm(w.last_entry)}" if w else "séance fermée", w and w.first_entry <= t < w.last_entry, "New York", "Hors de la fenêtre d'entrée."),
             cond("feed", "État du flux", {"ok": "continu", "gap": "trou non réparé", "disconnected": "déconnecté"}[st.status], "continu", st.status == "ok", action="Attendre la resynchronisation vérifiée."),
             cond("silence", "Dernier message", None if sil is None else round(max(0, sil), 1), f"<= {c.feed_alert:g}", sil is not None and sil <= c.feed_alert, "s", {"calme": "Actif calme : les autres reçoivent. Aucune entrée sans donnée récente.", "muet": "Aucun actif ne reçoit : connexion ou source à vérifier."}.get(self.quiet(inst, t), "Donnée périmée : aucune nouvelle entrée."), param="feed_alert"),
             cond("quote", "Âge de la cotation", None if age is None else round(max(0, age), 1), f"<= {c.quote_max_age:g}", age is not None and age <= c.quote_max_age, "s", "Attendre une cotation récente.", param="quote_max_age"),
             cond("spread", "Spread", st.spread, f"<= {c.spread_max}", st.spread is not None and st.spread <= c.spread_max, "ticks", "Prochaine vérification à la prochaine cotation.", param="spread_max"),
             cond("signed", "Agresseurs fournis par la source", "signés" if st.signed and not st.estimated else "estimés" if st.estimated else "absents", "signés", (st.signed and not st.estimated) or (st.estimated and c.allow_estimated), action="Le mode strict exige des transactions signées. Les bougies seules ne suffisent pas."),
             cond("coverage", "Couverture du delta (3 barres)", None if cov is None else round(cov, 1), f">= {c.coverage_min:g}", cov is not None and cov >= c.coverage_min, "%", "Trop de volume sans agresseur connu.", param="coverage_min"),
             cond("warm", "Préchauffage (ATR, RVOL)", f"ATR {'ok' if st.atr[5].value else 'N/D'}, RVOL {len(st.ref_days)} séances", ">= 10 séances", st.atr[5].value and st.atr[1].value and len(st.ref_days) >= 10, action="Charger davantage de séances de référence."),
             cond("macro", "Calendrier économique", "aucun calendrier pour ce jeu" if blind else ms["reason"] or "aucune suspension", "aucune suspension", not ms["blocked"] and not blind,
                  action="Importer le calendrier de ce jeu, ou désactiver le filtre dans l'atelier pour une comparaison explicite." if blind else ("Reprise à " + hm(ms["until"]) + " New York au plus tôt.") if ms["until"] else "Reprise après réception et délai de prudence.", param="macro_filter")]
        if need:
            fresh = bar_start is None or bar_start >= self.block_end[inst]
            okS = so is not None and t - so >= c.macro_spread_ok_s * SEC
            G.append(cond("resume", "Reprise après annonce", f"spread conforme {0 if so is None else (t - so) // SEC} s", f">= {c.macro_spread_ok_s} s et barre postérieure", okS and fresh, action="Attendre un spread stable et une barre entièrement postérieure au blocage."))
        return G

    def _filter_conflicts(self, inst, sigs):
        for s in sigs:
            self.signals.append(s)
        ok = [s for s in sigs if s.status == "détecté"]
        if len({s.side for s in ok}) > 1:
            for s in ok:
                s.status, s.reason = "refusé", "signaux acheteur et vendeur simultanés"
            ok = []
        elif len(ok) > 1:
            keep = next(s for s in ok if s.strat == "A") if any(s.strat == "A" for s in ok) else ok[0]
            for s in ok:
                if s is not keep:
                    s.status, s.reason = "refusé", "priorité à la stratégie A"
            ok = [keep]
        for s in sigs:
            if s.status == "refusé":
                self._log_refusal(s)
        return ok

    def _log_refusal(self, s):
        self.log("REFUS", s.inst, f"Signal {'acheteur' if s.side > 0 else 'vendeur'} refusé : {s.reason}", signal=s.signal_id, side=s.side, conditions=s.conds, refus="signal")

    def _arbitrate(self, cand, t):
        for s in cand:
            st, c = self.states[s.inst], self.cfg[s.inst]
            sp = max(0, st.spread or 0)
            s.unit_cents = unit_risk_cents(st.spec, s.dist, 2 * c.slippage, c.fee_side_cents, sp)
            s.cost_ratio = (s.unit_cents - s.dist * st.spec.tick_cents) / (s.dist * st.spec.tick_cents)
        cand.sort(key=lambda s: (s.cost_ratio, ROOTS.index(s.inst)))
        if len(cand) > 1:
            self.log("RISQUE", None, "Signaux simultanés classés par coût / risque : " + ", ".join(f"{s.inst} {s.cost_ratio:.0%}" for s in cand))
        for s in cand:
            self._consider(s, t)

    def _consider(self, s, t):
        st, c = self.states[s.inst], self.cfg[s.inst]
        if self.isolated:
            # Étude des sorties : mêmes signaux, aucune contrainte de portefeuille ; la qualité du flux reste exigée.
            G = self.gates(s.inst, s.bar_start)
            s.conds = s.conds + G
            bad = next((g for g in G if not g["ok"]), None)
            if bad:
                return self._refuse(s, bad)
            s.qty = self.iso_qty
            return self._place(s, t, s.qty * s.unit_cents)
        G = self.gates(s.inst, s.bar_start) + self.risk.blocks(s.inst, t, [x.inst for x in self.trades.values()], [x["inst"] for x in self.intents.values()])
        if not self.running or self.paused or self.killed:
            G.append(cond("bot", "État du bot", "arrêt d'urgence" if self.killed else "pause" if self.paused else "non démarré", "actif", False, action="Démarrer ou reprendre le bot."))
        bud = self.budget()
        used = sum(r["margin"] for r in self.risk.s.reservations.values()) + sum(x.open_qty * self.cfg[x.inst].margin_cents for x in self.trades.values())
        q = size(bud["budget"], s.unit_cents, c.max_contracts, self.equity() - used, c.margin_cents)
        G.append(cond("size", "Quantité admissible", q, ">= 1", q >= 1, "contrats", f"Risque unitaire {s.unit_cents / 100:.2f} USD supérieur au budget disponible {max(0, bud['budget']) / 100:.2f} USD.", param="risk_trade_pct"))
        s.conds, s.qty = s.conds + G, q
        s_bud = bud["budget"]
        bad = next((g for g in G if not g["ok"]), None)
        if bad:
            return self._refuse(s, bad)
        if self.policy == "observation":
            s.status, s.reason = "observé", "politique Observation : aucun ordre"
            self.log("SIGNAL", s.inst, f"Signal {'acheteur' if s.side > 0 else 'vendeur'} observé, stratégie {s.strat}, sans ordre", signal=s.signal_id, side=s.side, conditions=s.conds)
        elif self.policy == "assisted":
            s.status = "proposé"
            self.proposals[s.signal_id] = {"signal": s, "expires": t + c.entry_valid_min * MIN, "budget": s_bud, "inst": s.inst}
            self.log("SIGNAL", s.inst, f"Proposition : {'achat' if s.side > 0 else 'vente'} stop {q} à {st.spec.price(s.trigger):.2f}, stratégie {s.strat}, confirmation requise", signal=s.signal_id, side=s.side, conditions=s.conds)
        else:
            self._place(s, t, s_bud)

    def _refuse(self, s, bad):
        s.status, s.reason = "refusé", f"{bad['label']} : {bad['value']} (exigé {bad['threshold']} {bad['unit']})".strip()
        self._log_refusal(s)

    def confirm(self, signal_id):
        """Mode assisté : revérifie tous les contrôles au moment de la confirmation."""
        p = self.proposals.pop(signal_id, None)
        if p is None:
            return False, "Proposition périmée ou inconnue"
        s = p["signal"]
        G = self.gates(s.inst, s.bar_start) + self.risk.blocks(s.inst, self.now, [x.inst for x in self.trades.values()], [x["inst"] for x in self.intents.values()])
        st = self.states[s.inst]
        if st.last is not None and s.side * (st.last - s.trigger) >= 0:
            G.append(cond("late", "Prix déjà au-delà du déclenchement", st.last, s.trigger, False, action="Proposition périmée."))
        bad = next((g for g in G if not g["ok"]), None)
        if bad or self.paused or self.killed:
            self._refuse(s, bad or cond("bot", "État du bot", "suspendu", "actif", False))
            return False, s.reason
        self._place(s, self.now, p["budget"], expires=p["expires"])
        return True, "Ordre simulé placé"

    def _place(self, s, t, budget, expires=None):
        c, st = self.cfg[s.inst], self.states[s.inst]
        iid = "I:" + s.signal_id
        if iid in self.intents:
            return
        cents = s.qty * s.unit_cents
        self.risk.reserve(iid, s.inst, cents, s.qty * c.margin_cents)
        now = self.now
        o = self.broker.submit(order_id="O:" + s.signal_id + ":E", inst=s.inst, role="entry", side=s.side, typ="stop", qty=s.qty, px=s.trigger, t_submit=now,
                               t_active=now + c.latency_ms * 1000, t_expire=expires or t + c.entry_valid_min * MIN, intent_id=iid)
        if o.status == "rejeté":
            self.risk.release(iid)
            return self._refuse(s, cond("order", "Ordre simulé", "rejeté", "accepté", False, action=o.reason))
        self.intents[iid] = {"inst": s.inst, "signal": s, "order": o, "budget": budget, "cents": cents}
        s.status = "ordre en attente"
        self.log("SIGNAL", s.inst, f"{'Achat' if s.side > 0 else 'Vente'} stop {s.qty} à {st.spec.price(s.trigger):.2f}, stop {st.spec.price(s.stop):.2f}, risque {cents / 100:.2f} USD, stratégie {s.strat}",
                 signal=s.signal_id, side=s.side, conditions=s.conds, qty=s.qty)

    def _cancel_intents(self, inst, why):
        for k, x in list(self.intents.items()):
            if x["inst"] == inst or inst is None:
                self.broker.cancel(x["order"], why)
                self._end_intent(k, "annulé", why)
        for k, p in list(self.proposals.items()):
            if p["inst"] == inst or inst is None:
                self.proposals.pop(k)
                p["signal"].status, p["signal"].reason = "annulé", why

    def _end_intent(self, iid, status, why):
        x = self.intents.pop(iid, None)
        self.risk.release(iid)
        if x and x["signal"].status == "ordre en attente":
            x["signal"].status, x["signal"].reason = status, why
            self.log("REFUS", x["inst"], f"Intention {status}e : {why}", signal=x["signal"].signal_id, conditions=x["signal"].conds, refus="intention")

    def on_order_done(self, o):
        if o.role == "entry" and o.intent_id in self.intents:
            self._end_intent(o.intent_id, "expiré", "stop d'entrée non atteint dans le délai")

    # --- prix -----------------------------------------------------------------------------------
    def _on_price(self, inst, st, p, q):
        now = self.now
        for k, x in list(self.intents.items()):
            s = x["signal"]
            if x["inst"] == inst and x["order"].status in ("soumis", "accepté") and s.side * (p - s.invalid) < 0:
                self.broker.cancel(x["order"], "creux d'invalidation cassé" if s.side > 0 else "sommet d'invalidation cassé")
                self._end_intent(k, "annulé", "niveau d'invalidation franchi avant le déclenchement")
        for tr in list(self.trades.values()):
            if tr.inst != inst or not tr.entry_qty:
                continue
            f = tr.side * (p - tr.avg)
            if f > tr.mfe:
                tr.mfe = f
            elif -f > tr.mae:
                tr.mae = -f
            if tr.hwm is None or tr.side * (p - tr.hwm) > 0:
                tr.hwm = p
            if not tr.trail_on and tr.mode != "scalping" and f >= tr.rules["trail_start_r"] * tr.r_ticks > 0:
                tr.trail_on = True
                self.log("ETAT", inst, f"Stop suiveur activé à +{tr.rules['trail_start_r']:g} R", trade=tr.trade_id)
            if tr.label == "conditionnel" and not tr.tp1_done and f >= tr.r_ticks:
                tr.tp1_done = True
                if not self._continuation(tr, st):
                    self.request_exit(tr, "TP1 atteint sans confirmation de continuation")
        self.broker.on_trade(now, inst, p, q)
        self._watch(inst)

    def _watch(self, inst):
        if self.trades:
            self._limits()

    # --- exécutions -----------------------------------------------------------------------------
    def allowed_qty(self, o, q):
        if o.role == "entry":
            return q
        tr = self.trades.get(o.trade_id)
        return min(q, tr.open_qty) if tr else 0

    def on_fill(self, o, t, px, q):
        st, c = self.states[o.inst], self.cfg[o.inst]
        self.now = max(self.now, t)
        self.log("EXEC", o.inst, f"{'Achat' if o.side > 0 else 'Vente'} {q} à {st.spec.price(px):.2f}, ordre {ROLE[o.role]}", exec_id=f"{o.order_id}:F{len(o.fills)}", order=o.order_id, px=px, qty=q, role=o.role, side=o.side, fee=q * c.fee_side_cents, trade=o.trade_id or ("T:" + self.intents[o.intent_id]["signal"].signal_id if o.intent_id in self.intents else None))
        if o.role == "entry":
            self._entry_fill(o, st, c, t, px, q)
        else:
            self._exit_fill(o, st, c, t, px, q)

    def _entry_fill(self, o, st, c, t, px, q):
        x = self.intents[o.intent_id]
        s = x["signal"]
        tid = "T:" + s.signal_id
        tr = self.trades.get(tid)
        if tr is None:
            mode = self.exit_mode or c.exit_mode
            tr = self.trades[tid] = Trade(tid, o.inst, s.side, s.strat, mode, self.version, s.signal_id, s.stop, s.stop, s.trigger, s.qty, x["budget"], st.spec.tick_cents, t_open=t)
            tr.entry_reason = f"Stratégie {s.strat}, {NIV.get(s.level, s.level)}, confirmation à {hm(s.t)} New York"
            tr.conditions = s.conds
            tr.rules = {k: c[k] for k in EXIT_RULES}
            s.status, s.trade_id = "exécuté", tid
            self.risk.s.entries += 1
            self.risk.s.entries_inst[o.inst] = self.risk.s.entries_inst.get(o.inst, 0) + 1
        tr.entry_qty += q
        tr.entry_sum += px * q
        tr.entries.append((t, px, q))
        tr.fees += q * c.fee_side_cents
        tr.slip_ticks += tr.side * (px - tr.trigger) * q
        tr.spread_ticks += (st.spread or 0) * q
        tr.r_ticks = tr.side * (tr.avg - tr.stop0)
        tr.risk_cents = tr.entry_qty * unit_risk_cents(st.spec, tr.r_ticks, c.slippage, c.fee_side_cents, 0)
        tr.hwm = px if tr.hwm is None else tr.hwm
        if o.rem == 0:
            self._end_intent(o.intent_id, "exécuté", "")
        else:
            r = self.risk.s.reservations.get(o.intent_id)
            if r:
                r["cents"], r["margin"] = o.rem * s.unit_cents, o.rem * c.margin_cents
        self._protect(tr, t)
        # Dépassement de budget dû à un écart d'exécution
        if tr.r_ticks <= 0:
            self._cancel_rest(tr, o)
            self.request_exit(tr, "exécution au-delà du stop initial")
        elif tr.risk_cents > tr.budget_cents + 1e-6 and not self.isolated:
            self._cancel_rest(tr, o)
            keep = int(tr.budget_cents // (tr.risk_cents / tr.entry_qty))
            cut = tr.open_qty - keep
            self.log("RISQUE", o.inst, f"Écart d'exécution : risque réel {tr.risk_cents / 100:.2f} USD pour un budget de {tr.budget_cents / 100:.2f} USD, réduction de {cut}", trade=tid)
            if cut > 0:
                self._market(tr, cut, "reduce", "réduction après dépassement du budget")

    def _cancel_rest(self, tr, o):
        if o.live and o.rem:
            self.broker.cancel(o, "reliquat annulé")
        self._end_intent(o.intent_id, "exécuté", "")

    def _children(self, tr, *roles):
        return [o for o in self.broker.work[tr.inst] if o.trade_id == tr.trade_id and (not roles or o.role in roles)]

    def _protect(self, tr, t):
        """Protection attachée : couvre exactement la quantité exécutée, objectifs recalculés."""
        for o in self._children(tr, "tp1", "tp2", "tp3"):
            self.broker.cancel(o, "recalcul après exécution")
        st = self._children(tr, "stop")
        n = len(tr.entries)
        if st:
            self.broker.replace(st[0], qty=tr.open_qty)
        else:
            self.broker.submit(order_id=f"{tr.trade_id}:SL", inst=tr.inst, role="stop", side=-tr.side, typ="stop", qty=tr.open_qty, px=tr.stop, t_submit=t, t_active=t, trade_id=tr.trade_id)
        c = Eff(tr.rules)
        lots = split_lots(tr.mode, tr.entry_qty, c)
        if tr.mode == "hybrid" and tr.entry_qty == 1:
            tr.label = "conditionnel" if c.hyb_single == "conditional" else "hybride réduit à un scalp"
            if tr.label == "conditionnel":
                lots = [("tp3", c.hyb_tp3_r, 1)]
        for role, r, q in lots:
            if tr.r_ticks > 0:
                self.broker.submit(order_id=f"{tr.trade_id}:{role}:{n}", inst=tr.inst, role=role, side=-tr.side, typ="limit", qty=q, px=tr.target(r), t_submit=t, t_active=t, trade_id=tr.trade_id)

    def _exit_fill(self, o, st, c, t, px, q):
        tr = self.trades[o.trade_id]
        why = o.reason or {"stop": "stop", "tp1": "objectif TP1", "tp2": "objectif TP2", "tp3": "objectif final"}.get(o.role, o.role)
        tr.exit_qty += q
        tr.exit_sum += px * q
        tr.fees += q * c.fee_side_cents
        tr.exits.append((t, o.role, px, q, why))
        if o.typ != "limit":
            tr.slip_ticks += (c.slippage) * q
        for k, x in list(self.intents.items()):
            if x["signal"].trade_id == tr.trade_id:
                self.broker.cancel(x["order"], "sortie en cours")
                self._end_intent(k, "exécuté", "")
        if tr.open_qty == 0:
            return self._close(tr, t, why)
        for s in self._children(tr, "stop"):
            if s is not o:
                self.broker.replace(s, qty=tr.open_qty)
        if o.role == "tp1" and o.rem == 0 and tr.mode == "hybrid":
            tr.tp1_done = True
            if not self._continuation(tr, st):
                self.request_exit(tr, "continuation non confirmée après TP1")

    def _continuation(self, tr, st) -> bool:
        c, b5 = Eff(tr.rules), st.last_tf(5)
        m = st.cur.minutes[-1] if st.cur and st.cur.minutes else None
        return bool(b5 and m and b5.S is not None and tr.side * (b5.c - b5.vwap) > 0 and tr.side * b5.S > 0
                    and m.rvol_cum is not None and m.rvol_cum >= c.rvol_cum_min and m.d3 is not None and tr.side * m.d3 > 0)

    def _exit_on_close(self, tr, st, b):
        if not tr.entry_qty:
            return
        c = Eff(tr.rules)
        if tr.mode == "scalping" or (tr.mode == "hybrid" and not tr.tp1_done):
            if b.start >= tr.t_open - MIN and tr.side * (b.c - b.vwap) < 0 and b.d3 is not None and tr.side * b.d3 <= -c.d3_min:
                return self.request_exit(tr, "clôture 1 min opposée au VWAP avec D3 contraire")
        b5 = st.last_tf(5)
        if b5 and b5.end == b.end and tr.mode != "scalping":
            if tr.mode == "hybrid" and tr.tp1_done and not self._continuation(tr, st):
                return self.request_exit(tr, "continuation perdue à la clôture 5 min")
            if tr.trail_on and b5.atr:
                raw = tr.hwm - tr.side * c.trail_atr5 * b5.atr
                ns = int(raw // 1) if tr.side > 0 else -int(-raw // 1)
                if tr.side * (ns - tr.stop) > 0:           # jamais de recul
                    tr.stop = ns
                    for o in self._children(tr, "stop"):
                        if o.t_exec is None:
                            self.broker.replace(o, px=ns)
                    self.log("ORDRE", tr.inst, f"Stop suiveur relevé à {st.spec.price(ns):.2f}" if tr.side > 0 else f"Stop suiveur abaissé à {st.spec.price(ns):.2f}", trade=tr.trade_id, px=ns)
                    if tr.side * (st.last - ns) <= 0:
                        self.request_exit(tr, "protection suiveuse déjà franchie")

    def _market(self, tr, q, role, why):
        n = sum(1 for o in self.broker.orders.values() if o.trade_id == tr.trade_id and o.role in ("exit", "reduce"))
        o = self.broker.submit(order_id=f"{tr.trade_id}:{role}:{n}", inst=tr.inst, role=role, side=-tr.side, typ="market", qty=q, px=None, t_submit=self.now,
                               t_active=self.now + self.cfg[tr.inst].latency_ms * 1000, trade_id=tr.trade_id)
        o.reason = why
        return o

    def request_exit(self, tr, why):
        """Demande de sortie : ne vaut pas position à plat. Idempotent ; le stop reste en place jusqu'à confirmation."""
        if tr.open_qty <= 0 or self._children(tr, "exit"):
            return
        for s in self._children(tr, "stop"):
            if s.t_exec is not None and not s.waiting:
                return                                      # le stop est déjà en cours d'exécution
        for o in self._children(tr, "tp1", "tp2", "tp3", "reduce"):
            self.broker.cancel(o, "remplacé par une sortie totale")
        self._market(tr, tr.open_qty, "exit", why)

    def _close(self, tr, t, why):
        for o in self._children(tr):
            self.broker.cancel(o, "position soldée")
        tr.t_close, tr.exit_reason = t, why
        net = tr.net_cents()
        self.closed_net += net
        self.trades.pop(tr.trade_id)
        self.closed.append(tr)
        self.risk.on_closed(tr.inst, net, t)
        self.log("TRADE", tr.inst, f"Trade soldé : {net / 100:+.2f} USD net ({why})", trade=tr.trade_id, net=net)
        self._limits()                                      # franchissement par la clôture elle-même : aucun ordre d'entrée ne survit
        if self.risk.s.locked and not self.isolated:
            self._cancel_intents(None, self.risk.s.lock_reason)

    # --- portefeuille ---------------------------------------------------------------------------
    def liq(self, tr):
        st = self.states[tr.inst]
        p = st.bid if tr.side > 0 else st.ask
        return p if p is not None else st.last

    def equity(self) -> int:
        e = self.start_equity + self.closed_net
        for tr in self.trades.values():
            if tr.entry_qty:
                e += tr.net_cents(self.liq(tr), self.cfg[tr.inst].fee_side_cents)
        return e

    def open_risk(self) -> float:
        r = 0.0
        for tr in self.trades.values():
            if tr.entry_qty:
                c = self.cfg[tr.inst]
                r += tr.open_qty * max(0, tr.side * (tr.avg - tr.stop) * tr.tick_cents + c.slippage * tr.tick_cents + 2 * c.fee_side_cents)
        return r

    def to_stop(self) -> float:
        """Perte encore possible si tous les stops sont touchés, depuis le prix de liquidation. Les frais de sortie sont déjà déduits de la valeur liquidative."""
        return sum(tr.open_qty * max(0, tr.side * (self.liq(tr) - tr.stop) + self.cfg[tr.inst].slippage) * tr.tick_cents for tr in self.trades.values() if tr.entry_qty)

    def budget(self) -> dict:
        return self.risk.budget(self.equity(), self.open_risk(), self.to_stop())

    def _limits(self, eq=None):
        """Perte journalière, contrôlée à chaque prix et à chaque clôture. Jamais dans l'étude isolée des sorties : mêmes entrées de référence pour les trois styles."""
        if not self.isolated and self.risk.check_daily(self.equity() if eq is None else eq):
            self._daily_stop()

    def _daily_stop(self):
        self.log("RISQUE", None, f"{self.risk.s.lock_reason} : entrées bloquées, clôture demandée")
        self._cancel_intents(None, "limite journalière")
        for tr in list(self.trades.values()):
            self.request_exit(tr, "limite journalière")

    # --- commandes ------------------------------------------------------------------------------
    def command(self, name, **kw):
        if name == "start":
            self.running, self.paused = True, False
            self.log("ETAT", None, "Bot de simulation démarré")
        elif name == "pause":
            self.paused = True
            self._cancel_intents(None, "pause demandée")
            self.log("ETAT", None, "Pause : nouvelles entrées interdites, positions toujours gérées")
        elif name == "resume":
            if self.killed:
                return False, "Arrêt d'urgence actif : réconcilier avant de reprendre"
            self.running, self.paused = True, False
            self.log("ETAT", None, "Reprise du bot")
        elif name == "kill":
            first = not self.killed
            self.killed = True
            self._cancel_intents(None, "arrêt d'urgence")
            for tr in list(self.trades.values()):
                self.request_exit(tr, "arrêt d'urgence")
            if first:
                self.log("ETAT", None, "ARRÊT D'URGENCE : entrées bloquées, clôture demandée pour toutes les positions")
        elif name == "reconcile":
            pb = self.reconcile()
            if pb:
                return False, " ; ".join(pb)
            self.killed = False
            self.paused = True
            self.log("ETAT", None, "Réconciliation cohérente : bot réarmé en pause")
        elif name == "policy":
            self.policy = kw["policy"]
            self.log("ETAT", None, f"Politique de décision : {self.policy}")
        elif name == "confirm":
            return self.confirm(kw["signal_id"])
        elif name == "comment":
            for tr in [*self.trades.values(), *self.closed]:
                if tr.trade_id == kw["trade_id"]:
                    tr.comment = kw["comment"]
        elif name == "config":
            self.pending_doc = kw["doc"]
            self._urgent_risk(kw["doc"])
        elif name == "macro":
            self._on_macro(*self.macro.receive(self.now, kw["event_id"], kw["kind"], kw.get("data", {})))
        return True, "ok"

    def _urgent_risk(self, doc):
        """Un durcissement du risque s'applique tout de suite ; le reste au prochain cycle."""
        for i in self.cfg:
            n = effective(doc, i)
            for k in ("risk_trade_pct", "risk_open_pct", "daily_loss_pct", "max_entries_day", "max_entries_inst", "max_positions", "max_contracts", "max_consec_losses"):
                if n[k] < self.cfg[i][k]:
                    self.cfg[i][k] = n[k]

    def _apply_doc(self):
        """Nouvelle version au cycle suivant. Un trade ouvert garde les règles de sortie copiées à son ouverture.

        Un réglage structurel (séance, profil, Footprint, RVOL, ATR) recalcule les agrégats de marché depuis les
        mêmes événements ; le journal, les ordres et les décisions passées ne sont jamais réécrits.
        """
        doc, self.pending_doc = self.pending_doc, None
        new = {r: effective(doc, r) for r in self.states}
        struct = any(self.cfg[r][k] != new[r][k] for r in new for k in STRUCT)
        kept = struct and self.market_rebuilder is None
        for r in new:
            if kept:
                new[r].update({k: self.cfg[r][k] for k in STRUCT})
            self.cfg[r].update(new[r])
        self.doc, self.version = doc, digest(doc)
        if struct and not kept:
            st = self.market_rebuilder(doc, self.now)
            for r in self.states:
                st[r].cfg = self.cfg[r]
                self.states[r] = st[r]
                self.strat.reset(r)
            self.windows.clear()
        for s in self.states.values():
            if s.cur:
                past = [x for x in s.sessions if x.contract_id == s.contract_id]
                s.prev_nodes = ([], [])
                s.prev_levels = s._levels(past[-1].px) if past else None
        self.log("ETAT", None, f"Paramètres version {self.version} appliqués" + (", agrégats de marché recalculés" if struct and not kept else "")
                 + (" ; les réglages de séance et d'indicateurs prendront effet au prochain chargement de la source" if kept else ""))

    def reconcile(self) -> list[str]:
        """Compte, positions, ordres et protections doivent coïncider."""
        pb = []
        for tr in self.trades.values():
            prot = sum(o.rem for o in self._children(tr, "stop"))
            if tr.entry_qty and prot != tr.open_qty:
                pb.append(f"{tr.inst} : quantité protégée {prot} pour une position de {tr.open_qty}")
            fl = sum(q for o in self.broker.orders.values() if o.trade_id == tr.trade_id for _, _, q in o.fills)
            if fl != tr.exit_qty:
                pb.append(f"{tr.inst} : sorties {tr.exit_qty} contre exécutions {fl}")
        if self.closed_net != sum(t.net_cents() for t in self.closed):
            pb.append("solde réalisé différent du journal")
        return pb

    # --- lecture --------------------------------------------------------------------------------
    def decision_state(self, inst):
        if self.killed:
            return "BLOQUÉ", "Arrêt d'urgence actif"
        for tr in self.trades.values():
            if tr.inst == inst and tr.entry_qty:
                return ("SORTIE", "Sortie demandée") if self._children(tr, "exit") else ("EN POSITION", f"{'Achat' if tr.side > 0 else 'Vente'} {tr.open_qty} contrat(s)")
        if any(x["inst"] == inst for x in self.intents.values()):
            return "ORDRE EN ATTENTE", "Stop d'entrée en attente de déclenchement"
        if any(x["inst"] == inst for x in self.proposals.values()):
            return "CONFIRMATION", "Proposition en attente de votre confirmation"
        G = [g for g in self.gates(inst) if not g["ok"]] + [g for g in self.risk.blocks(inst, self.now, [x.inst for x in self.trades.values()], [x["inst"] for x in self.intents.values()]) if not g["ok"]]
        if G:
            return "BLOQUÉ", f"{G[0]['label']} : {G[0]['action'] or G[0]['value']}"
        if self.paused or not self.running:
            return "PAUSE", "Bot en pause" if self.paused else "Bot non démarré"
        return self.strat.state[inst]

    def _track(self, inst, conds, t):
        """Date la dernière transition de chaque condition, telle qu'observée à la clôture de la minute."""
        d = self.cond_since[inst]
        for c in conds:
            o = d.get(c["key"])
            if o is None or o[0] != c["ok"]:
                d[c["key"]] = (c["ok"], t)
        self.cond_at[inst] = t

    def _decision(self, inst, b, tm):
        if self.record:
            s, why = self.decision_state(inst)
            self._track(inst, self.strat.conds[inst] + self.gates(inst), tm)
            self.decisions[inst].append({"t": tm, "state": s, "why": why, "side": self.strat.view_side[inst], "conds": self.strat.conds[inst]})

    def finish(self):
        """Fin des données : aucune sortie inventée. Une position non soldée rend le test incomplet."""
        if self.trades:
            self.incomplete = True
            self.log("RISQUE", None, "Test incomplet : position non soldée faute de données")

    # --- persistance ----------------------------------------------------------------------------
    def snapshot(self) -> dict:
        return {"now": self.now, "version": self.version, "running": self.running, "paused": self.paused, "killed": self.killed, "policy": self.policy,
                "closed_net": self.closed_net, "risk": self.risk.to_dict(), "trades": [t.to_dict() for t in self.trades.values()],
                "orders": [o.to_dict() for o in self.broker.orders.values() if o.live], "closed": [t.trade_id for t in self.closed],
                "intents": [{"id": k, "signal": x["signal"].to_dict(), "order": x["order"].order_id, "budget": x["budget"], "cents": x["cents"]} for k, x in self.intents.items()]}

    def restore(self, snap: dict, closed: list | None = None):
        """Recharge positions, protections et compteurs, puis vérifie la cohérence avant tout réarmement."""
        from ..execution.broker import Order
        from ..strategies.rules import Signal
        self.now = snap["now"]
        self.running, self.paused, self.killed, self.policy = snap["running"], snap["paused"], snap["killed"], snap["policy"]
        self.closed_net = snap["closed_net"]
        self.closed = [Trade.load(d) for d in closed or []]
        self.risk.load(snap["risk"])
        self.trades = {d["trade_id"]: Trade.load(d) for d in snap["trades"]}
        for d in snap["orders"]:
            o = Order(**d)
            self.broker.orders[o.order_id] = o
            self.broker.work[o.inst].append(o)
        for x in snap["intents"]:
            self.intents[x["id"]] = {"inst": x["signal"]["inst"], "signal": Signal(**x["signal"]), "order": self.broker.orders[x["order"]], "budget": x["budget"], "cents": x["cents"]}
        pb = [f"{t.inst} : quantité protégée incohérente" for t in self.trades.values() if t.entry_qty and sum(o.rem for o in self._children(t, "stop")) != t.open_qty]
        if pb:
            self.killed = True
            self.log("RISQUE", None, "Reprise bloquée : " + " ; ".join(pb))
        return pb
