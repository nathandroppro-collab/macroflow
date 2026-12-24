"""Exécution simulée : ordres marché, limite, stop-market, délais, exécutions partielles. Aucun courtier.

Le prix part du meilleur ask (achat) ou bid (vente) après le délai, plus le glissement défavorable.
Une limite passive n'est exécutée que si une transaction franchit strictement son prix.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict

ROLE = {"entry": "d'entrée", "stop": "de protection", "tp1": "TP1", "tp2": "TP2", "tp3": "objectif final", "exit": "de sortie", "reduce": "de réduction"}
TYP = {"market": "au marché", "limit": "à cours limité", "stop": "stop"}
LIVE = ("soumis", "accepté", "déclenché", "partiel")        # états finals : exécuté, annulé, expiré, rejeté


@dataclass
class Order:
    order_id: str
    inst: str
    role: str                 # entry | stop | tp1 | tp2 | tp3 | exit | reduce
    side: int                 # +1 achat, -1 vente
    typ: str                  # market | limit | stop
    qty: int
    rem: int
    px: int | None
    t_submit: int
    t_active: int
    t_expire: int | None = None
    trade_id: str | None = None
    intent_id: str | None = None
    status: str = "soumis"
    t_exec: int | None = None        # instant prévu d'exécution d'un ordre agressif
    reason: str = ""
    waiting: bool = False            # sortie en attente de prix fiable
    fills: list = field(default_factory=list)   # [(t, prix_ticks, quantité)]

    @property
    def live(self):
        return self.status in LIVE

    def to_dict(self):
        return asdict(self)


class Broker:
    def __init__(self, engine):
        self.e = engine
        self.orders: dict[str, Order] = {}      # tous les ordres de la séance
        self.work: dict[str, list[Order]] = {i: [] for i in engine.states}
        self.n = 0

    def submit(self, **kw) -> Order:
        """Idempotent : un order_id déjà connu renvoie l'ordre existant."""
        oid = kw.get("order_id")
        if oid in self.orders:
            return self.orders[oid]
        o = Order(rem=kw["qty"], **kw)
        self.orders[o.order_id] = o
        why = self.invalid(o)
        if why:                                 # refusé avant acceptation : jamais placé au carnet simulé
            o.status, o.reason, o.rem = "rejeté", why, 0
            self.e.log("ORDRE", o.inst, f"Ordre {ROLE.get(o.role, o.role)} rejeté : {why}", order=o.order_id, px=o.px, qty=o.qty, trade=o.trade_id)
            return o
        if o.typ == "market":
            o.t_exec = o.t_active
        self.work[o.inst].append(o)
        self.e.log("ORDRE", o.inst, f"Ordre {ROLE[o.role]} {TYP[o.typ]} soumis : {'achat' if o.side > 0 else 'vente'} de {o.qty}", order=o.order_id, px=o.px, qty=o.qty, trade=o.trade_id)
        return o

    @staticmethod
    def invalid(o: Order) -> str:
        """Motif de rejet, ou chaîne vide."""
        if o.typ not in TYP or o.role not in ROLE:
            return "type d'ordre inconnu"
        if o.side not in (1, -1):
            return "sens inconnu"
        if o.qty <= 0 or int(o.qty) != o.qty:
            return "quantité nulle ou non entière"
        if o.typ != "market" and (o.px is None or o.px <= 0 or int(o.px) != o.px):
            return "prix absent ou hors de la grille de ticks"
        return ""

    def cancel(self, o: Order, reason: str, status="annulé"):
        if o.live:
            o.status, o.reason = status, reason
            self._drop(o)
            self.e.log("ORDRE", o.inst, f"Ordre {ROLE[o.role]} {status} : {reason}", order=o.order_id, trade=o.trade_id)

    def replace(self, o: Order, qty=None, px=None):
        if qty is not None:
            o.rem = qty; o.qty = sum(f[2] for f in o.fills) + qty
        if px is not None:
            o.px = px

    def _drop(self, o):
        try:
            self.work[o.inst].remove(o)
        except ValueError:
            pass

    # --- moteur ---------------------------------------------------------------------------------
    def on_time(self, t: int, inst: str):
        """Exécute les ordres agressifs échus avec la dernière cotation connue à cet instant."""
        for o in list(self.work[inst]):
            if o.status == "soumis" and t >= o.t_active:
                o.status = "accepté"
            if o.t_exec is not None:
                if t >= o.t_exec and not o.waiting:
                    self._aggress(o, o.t_exec)
            elif o.t_expire is not None and t >= o.t_expire and o.t_exec is None:
                self.cancel(o, "validité écoulée", "expiré")
                self.e.on_order_done(o)

    def _aggress(self, o: Order, t: int):
        st = self.e.states[o.inst]
        fresh = st.q_recv is not None and t - st.q_recv <= st.cfg.quote_max_age * 1_000_000 and st.status == "ok"
        if not fresh:
            if not o.waiting:
                o.waiting = True
                self.e.log("FLUX", o.inst, "Sortie en attente de prix fiable" if o.role != "entry" else "Entrée en attente de cotation utilisable", order=o.order_id)
            return
        sz = st.asz if o.side > 0 else st.bsz
        q = min(o.rem, sz)
        px = (st.ask if o.side > 0 else st.bid) + o.side * st.cfg.slippage
        o.waiting = False
        self._fill(o, t, px, q)
        if o.live and o.rem > 0:
            o.t_exec, o.waiting = t + 1, True    # reliquat : prochaine cotation

    def on_quote(self, t, inst):
        for o in list(self.work[inst]):
            if o.t_exec is not None and t >= o.t_exec:
                self._aggress(o, t)

    def on_trade(self, t, inst, p, q):
        """Stops d'abord, objectifs ensuite."""
        W = self.work[inst]
        lat = self.e.states[inst].cfg.latency_ms * 1000
        for o in W:
            if o.typ == "stop" and o.t_exec is None and t >= o.t_active and o.side * (p - o.px) >= 0:
                o.status, o.t_exec = "déclenché", t + lat
                self.e.log("ORDRE", inst, f"Stop {ROLE[o.role]} déclenché", order=o.order_id, px=p, trade=o.trade_id)
        left = q
        for o in list(W):
            if o.typ == "limit" and o.live and t >= o.t_active and o.side * (o.px - p) > 0 and left > 0:
                k = min(o.rem, left)
                left -= k
                self._fill(o, t, o.px, k)

    def _fill(self, o: Order, t, px, q):
        q = self.e.allowed_qty(o, q)             # une sortie ne peut jamais inverser la position
        if q <= 0:
            self.cancel(o, "position déjà soldée")
            return
        o.rem -= q
        o.fills.append((t, px, q))
        o.status = "exécuté" if o.rem == 0 else "partiel"
        if o.rem == 0:
            self._drop(o)
        self.e.on_fill(o, t, px, q)
