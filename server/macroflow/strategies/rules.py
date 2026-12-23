"""Stratégies A (retour au VWAP) et B (cassure et nouveau test). Le miroir vendeur est obtenu par le signe."""
from __future__ import annotations
from dataclasses import dataclass, field
from math import ceil
from ..timeutil import MIN, hm
from ..indicators import core as I

NIV = {"poc_mid": "POC veille", "vah": "VAH veille", "val": "VAL veille"}


@dataclass
class Setup:
    strat: str
    side: int
    V: float                  # niveau de contact figé
    A: float                  # ATR 5 min figé
    T: int
    level: str
    level_px: float
    start: int                # début de la barre de contact
    lo: int
    hi: int
    n: int = 0                # barres closes depuis le contact
    conds: list = field(default_factory=list)


@dataclass
class Signal:
    signal_id: str
    inst: str
    strat: str
    side: int
    t: int
    bar_start: int
    V: float
    T: int
    level: str
    trigger: int
    stop: int
    invalid: int
    dist: int
    space_r: float | None
    conds: list
    status: str = "détecté"
    reason: str = ""
    qty: int = 0
    unit_cents: float = 0.0
    cost_ratio: float = 0.0
    trade_id: str | None = None

    def to_dict(self):
        return dict(self.__dict__)


def cond(key, label, value, threshold, ok, unit="", action="", mandatory=True, param=None):
    return {"key": key, "label": label, "value": value, "threshold": threshold, "unit": unit, "ok": bool(ok), "action": "" if ok else action, "mandatory": mandatory, "param": param}


def r2(x, n=2):
    return None if x is None else round(x, n)


def tf_asof(st, tf, t):
    for x in reversed(st.bars[tf]):
        if x.ses != st.cur.day:
            return None
        if x.end <= t and x.complete:
            return x
    return None


def context(st, side, t):
    """Conditions de contexte connues à l'instant t (ouverture de la minute candidate)."""
    c, P = st.cfg, st.spec.price
    b5, b15 = tf_asof(st, 5, t), tf_asof(st, 15, t)
    sg = "au-dessus" if side > 0 else "au-dessous"
    S = b5.S if b5 else None
    C = [cond("slope", "Pente S du VWAP (5 min)", r2(S, 3), f"{'>=' if side > 0 else '<='} {side * c.slope_min:.2f}", S is not None and side * S >= c.slope_min, "ATR", "Attendre une tendance établie du VWAP.", param="slope_min"),
         cond("c5", f"Clôture 5 min {sg} du VWAP", P(b5.c) if b5 else None, r2(P(b5.vwap)) if b5 and b5.vwap else "N/D", b5 and b5.vwap and side * (b5.c - b5.vwap) > 0, "", "Attendre une clôture 5 min du bon côté."),
         cond("c15", f"Clôture 15 min {sg} du VWAP", P(b15.c) if b15 else None, r2(P(b15.vwap)) if b15 and b15.vwap else "N/D", b15 and b15.vwap and side * (b15.c - b15.vwap) > 0, "", "Attendre une clôture 15 min du bon côté.")]
    return C, b5, b15


def near_level(st, V, A):
    L = st.prev_levels
    if not L or not A:
        return None
    k, d = min(((k, abs(L[k] - V)) for k in NIV), key=lambda x: x[1])
    return k, L[k], d


