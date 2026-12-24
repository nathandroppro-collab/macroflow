"""État de marché d'un contrat : agrégats incrémentaux, barres closes et indicateurs.

Règles de temps : barres [début, fin[ ; seules les barres closes alimentent les décisions ;
l'aperçu en formation ne sert qu'à l'affichage. Les séances passées sont immuables et partagées.
"""
from __future__ import annotations
from collections import deque
from math import ceil
from ..timeutil import MIN, at
from ..indicators import core as I
from ..calendars.market import Window

TFS = (5, 15, 60)


class Minute:
    __slots__ = ("start", "o", "h", "l", "c", "v", "buy", "sell", "unk", "pv", "p2v", "px", "n", "slot", "vwap", "sigma", "W", "PV", "P2V",
                 "delta", "D", "cov", "cvd", "imb_b", "imb_s", "stk_b", "stk_s", "ab_cand", "ab_conf", "rvol", "rvol_cum", "vcum", "tradable", "partial",
                 "approx", "empty", "d3", "fp_event", "dh", "dl", "ex_hi", "ex_lo")

    def __init__(self, start):
        self.start = start
        self.o = self.h = self.l = self.c = None
        self.v = self.buy = self.sell = self.unk = self.pv = self.p2v = self.n = self.dh = self.dl = 0
        self.px = {}
        self.approx = self.empty = self.partial = False      # partial : des messages de cette minute manquent, son volume est sous-estimé
        self.tradable = True

    def add(self, p, q, side):
        if self.o is None:
            self.o = self.h = self.l = p
        elif p > self.h:
            self.h = p
        elif p < self.l:
            self.l = p
        self.c = p
        self.v += q
        self.n += 1
        x = p * q
        self.pv += x
        self.p2v += x * p
        r = self.px.get(p)
        if r is None:
            r = self.px[p] = [0, 0, 0]
        if side > 0:
            self.buy += q; r[0] += q
            if self.buy - self.sell > self.dh:
                self.dh = self.buy - self.sell       # extrêmes intra-minute du delta, pour les chandeliers CVD
        elif side < 0:
            self.sell += q; r[1] += q
            if self.buy - self.sell < self.dl:
                self.dl = self.buy - self.sell
        else:
            self.unk += q; r[2] += q

    @property
    def end(self):
        return self.start + MIN


def whole(minutes) -> bool:
    """Fenêtre exploitable pour juger une prévision : aucune minute vide, interrompue ou incomplète."""
    return all(m.tradable and not m.empty and not m.partial for m in minutes)


class TFBar:
    __slots__ = ("tf", "start", "end", "o", "h", "l", "c", "v", "delta", "complete", "tr", "atr", "vwap", "S", "ses", "i", "rvol")


class Session:
    def __init__(self, w: Window, contract_id: str):
        self.w, self.contract_id = w, contract_id
        self.minutes: list[Minute] = []
        self.px: dict[int, int] = {}
        self.W = self.PV = self.P2V = self.cvd = self.vcum = 0
        self.hi = self.lo = None
        self.cvd_ok = True
        self.closed = False
        self.approx = False
        self.levels = None
        self.hole = None                      # premier créneau incomplet : au-delà, les cumuls ne sont plus comparables

    @property
    def day(self):
        return self.w.day

    def vol_at(self, slot):
        m = self.minutes[slot] if slot < len(self.minutes) else None
        return None if m is None or m.partial else m.v

    def cvol_at(self, slot):
        return self.minutes[slot].vcum if slot < len(self.minutes) and (self.hole is None or slot < self.hole) else None


