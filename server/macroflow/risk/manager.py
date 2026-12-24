"""Moteur de risque partagé : budget, réservation atomique, limites journalières. Montants en cents USD."""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from ..timeutil import MIN, ny_date, hm
from ..instruments import SPECS


def unit_risk_cents(spec, dist_ticks: int, slip_total_ticks: float, fee_side_cents: int, spread_ticks: int = 0) -> float:
    """Risque par contrat : prix + glissement entrée et sortie + provision de spread + frais aller-retour."""
    return (dist_ticks + slip_total_ticks + spread_ticks) * spec.tick_cents + 2 * fee_side_cents


def size(budget: float, unit: float, max_contracts: int, margin_left: float, margin_unit: float | None) -> int:
    """Quantité entière ; 0 si un plafond l'interdit. Une marge inconnue interdit l'automatisation."""
    if budget <= 0 or unit <= 0 or margin_unit is None:
        return 0
    m = int(margin_left // margin_unit) if margin_unit > 0 else 10**9
    return max(0, min(int(budget // unit), max_contracts, m))


@dataclass
class RiskState:
    day: str = ""
    day_start_equity: int = 0
    entries: int = 0
    entries_inst: dict = field(default_factory=dict)
    consec_losses: int = 0
    paused_until: dict = field(default_factory=dict)
    locked: bool = False
    lock_reason: str = ""
    reservations: dict = field(default_factory=dict)      # intent_id -> {inst, cents, margin}


class RiskManager:
    def __init__(self, cfgs: dict, start_equity: int):
        self.cfgs, self.g = cfgs, next(iter(cfgs.values()))
        self.s = RiskState(day_start_equity=start_equity)

    def roll_day(self, t: int, equity: int) -> bool:
        d = str(ny_date(t))
        if d == self.s.day:
            return False
        self.s = RiskState(day=d, day_start_equity=equity, reservations=self.s.reservations)
        return True

    @property
    def daily_limit(self) -> float:
        return self.s.day_start_equity * self.g.daily_loss_pct / 100

    def check_daily(self, equity: int) -> bool:
        """Vrai au moment du franchissement de la perte maximale."""
        if not self.s.locked and self.s.day_start_equity - equity >= self.daily_limit:
            self.s.locked, self.s.lock_reason = True, "Perte journalière maximale atteinte"
            return True
        return False

    def on_closed(self, inst: str, net: int, t: int):
        if net < 0:
            self.s.consec_losses += 1
            self.s.paused_until[inst] = t + self.cfgs[inst].loss_pause_min * MIN
            if self.s.consec_losses >= self.g.max_consec_losses and not self.s.locked:
                self.s.locked, self.s.lock_reason = True, f"{self.s.consec_losses} trades perdants consécutifs"
        elif net > 0:
            self.s.consec_losses = 0

    def blocks(self, inst: str, t: int, open_insts: list[str], pending_insts: list[str]) -> list[dict]:
        """Conditions de portefeuille, dans l'ordre d'affichage."""
        s, c = self.s, self.cfgs[inst]
        busy = open_insts + pending_insts
        grp = SPECS[inst].group
        same = [i for i in busy if SPECS[i].group == grp and i != inst]
        pu = s.paused_until.get(inst, 0)
        C = lambda k, label, val, thr, unit, ok, act: {"key": k, "label": label, "value": val, "threshold": thr, "unit": unit, "ok": ok, "mandatory": True, "action": "" if ok else act}
        return [
            C("lock", "Limite journalière", s.lock_reason or "libre", "libre", "", not s.locked, "Blocage jusqu'à la prochaine journée de risque (00:00 New York)."),
            C("loss_pause", "Pause après perte", hm(pu) if t < pu else "aucune", "aucune", "", t >= pu, f"Reprise à {hm(pu)} New York." if t < pu else ""),
            C("entries_day", "Entrées du jour", s.entries, self.g.max_entries_day, "entrées", s.entries < self.g.max_entries_day, "Plafond quotidien atteint."),
            C("entries_inst", "Entrées du jour sur l'actif", s.entries_inst.get(inst, 0), c.max_entries_inst, "entrées", s.entries_inst.get(inst, 0) < c.max_entries_inst, "Plafond de l'actif atteint."),
            C("own", "Exposition sur l'actif", "en cours" if inst in busy else "aucune", "aucune", "", inst not in busy, "Attendre la clôture de la position ou de l'ordre en cours (aucun renfort)."),
            C("group", "Groupe Indices US (MES + MNQ)", ", ".join(same) or "libre", "libre", "", not (self.g.group_exclusive and same), f"Une seule exposition ou intention à la fois : {', '.join(same)} occupe le groupe."),
            C("positions", "Positions et intentions", len(busy), self.g.max_positions, "", len(busy) < self.g.max_positions, "Nombre maximal de positions atteint."),
        ]

    def budget(self, equity: int, open_risk: float, to_stop: float | None = None) -> dict:
        """to_stop : perte encore possible entre le prix de liquidation actuel et les stops. Le latent est déjà dans `equity`."""
        s, g = self.s, self.g
        res = sum(r["cents"] for r in s.reservations.values())
        per = s.day_start_equity * g.risk_trade_pct / 100
        glob = s.day_start_equity * g.risk_open_pct / 100 - open_risk - res
        day = self.daily_limit - (s.day_start_equity - equity) - (open_risk if to_stop is None else to_stop) - res
        return {"per_trade": per, "global_left": glob, "daily_left": day, "budget": min(per, glob, day)}

    def reserve(self, intent_id: str, inst: str, cents: float, margin: float):
        self.s.reservations[intent_id] = {"inst": inst, "cents": cents, "margin": margin}

    def release(self, intent_id: str):
        self.s.reservations.pop(intent_id, None)

    def to_dict(self):
        return asdict(self.s)

    def load(self, d):
        self.s = RiskState(**d)