def confirmation(st, side, b, level):
    """Conditions de confirmation communes à A et B sur la barre close b."""
    c, P = st.cfg, st.spec.price
    fp = bool(b.stk_b) or b.ab_conf > 0 if side > 0 else bool(b.stk_s) or b.ab_conf < 0
    n = max([x[2] for x in (b.stk_b if side > 0 else b.stk_s)] or [0])
    ref = max(level, b.vwap or level) if side > 0 else min(level, b.vwap or level)
    return [cond("close", "Clôture au-delà du niveau et du VWAP", P(b.c), f"{'>' if side > 0 else '<'} {P(ref):.2f}", side * (b.c - ref) > 0, "", "Attendre une clôture au-delà."),
            cond("body", "Barre dans le sens du trade", P(b.c - b.o), f"{'>' if side > 0 else '<'} 0", side * (b.c - b.o) > 0, "points", "Attendre une barre dans le bon sens."),
            cond("d3", "Pression D3", r2(b.d3, 3), f"{'>=' if side > 0 else '<='} {side * c.d3_min:.2f}", b.d3 is not None and side * b.d3 >= c.d3_min, "ratio", "Attendre une pression nette, ou une couverture suffisante du delta.", param="d3_min"),
            cond("rvol", "RVOL de la barre", r2(b.rvol), f">= {c.rvol_min:.2f}", b.rvol is not None and b.rvol >= c.rvol_min, "x", "Volume insuffisant pour ce créneau.", param="rvol_min"),
            cond("fp", "Empilement ou absorption confirmée", f"{n} rangées" if n else "absorption" if fp else "aucun", f">= {c.fp_stack} rangées", fp, "", "Attendre un déséquilibre empilé ou une absorption confirmée.", param="fp_stack")]


def geometry(st, side, V, T, lo, hi, b, live=False):
    """Déclenchement, stop initial et espace disponible. Renvoie (données, conditions)."""
    c, P = st.cfg, st.spec.price
    a1, a5 = st.atr[1].value, st.atr[5].value
    trig = b.h + 1 if side > 0 else b.l - 1
    inval = lo if side > 0 else hi
    stop = inval - side * c.stop_margin
    dist = side * (trig - stop)
    if a1 and dist < c.stop_min_atr1 * a1:
        dist = ceil(c.stop_min_atr1 * a1 - 1e-9)
        stop = trig - side * dist
    mx = c.stop_max_atr5 * a5 if a5 else None
    L = st.prev_levels or {}
    ms = st.cur.minutes if live else st.cur.minutes[:-1]      # extrêmes de séance hors barre de confirmation
    ext = (max(m.h for m in ms) if side > 0 else min(m.l for m in ms)) if ms else None
    lv = [L[k] for k in NIV if k in L and abs(L[k] - V) > T] + ([ext] if ext is not None else [])
    ahead = [side * (x - trig) for x in lv if side * (x - trig) > 0]
    sp = min(ahead) / dist if ahead and dist else None
    C = [cond("stop", "Distance du stop", P(dist), f"<= {P(mx):.2f}" if mx else "N/D", mx is not None and 0 < dist <= mx, "points", "Stop structurel trop éloigné : entrée refusée.", param="stop_max_atr5"),
         cond("space", "Espace avant le prochain niveau", r2(sp) if sp is not None else "non mesurable", f">= {c.space_min_r:.1f}", sp >= c.space_min_r if sp is not None else not c.space_unknown_reject, "R", "Prochain niveau trop proche.", param="space_min_r")]
    return (trig, stop, inval, dist, sp), C


class LiveBar:
    """Minute en formation, vue à la dernière transaction reçue. Réservée à la variante intrabougie."""

    def __init__(self, st, acc, p):
        c = st.cfg
        self.o, self.h, self.l, self.c, self.v = acc.o, acc.h, acc.l, p, acc.v
        s = st.cur
        self.vwap, _ = I.vwap_stats(s.W + acc.v, s.PV + acc.pv, s.P2V + acc.p2v)
        self.buy, self.sell = acc.buy, acc.sell
        _, self.D, self.cov = I.delta_stats(acc.buy, acc.sell, acc.unk)
        self.d3 = I.d_window(s.minutes[-2:] + [self], c.coverage_min) if len(s.minutes) >= 2 else None
        n = len(s.minutes)
        self.rvol = I.rvol(acc.v, st.ref_v[n]) if n < len(st.ref_v) else None
        self.stk_b = self.stk_s = []
        self.ab_conf = 0
        if self.cov is not None and self.cov >= c.coverage_min:
            k = c.fp_row_ticks
            B, S = I.imbalances(I.fp_rows(acc.px, k), k, c.fp_ratio, c.fp_min_dominant)
            self.stk_b, self.stk_s = I.stacks(B, k, c.fp_stack), I.stacks(S, k, c.fp_stack)
        pb = s.minutes[-1] if s.minutes else None
        if pb and (pb.ab_cand > 0 and p > pb.h or pb.ab_cand < 0 and p < pb.l):
            self.ab_conf = pb.ab_cand


