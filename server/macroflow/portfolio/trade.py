"""Trade simulé : prix moyen, plan de sortie, P&L exact en cents. Toutes les sorties partielles y appartiennent."""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from math import ceil, floor


def split_lots(mode: str, qty: int, cfg) -> list[tuple[str, float, int]]:
    """[(rôle, objectif en R, quantité)]. 50/25/25 au plus fort reste, priorité TP1 puis TP2."""
    if qty <= 0:
        return []
    if mode == "scalping":
        return [("tp1", cfg.scalp_tp_r, qty)]
    if mode == "day":
        return [("tp3", cfg.day_tp_r, qty)]
    if qty == 1:
        return [("tp1", cfg.hyb_tp1_r, 1)]
    if qty == 2:
        return [("tp1", cfg.hyb_tp1_r, 1), ("tp3", cfg.hyb_tp3_r, 1)]
    if qty == 3:
        a = [1, 1, 1]
    else:
        raw = [qty * .5, qty * .25, qty * .25]
        a = [int(x) for x in raw]
        for i in sorted(range(3), key=lambda i: (-(raw[i] - a[i]), i))[: qty - sum(a)]:
            a[i] += 1
    return [(r, x, n) for r, x, n in zip(("tp1", "tp2", "tp3"), (cfg.hyb_tp1_r, cfg.hyb_tp2_r, cfg.hyb_tp3_r), a) if n]


@dataclass
class Trade:
    trade_id: str
    inst: str
    side: int
    strategy: str
    mode: str
    config: str
    signal_id: str
    stop0: int                    # stop initial figé
    stop: int                     # stop courant
    trigger: int
    planned_qty: int
    budget_cents: float
    tick_cents: int
    t_open: int = 0
    t_close: int | None = None
    entry_qty: int = 0
    entry_sum: int = 0
    exit_qty: int = 0
    exit_sum: int = 0
    fees: int = 0
    risk_cents: float = 0.0       # dénominateur du R net : risque initial budgété, figé
    r_ticks: float = 0.0
    hwm: int | None = None
    mfe: int = 0
    mae: int = 0
    tp1_done: bool = False
    trail_on: bool = False
    exits: list = field(default_factory=list)     # [(t, rôle, prix, qté, motif)]
    entries: list = field(default_factory=list)   # [(t, prix, qté)]
    entry_reason: str = ""
    exit_reason: str = ""
    comment: str = ""
    conditions: list = field(default_factory=list)
    label: str = ""
    rules: dict = field(default_factory=dict)     # règles de sortie de la version qui a ouvert le trade
    slip_ticks: float = 0.0       # glissement constaté vs déclenchement / niveau
    spread_ticks: float = 0.0

    @property
    def open_qty(self):
        return self.entry_qty - self.exit_qty

    @property
    def avg(self):
        return self.entry_sum / self.entry_qty if self.entry_qty else None

    def target(self, r: float) -> int:
        x = self.avg + self.side * r * self.r_ticks
        return ceil(x - 1e-9) if self.side > 0 else floor(x + 1e-9)

    def gross_cents(self, liq: int | None = None) -> int:
        """Brut total ; `liq` valorise le reliquat ouvert."""
        s = self.exit_sum + (self.open_qty * liq if self.open_qty and liq is not None else 0)
        if self.open_qty and liq is None:      # réalisé seul, au prorata du prix moyen
            return round(self.side * (self.exit_sum - self.entry_sum * self.exit_qty / self.entry_qty) * self.tick_cents)
        return self.side * (s - self.entry_sum) * self.tick_cents

    def net_cents(self, liq=None, exit_fee=0) -> int:
        return self.gross_cents(liq) - self.fees - (self.open_qty * exit_fee if liq is not None else 0)

    @property
    def r_net(self):
        return self.net_cents() / self.risk_cents if self.risk_cents else None

    def to_dict(self):
        d = asdict(self)
        d.update(avg=self.avg, open_qty=self.open_qty, gross=self.gross_cents(), net=self.net_cents(),
                 r_net=self.r_net if self.t_close else None, closed=self.t_close is not None)
        return d

    @classmethod
    def load(cls, d):
        k = cls.__dataclass_fields__
        return cls(**{a: b for a, b in d.items() if a in k})