class InstrumentState:
    def __init__(self, spec, cfg, contract_id):
        self.spec, self.cfg, self.contract_id = spec, cfg, contract_id
        self.sessions: list[Session] = []
        self.cur: Session | None = None
        self.bars = {tf: [] for tf in TFS}
        self.atr = {tf: I.Wilder(cfg.atr_period) for tf in (1, *TFS)}
        self.atr1_list: list = []             # ATR 1 min par minute close
        self.prev_close = {tf: None for tf in (1, *TFS)}
        self.vclass: deque = deque(maxlen=30)
        self.accs: dict[int, Minute] = {}
        self.next_close = None                # début de la prochaine minute à clore
        self.prev_levels = self.comp_levels = None
        self.ref_v, self.ref_c, self.ref_days = [], [], []
        # flux
        self.bid = self.ask = self.bsz = self.asz = None
        self.q_recv = self.q_evt = self.last = self.last_recv = None
        self.last_evt = 0
        self.log_ticks = False
        self.qlog: list = []
        self.tlog: list = []
        self.status = "ok"                    # ok | gap | disconnected
        self.estimated = False                # agresseurs estimés (niveau B)
        self.signed = True
        self.issues: dict[str, int] = {}
        self.lost: set[int] = set()           # numéros de séquence attendus, jamais reçus
        self.partial: set[int] = set()        # minutes non closes touchées par un trou
        self.seq_gap = False                  # blocage dû à un trou de séquence, et non à l'horloge ou à une coupure
        self.ext: list = []                   # minutes hors séance d'étude, lecture seule
        self.event_time = None                # première minute entière après la dernière annonce reçue

    # --- copie légère : les séances closes sont partagées -------------------------------------
    def clone(self, cfg=None):
        s = InstrumentState(self.spec, cfg or self.cfg, self.contract_id)
        s.sessions = list(self.sessions)
        s.bars = {k: list(v) for k, v in self.bars.items()}
        s.atr = {k: v.copy() for k, v in self.atr.items()}
        s.atr1_list = list(self.atr1_list)
        s.prev_close = dict(self.prev_close)
        s.vclass = deque(self.vclass, maxlen=30)
        s.last, s.signed, s.estimated = self.last, self.signed, self.estimated
        assert self.cur is None, "clone uniquement entre deux séances"
        return s

    # --- séance --------------------------------------------------------------------------------
    def open_session(self, w: Window):
        if self.cur:
            self.close_session()
        c = self.cfg
        self.cur = Session(w, self.contract_id)
        self.next_close = w.start
        self.accs = {k: v for k, v in self.accs.items() if k >= w.start}
        past = [s for s in self.sessions if s.contract_id == self.contract_id]
        prev = past[-1] if past else None
        self.prev_levels = self._levels(prev.px) if prev else None
        self.prev_nodes = I.nodes(prev.px, c.profile_row_ticks) if prev and c.nodes_enabled else ([], [])
        comp: dict[int, int] = {}
        for s in past[-c.composite_sessions:]:
            for p, v in s.px.items():
                comp[p] = comp.get(p, 0) + v
        self.comp_levels = self._levels(comp) if len(past) >= c.composite_sessions else None
        self.comp_px = comp
        refs = [s for s in past if not s.w.early][-c.rvol_sessions:]
        self.ref_days = [s.day for s in refs]
        self.ref_v = [[s.vol_at(i) for s in refs] for i in range(w.slots)]
        self.ref_c = [[s.cvol_at(i) for s in refs] for i in range(w.slots)]
        wk = w.day.isocalendar()[:2]
        self.week = [sum(getattr(s, k) for s in past if s.day.isocalendar()[:2] == wk) for k in ("W", "PV", "P2V")]
        self._ab_prev = 0

    def _levels(self, px):
        return I.profile_levels(px, self.cfg.profile_row_ticks, self.cfg.value_area_pct) if px else None

    def close_session(self):
        s = self.cur
        if not s:
            return
        while self.next_close < s.w.end:
            self.close_minute()
        s.closed = True
        s.levels = self._levels(s.px)
        self.sessions.append(s)
        self.cur = None
        self.accs = {k: v for k, v in self.accs.items() if k >= s.w.end}

    # --- événements ----------------------------------------------------------------------------
    def trade(self, t_evt, t_recv, p, q, side):
        m = t_evt - t_evt % MIN
        self.last, self.last_recv, self.last_evt = p, t_recv, t_evt
        if self.log_ticks:
            self.tlog.append((t_recv, p, q, side))
        cur = self.cur
        if cur is None or m < cur.w.start or m >= cur.w.end:
            self._ext(m, p, q)
            return True
        if m < self.next_close:
            self.issue("tardive")        # barre déjà close : la décision passée n'est jamais réécrite
            return False
        a = self.accs.get(m)
        if a is None:
            a = self.accs[m] = Minute(m)
        a.add(p, q, side)
        return True

    def _ext(self, m, p, q):
        e = self.ext
        if e and e[-1][0] == m:
            x = e[-1]
            x[2] = max(x[2], p); x[3] = min(x[3], p); x[4] = p; x[5] += q
        elif self.log_ticks:
            e.append([m, p, p, p, p, q])

    def bar_event(self, start, o, h, l, c, v):
        """Niveau C : bougie OHLCV finale. VWAP approché par HLC3, profil réparti sur l'amplitude, aucun delta."""
        a = Minute(start)
        a.o, a.h, a.l, a.c, a.v, a.approx, a.n = o, h, l, c, v, True, 1
        src = (h + l + c) / 3
        a.pv, a.p2v, a.unk = src * v, src * src * v, v
        n = h - l + 1
        a.px = {p: [0, 0, v / n] for p in range(l, h + 1)}
        a.buy = a.sell = None
        self.accs[start] = a
        self.last, self.last_recv, self.last_evt = c, start + MIN, start + MIN
        self.signed = False

    def quote(self, t_evt, t_recv, bid, bsz, ask, asz):
        if ask <= bid or bsz <= 0 or asz <= 0:
            self.issue("cotation verrouillée ou croisée" if ask <= bid else "taille de cotation invalide")
            return False
        self.bid, self.bsz, self.ask, self.asz, self.q_recv, self.q_evt = bid, bsz, ask, asz, t_recv, t_evt
        if self.log_ticks:
            self.qlog.append((t_recv, bid, ask))
        return True

    def issue(self, kind, n=1):
        self.issues[kind] = self.issues.get(kind, 0) + n

    @property
    def spread(self):
        return None if self.bid is None else self.ask - self.bid

    def missing(self, a, b, t):
        """Messages a à b absents, constatés à l'instant t : les minutes touchées sont incomplètes tant qu'ils manquent."""
        self.lost.update(range(a, b + 1) if b - a < 200_000 else (-1,))      # trou géant, ou numérotation repartie : jamais « réparé », il faut une resynchronisation ou une nouvelle séance
        self.incomplete(min(max(self.last_evt, self.q_evt or 0) or t, t), t)
        self.seq_gap = True

    def incomplete(self, a, b):
        """Marque les minutes de a à b. Une minute déjà close garde les mesures lues à sa clôture, mais ne sert plus de référence."""
        for m in range(a // MIN * MIN, b // MIN * MIN + 1, MIN):
            s = self.cur
            if s is None or self.next_close is None or m >= self.next_close:
                self.partial.add(m)
            elif m >= s.w.start:
                i = (m - s.w.start) // MIN
                s.minutes[i].partial = True
                s.hole = i if s.hole is None else min(i, s.hole)

    # --- clôture d'une minute -------------------------------------------------------------------
    def close_minute(self, tradable=True) -> Minute:
        c, s = self.cfg, self.cur
        start = self.next_close
        b = self.accs.pop(start, None)
        self.next_close = start + MIN
        if b is None:
            b = Minute(start)
            b.empty = True
            pc = s.minutes[-1].c if s.minutes else self.last if self.last is not None else 0
            b.o = b.h = b.l = b.c = pc
        b.tradable = tradable
        b.slot = len(s.minutes)
        b.partial = start in self.partial or b.empty and not tradable
        self.partial.discard(start)
        if b.partial and s.hole is None:
            s.hole = b.slot
        s.W += b.v; s.PV += b.pv; s.P2V += b.p2v
        b.W, b.PV, b.P2V = s.W, s.PV, s.P2V
        b.vwap, b.sigma = I.vwap_stats(s.W, s.PV, s.P2V)
        s.vcum += b.v
        b.vcum = s.vcum
        spx = s.px
        for p, (x, y, z) in b.px.items():
            spx[p] = spx.get(p, 0) + x + y + z
        if not b.empty:
            s.hi = b.h if s.hi is None else max(s.hi, b.h)
            s.lo = b.l if s.lo is None else min(s.lo, b.l)
        if b.buy is None:
            b.delta = b.D = None
            b.cov, vcl = 0.0, 0
            s.approx = True
        else:
            b.delta, b.D, b.cov = I.delta_stats(b.buy, b.sell, b.unk)
            vcl = b.buy + b.sell
            s.cvd += b.delta
        b.cvd = s.cvd if not s.approx else None
        s.minutes.append(b)
        b.d3 = I.d_window(s.minutes[-3:], c.coverage_min) if len(s.minutes) >= 3 else None
        # Footprint
        b.imb_b, b.imb_s, b.stk_b, b.stk_s, b.ab_cand, b.ab_conf = [], [], [], [], 0, 0
        b.ex_hi = b.ex_lo = False
        fp_ok = b.buy is not None and not b.empty and b.cov >= c.coverage_min - 1e-9
        if fp_ok:
            k = c.fp_row_ticks
            rows = I.fp_rows(b.px, k)
            b.imb_b, b.imb_s = I.imbalances(rows, k, c.fp_ratio, c.fp_min_dominant)
            b.stk_b, b.stk_s = I.stacks(b.imb_b, k, c.fp_stack), I.stacks(b.imb_s, k, c.fp_stack)
            b.ex_hi, b.ex_lo = I.exhaustion(rows, k, c.exhaust_pct, c.fp_min_dominant, b.c)
            cand = I.absorption(b, b.D, vcl, self.vclass, c.absorption_delta, c.absorption_pctile)
            b.ab_cand = cand if cand and self._near_level(b, cand) else 0
        if len(s.minutes) > 1:
            pb = s.minutes[-2]
            if pb.ab_cand > 0 and b.c > pb.h:
                b.ab_conf = 1
            elif pb.ab_cand < 0 and b.c < pb.l:
                b.ab_conf = -1
        if fp_ok:
            self.vclass.append(vcl)
            up, dn = bool(b.stk_b) or b.ab_conf > 0, bool(b.stk_s) or b.ab_conf < 0
            b.fp_event = 0 if up == dn else 1 if up else -1
        else:
            b.fp_event = None
        # RVOL
        if b.slot < len(self.ref_v):          # un volume dont il manque une partie ne se compare à rien
            b.rvol = None if b.partial else I.rvol(b.v, self.ref_v[b.slot])
            b.rvol_cum = None if s.hole is not None else I.rvol(s.vcum, self.ref_c[b.slot])
        else:
            b.rvol = b.rvol_cum = None
        # ATR 1 min
        if not b.empty:
            self.atr[1].push(I.true_range(b.h, b.l, self.prev_close[1]))
            self.prev_close[1] = b.c
        self.atr1_list.append(self.atr[1].value)
        done = len(s.minutes)
        for tf in TFS:
            if done % tf == 0:
                self._tf_bar(tf, s.minutes[-tf:], True)
            elif start + MIN == s.w.end:
                self._tf_bar(tf, s.minutes[-(done % tf):], False)
        return b

    def _near_level(self, b, sign):
        tol = self.tolerance() or 2
        edge = b.l if sign > 0 else b.h
        lv = [b.vwap] + ([self.prev_levels[k] for k in ("poc_mid", "vah", "val")] if self.prev_levels else [])
        return any(x is not None and b.l - tol <= x <= b.h + tol and abs(edge - x) <= tol + (b.h - b.l) for x in lv)

    def _tf_bar(self, tf, ms, complete):
        ms = [m for m in ms if not m.empty] or ms[-1:]
        x = TFBar()
        x.tf, x.start, x.end = tf, (ms[0].start - self.cur.w.start) // (tf * MIN) * tf * MIN + self.cur.w.start, self.next_close
        x.o, x.c, x.h, x.l = ms[0].o, ms[-1].c, max(m.h for m in ms), min(m.l for m in ms)
        x.v = sum(m.v for m in ms)
        x.delta = None if any(m.delta is None for m in ms) else sum(m.delta for m in ms)
        x.complete, x.ses = complete, self.cur.day
        x.i = (x.start - self.cur.w.start) // (tf * MIN)
        x.vwap = ms[-1].vwap
        x.tr = I.true_range(x.h, x.l, self.prev_close[tf])
        if complete:                      # une barre tronquée en fin de séance n'entre pas dans l'ATR
            self.atr[tf].push(x.tr)
        self.prev_close[tf] = x.c
        x.atr = self.atr[tf].value
        x.S = x.rvol = None
        if tf == 5:
            L = self.bars[5]
            if x.i >= 3 and len(L) >= 3 and L[-3].ses == x.ses and L[-3].i == x.i - 3:
                x.S = I.slope(x.vwap, L[-3].vwap, x.atr)
            refs = [None if any(v is None for v in col) else sum(col) for col in zip(*self.ref_v[x.i * 5:x.i * 5 + 5])] if self.ref_v else []
            x.rvol = None if any(m.partial for m in ms) else I.rvol(x.v, refs)
        self.bars[tf].append(x)

    # --- lectures -------------------------------------------------------------------------------
    def last_tf(self, tf, today=True, complete=True):
        L = self.bars[tf]
        for x in reversed(L):
            if today and (self.cur is None or x.ses != self.cur.day):
                return None
            if x.complete or not complete:
                return x
        return None

    def tolerance(self, a5=None):
        a = a5 if a5 is not None else self.atr[5].value
        return None if a is None else max(self.cfg.zone_tol_min, ceil(self.cfg.zone_tol_atr * a - 1e-9))

    def dev_px(self, drop_last=0):
        """Profil en formation, figé avant les `drop_last` dernières minutes closes."""
        px = dict(self.cur.px)
        for m in self.cur.minutes[len(self.cur.minutes) - drop_last:] if drop_last else []:
            for p, r in m.px.items():
                n = px[p] - sum(r)
                if n > 1e-9:
                    px[p] = n
                else:
                    px.pop(p, None)
        return px

    def past_levels(self):
        """Profils comparables d'un cran plus tôt : avant-veille, et composite arrêté à l'avant-veille. Même échéance seulement."""
        past, n = [s for s in self.sessions if s.contract_id == self.contract_id], self.cfg.composite_sessions
        px: dict[int, int] = {}
        for s in past[-n - 1:-1] if len(past) > n else []:
            for p, v in s.px.items():
                px[p] = px.get(p, 0) + v
        return self._levels(past[-2].px) if len(past) > 1 else None, self._levels(px)

    def week_vwap(self, m=None):
        """Semaine en cours, arrêtée à la minute m si elle est donnée."""
        c = m or self.cur
        return I.vwap_stats(*(a + b for a, b in zip(self.week, (c.W, c.PV, c.P2V))))

    def anchored(self, t0, back=0):
        """VWAP ancré à l'instant t0 (minute entière), séance courante ou séances précédentes du même contrat. `back` : lu autant de minutes plus tôt."""
        W = PV = P2 = 0
        for s in [*[x for x in self.sessions if x.contract_id == self.contract_id and x.w.end > t0], self.cur]:
            if s is None or not s.minutes or s is self.cur and (len(s.minutes) <= back or s.minutes[-1 - back].start < t0):
                continue
            m = s.minutes[-1 - back] if s is self.cur else s.minutes[-1]
            b = [x for x in (s.minutes[: max(0, (t0 - s.w.start) // MIN)] if t0 > s.w.start else [])][-1:]
            W += m.W - (b[0].W if b else 0); PV += m.PV - (b[0].PV if b else 0); P2 += m.P2V - (b[0].P2V if b else 0)
        return I.vwap_stats(W, PV, P2)

    def anchor_time(self, i):
        """Instant d'ancrage connu à cet instant : heure, dernière annonce reçue ou dernier pivot confirmé."""
        v = self.cfg[f"anchor_{i}"]
        if not v or not self.cur:
            return None
        if v == "event":
            return self.event_time
        if v.startswith("pivot"):
            hi, ms = v == "pivot_high", self.cur.minutes
            p = I.pivots([m.h if hi else m.l for m in ms], hi)
            return ms[p[-1]].start if p else None
        t = at(self.cur.day, v)
        return t if self.cur.minutes and self.cur.minutes[-1].end > t else None

    def divergences(self):
        """Divergences prix/CVD : annotation datée de la confirmation du second pivot."""
        s, w = self.cur, self.cfg.divergence_window
        if not s or s.approx or not self.cfg.divergence_enabled:
            return []
        ms, out = s.minutes, []
        for hi in (True, False):
            pv = I.pivots([m.h if hi else m.l for m in ms], hi)
            for a, b in zip(pv, pv[1:]):
                if b - a > w:
                    continue
                pa, pb = (ms[a].h, ms[b].h) if hi else (ms[a].l, ms[b].l)
                if (hi and pb > pa and ms[b].cvd < ms[a].cvd) or (not hi and pb < pa and ms[b].cvd > ms[a].cvd):
                    out.append({"sens": "baissière" if hi else "haussière", "from": ms[a].start, "to": ms[b].start, "confirmed_at": ms[b + 2].end, "p1": pa, "p2": pb})
        return sorted(out, key=lambda d: d["confirmed_at"])

    def freeze(self):
        """Photographie cohérente pour l'analyse : listes copiées, objets clos partagés."""
        z = object.__new__(InstrumentState)
        z.__dict__.update(self.__dict__)
        z.bars = {k: list(v) for k, v in self.bars.items()}
        z.atr1_list = self.atr1_list[-400:]
        if self.cur:
            s = object.__new__(Session)
            s.__dict__.update(self.cur.__dict__)
            s.minutes, s.px = list(self.cur.minutes), dict(self.cur.px)
            z.cur = s
        z.accs = {}
        z.issues = dict(self.issues)
        z.atr = {k: v.copy() for k, v in self.atr.items()}
        z.vclass = deque(self.vclass, maxlen=30)
        z.lost, z.partial = set(), set()
        return z