class StrategyBook:
    """Automates de détection par actif. Aucune décision sur barre inachevée."""

    def __init__(self, engine):
        self.e = engine
        self.setups: dict = {}
        self.b_state: dict = {}
        self.state = {i: ("ATTENTE", "Préchauffage") for i in engine.states}
        self.conds = {i: [] for i in engine.states}
        self.view_side = {i: 1 for i in engine.states}
        self.funnel: dict = {}
        self.watch: dict = {}          # variante intrabougie : contexte valable pour la minute en cours
        self.live: dict = {}

    def _ablate(self, conds):
        for x in conds:
            if x["key"] in self.skip and not x["ok"]:
                x["ok"], x["label"] = True, x["label"] + " (filtre retiré)"

    def reset(self, inst):
        for k in [k for k in self.setups if k[0] == inst]:
            del self.setups[k]
        self.watch.pop(inst, None)
        for k in [k for k in self.live if k[0] == inst]:
            del self.live[k]

    def new_session(self, inst):
        self.reset(inst)
        self.b_state.pop(inst, None)

    def step(self, inst, st, b) -> list[Signal]:
        c, out = st.cfg, []
        sides = [s for s, ok in ((1, c.allow_long), (-1, c.allow_short)) if ok]
        best = None
        for side in sides:
            if c.strategy_a:
                sig, st_name, msg, conds, ndone = self._a(inst, st, b, side)
                key = conds and next((x["key"] for x in conds if not x["ok"]), "signal")
                f = self.funnel.setdefault(inst, {})
                f[key] = f.get(key, 0) + 1
                if sig:
                    out.append(sig)
                l5 = st.last_tf(5)
                rank = (ndone, side * ((l5.S if l5 else 0) or 0) >= 0)
                if best is None or rank > best[0]:
                    best = (rank, st_name, msg, conds, side)
        if c.strategy_b:
            for side in sides:
                sig = self._b(inst, st, b, side)
                if sig:
                    out.append(sig)
        if c.strategy_a_intra:
            self._arm(inst, st, b, sides)
        if best:
            self.state[inst], self.conds[inst], self.view_side[inst] = (best[1], best[2]), best[3], best[4]
        return out

    # --- A --------------------------------------------------------------------------------------
    def _a(self, inst, st, b, side):
        key = (inst, "A", side)
        s, P = st.cur, st.spec.price
        su = self.setups.get(key)
        mot = "acheteur" if side > 0 else "vendeur"
        if su is None:
            C, b5, b15 = context(st, side, b.start)
            pv = s.minutes[-2] if len(s.minutes) > 1 else None
            V, A = (pv.vwap if pv else None), (b5.atr if b5 else None)
            T = st.tolerance(A) if A else None
            nl = near_level(st, V, A) if V is not None else None
            lim = st.cfg.level_dist_atr * A if A else None
            C.append(cond("level", "Niveau de la veille proche du VWAP", f"{NIV[nl[0]]} à {P(nl[2]):.2f}" if nl else "N/D", f"<= {P(lim):.2f}" if lim else "N/D", nl and nl[2] <= lim, "points", "VWAP trop loin des niveaux de la veille.", param="level_dist_atr"))
            C.append(cond("outside", "Clôture précédente hors de la zone", P(pv.c) if pv else None, f"{'>' if side > 0 else '<'} {P(V + side * T):.2f}" if V is not None and T else "N/D", V is not None and T and side * (pv.c - V) > T, "", "Le prix doit d'abord s'éloigner du VWAP."))
            hit = V is not None and T is not None and b.l <= V + T and b.h >= V - T
            C.append(cond("touch", "Contact avec la zone VWAP", f"{P(b.l):.2f} à {P(b.h):.2f}", f"{P(V - T):.2f} à {P(V + T):.2f}" if V is not None and T else "N/D", hit, "", "Attendre le retour du prix sur le VWAP."))
            self._ablate(C)
            done = sum(x["ok"] for x in C)
            if not all(x["ok"] for x in C) or b.empty:
                bad = next((x for x in C if not x["ok"]), None)
                return None, "ATTENTE", f"Contexte {mot} : {bad['action'] if bad else 'barre vide'}", C, done
            su = self.setups[key] = Setup("A", side, V, A, T, nl[0], nl[1], b.start, b.l, b.h, 0, C)
            self.e.log("ETAT", inst, f"ZONE TOUCHÉE ({mot}) : VWAP {P(V):.2f} ± {P(T):.2f}, {NIV[nl[0]]}", side=side, V=P(V), T=P(T))
        else:
            su.n += 1
            su.lo, su.hi = min(su.lo, b.l), max(su.hi, b.h)
        return self._confirm(inst, st, b, side, su, key)

    def _confirm(self, inst, st, b, side, su, key):
        c, P = st.cfg, st.spec.price
        mot = "acheteur" if side > 0 else "vendeur"
        b5 = tf_asof(st, 5, b.end)
        inv = side * (b.c - su.V) < -su.T
        flip = su.strat == "A" and b5 and b5.S is not None and (side * b5.S < 0 or side * (b5.c - b5.vwap) < 0)
        K = confirmation(st, side, b, su.V)
        self._ablate(K)
        base = su.conds
        if inv or flip:
            del self.setups[key]
            why = "clôture au-delà de l'invalidation" if inv else "contexte 5 min inversé"
            self.e.log("REFUS", inst, f"Configuration {mot} annulée : {why}", side=side, conditions=base + K, refus="setup")
            return None, "ATTENTE", f"Annulé : {why}", base + K, 7
        if all(x["ok"] for x in K):
            del self.setups[key]
            (trig, stop, inval, dist, sp), G = geometry(st, side, su.V, su.T, su.lo, su.hi, b)
            self._ablate(G)
            sid = f"{self.e.run_id}:{inst}:{su.strat}:{'L' if side > 0 else 'S'}:{su.start // 1_000_000}"
            sig = Signal(sid, inst, su.strat, side, b.end, b.start, su.V, su.T, su.level, trig, stop, inval, dist, sp, base + K + G)
            bad = next((x for x in G if not x["ok"]), None)
            if bad:
                sig.status, sig.reason = "refusé", f"{bad['label']} : {bad['value']} (exigé {bad['threshold']} {bad['unit']})"
            return sig, "CONFIRMATION", f"Signal {mot} confirmé", sig.conds, 20
        if su.n >= c.confirm_bars:
            del self.setups[key]
            bad = next(x for x in K if not x["ok"])
            self.e.log("REFUS", inst, f"Configuration {mot} expirée : {bad['label']} = {bad['value']} (exigé {bad['threshold']})", side=side, conditions=base + K, refus="setup")
            return None, "ATTENTE", f"Expiré sans confirmation : {bad['label']}", base + K, 7 + sum(x["ok"] for x in K)
        return None, "ZONE TOUCHÉE", f"Contact {mot} depuis {hm(su.start)}, {c.confirm_bars - su.n} min pour confirmer", base + K, 8 + sum(x["ok"] for x in K)

    # --- A, variante intrabougie ----------------------------------------------------------------
    def _arm(self, inst, st, b, sides):
        """À chaque clôture : contexte complet pour la minute qui s'ouvre. Mêmes règles que A, connues à l'ouverture."""
        w = self.watch[inst] = {}
        for k in [k for k in self.live if k[0] == inst]:
            su = self.live[k]
            su.n += 1
            if su.n > st.cfg.confirm_bars:
                del self.live[k]
                self.e.log("REFUS", inst, "Intrabougie : délai de confirmation écoulé", side=su.side, refus="setup")
        if not st.signed or st.estimated or st.cur.approx:
            return
        for side in sides:
            C, b5, _ = context(st, side, b.end)
            V, A = b.vwap, b5.atr if b5 else None
            nl = near_level(st, V, A) if V is not None and A else None
            T = st.tolerance(A) if A else None
            self._ablate(C)
            if all(x["ok"] for x in C) and nl and (nl[2] <= st.cfg.level_dist_atr * A or "level" in self.skip) and side * (b.c - V) > T:
                w[side] = Setup("A·intra", side, V, A, T, nl[0], nl[1], b.end, b.c, b.c, 0, C)

    def on_tick(self, inst, st, p, t):
        """Confirmation évaluée transaction par transaction ; aucune donnée postérieure à la transaction reçue."""
        acc = st.accs.get(st.next_close)
        if acc is None:
            return None
        for side, w in list(self.watch.get(inst, {}).items()):
            if (inst, side) not in self.live and abs(p - w.V) <= w.T:
                w.lo, w.hi = acc.l, acc.h
                self.live[(inst, side)] = w
                del self.watch[inst][side]
        for (i, side), su in list(self.live.items()):
            if i != inst:
                continue
            su.lo, su.hi = min(su.lo, p), max(su.hi, p)
            if side * (p - su.V) < -su.T:
                del self.live[(i, side)]
                self.e.log("REFUS", inst, "Intrabougie : invalidation franchie en cours de minute", side=side, refus="setup")
                continue
            b = LiveBar(st, acc, p)
            K = confirmation(st, side, b, su.V)
            self._ablate(K)
            if not all(x["ok"] for x in K):
                continue
            del self.live[(i, side)]
            (trig, stop, inval, dist, sp), G = geometry(st, side, su.V, su.T, su.lo, su.hi, b, live=True)
            self._ablate(G)
            sid = f"{self.e.run_id}:{inst}:AI:{'L' if side > 0 else 'S'}:{su.start // 1_000_000}"
            sig = Signal(sid, inst, su.strat, side, t, acc.start, su.V, su.T, su.level, trig, stop, inval, dist, sp, su.conds + K + G)
            bad = next((x for x in G if not x["ok"]), None)
            if bad:
                sig.status, sig.reason = "refusé", f"{bad['label']} : {bad['value']} (exigé {bad['threshold']} {bad['unit']})"
            return sig
        return None

    # --- B --------------------------------------------------------------------------------------
    def _b(self, inst, st, b, side):
        c, s = st.cfg, st.cur
        n = len(s.minutes)
        if n < c.b_range_min:
            return None
        z = self.b_state.setdefault(inst, {"H": max(m.h for m in s.minutes[:c.b_range_min]), "L": min(m.l for m in s.minutes[:c.b_range_min]), 1: None, -1: None})
        q = z[side]
        lvl = z["H"] if side > 0 else z["L"]
        if q is None:
            b5 = st.last_tf(5)
            if n % 5 == 0 and n > c.b_range_min and b5 and b5.end == b.end and b5.S is not None and side * (b5.c - lvl) > 1 and side * (b5.c - b5.vwap) > 0 \
                    and side * b5.S >= c.slope_min and b5.rvol is not None and b5.rvol >= c.b_rvol5:
                z[side] = {"until": b.end + c.b_retest_min * MIN, "su": None}
                self.e.log("ETAT", inst, f"B : cassure {'haussière' if side > 0 else 'baissière'} de la plage initiale à {st.spec.price(lvl):.2f}, attente du nouveau test", side=side)
            return None
        if q == "fini":
            return None
        T = st.tolerance() or c.zone_tol_min
        if side * (b.c - lvl) < -T:
            z[side] = "fini"
            self.e.log("REFUS", inst, "B : clôture repassée derrière la plage, essai consommé", side=side, refus="setup")
            return None
        su = q["su"]
        if su is None:
            if b.start >= q["until"]:
                z[side] = "fini"
                return None
            if not (b.l <= lvl + T and b.h >= lvl - T and side * (b.c - lvl) > 0):
                return None
            su = q["su"] = Setup("B", side, lvl, st.atr[5].value, T, "plage", lvl, b.start, b.l, b.h, 0, [])
            self.setups[(inst, "B", side)] = su
        else:
            su.n += 1
            su.lo, su.hi = min(su.lo, b.l), max(su.hi, b.h)
        sig, *_ = self._confirm(inst, st, b, side, su, (inst, "B", side))
        if (inst, "B", side) not in self.setups:
            z[side] = "fini"
        return sig
