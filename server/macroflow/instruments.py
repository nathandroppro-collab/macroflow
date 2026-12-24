"""Référentiel d'instruments et changement d'échéance. Aucune échéance réelle n'est codée ici."""
from __future__ import annotations
import re
from dataclasses import dataclass, field, asdict
from datetime import date

ROOTS = ("MES", "MNQ", "MGC")


@dataclass(frozen=True)
class Spec:
    root: str
    venue: str
    name: str
    tick: float
    decimals: int
    tick_cents: int     # valeur d'un tick, en cents USD par contrat
    point_cents: int    # valeur d'un point, en cents USD par contrat
    unit: str
    group: str
    qty_step: int = 1
    currency: str = "USD"

    def price(self, ticks: float) -> float:
        return round(ticks * self.tick, 6)

    def ticks(self, price: float) -> int | None:
        """Prix -> ticks entiers ; None si le prix est hors incrément."""
        k = price / self.tick
        r = round(k)
        return r if abs(k - r) < 1e-6 else None

    def fmt(self, ticks: float) -> str:
        return f"{ticks * self.tick:,.{self.decimals}f}".replace(",", " ").replace(".", ",")


SPECS: dict[str, Spec] = {
    "MES": Spec("MES", "CME", "Micro E-mini S&P 500", 0.25, 2, 125, 500, "points d'indice", "INDICES_US"),
    "MNQ": Spec("MNQ", "CME", "Micro E-mini Nasdaq-100", 0.25, 2, 50, 200, "points d'indice", "INDICES_US"),
    "MGC": Spec("MGC", "COMEX", "Micro Gold (10 onces troy)", 0.10, 1, 100, 1000, "USD par once troy", "OR"),
}


@dataclass(frozen=True)
class Contract:
    contract_id: str
    root: str
    month: str                      # AAAA-MM
    last_trade: date | None = None
    first_notice: date | None = None
    provider_id: str = ""
    fictive: bool = False
    meta: dict = field(default_factory=dict, compare=False)

    @property
    def limit_date(self) -> date | None:
        ds = [d for d in (self.last_trade, self.first_notice) if d]
        return min(ds) if ds else None

    def missing(self) -> list[str]:
        """Données critiques absentes : bloquent l'automatisation d'un contrat externe."""
        out = []
        if not self.last_trade:
            out.append("dernière date de négociation")
        if self.root == "MGC" and not self.first_notice:
            out.append("première date de notification (contrat livrable)")
        return out

    def as_dict(self):
        d = asdict(self)
        d["last_trade"] = str(self.last_trade) if self.last_trade else None
        d["first_notice"] = str(self.first_notice) if self.first_notice else None
        return d


MOIS = {c: i for i, c in enumerate("FGHJKMNQUVXZ", 1)}


def month_of(symbol: str, near: int) -> str:
    """Mois d'échéance lu dans un symbole (« MESH26 », « MES 03-26 », « MNQU6 »), en AAAA-MM ; chaîne vide s'il n'y figure pas. near : année des données, pour un millésime à un chiffre."""
    s = symbol.upper().strip()
    if m := re.search(r"^M(?:ES|NQ|GC) ?(\d\d)-(\d\d)$", s):
        return f"20{m[2]}-{m[1]}" if 1 <= int(m[1]) <= 12 else ""
    if m := re.search(r"^M(?:ES|NQ|GC)([FGHJKMNQUVXZ])(\d{1,2})$", s):
        y = 2000 + int(m[2]) if len(m[2]) == 2 else min((near // 10 * 10 + int(m[2]) + d for d in (-10, 0, 10)), key=lambda y: abs(y - near))
        return f"{y}-{MOIS[m[1]]:02d}"
    return ""


def expected_last_trade(symbol: str, near: int) -> date | None:
    """Troisième vendredi du mois d'échéance pour MES et MNQ : une proposition, à comparer à la fiche du CME. Rien pour MGC, dont la règle a changé."""
    m = month_of(symbol, near)
    if not m or symbol.upper().startswith("MGC"):
        return None
    y, k = map(int, m.split("-"))
    return date(y, k, 15 + (4 - date(y, k, 15).weekday()) % 7)


def demo_contract(root: str) -> Contract:
    return Contract(f"{root}-DEMO", root, "2099-12", date(2099, 12, 18), date(2099, 11, 30) if root == "MGC" else None,
                    f"SYNTH:{root}", True)


@dataclass
class RollDecision:
    contract: Contract | None
    reason: str
    forced: bool = False


def eligibility(c: Contract, day: date, trading_days: list[date], exclusion_days: int = 5, current: Contract | None = None) -> tuple[bool, int | None, str]:
    """(admissible, jours de marché avant la première date limite, motif)."""
    miss = c.missing()
    if miss:
        return False, None, "données absentes : " + ", ".join(miss)
    left = sum(1 for d in trading_days if day <= d < c.limit_date)
    if left < exclusion_days:
        return False, left, f"à moins de {exclusion_days} jours de marché de sa date limite"
    if current and c.month < current.month:
        return False, left, "antérieure à l'échéance en cours"
    return True, left, "admissible"


def select_contract(current: Contract | None, contracts: list[Contract], day: date, trading_days: list[date],
                    volumes: dict[date, dict[str, int]], exclusion_days: int = 5) -> RollDecision:
    """Choix d'échéance à plat, en début de séance `day`.

    volumes[d][contract_id] = volume de la séance entièrement terminée d (< day). Deux séances
    consécutives de domination sont exigées pour changer, sauf exclusion de sécurité. Jamais de
    retour vers une échéance plus ancienne.
    """
    ok = [c for c in contracts if eligibility(c, day, trading_days, exclusion_days, current)[0]]
    if not ok:
        return RollDecision(None, "Aucune échéance admissible : automatisation bloquée", True)
    past = sorted(d for d in volumes if d < day)

    def leader(d):
        cand = [c for c in ok if volumes[d].get(c.contract_id, 0) > 0]
        return max(cand, key=lambda c: (volumes[d][c.contract_id], c.month)) if cand else None

    lead = leader(past[-1]) if past else None
    still = current is not None and any(c.contract_id == current.contract_id for c in ok)
    if current is None:
        c = lead or min(ok, key=lambda c: c.month)
        return RollDecision(c, "Sélection initiale par volume de la séance précédente" if lead else "Première échéance admissible (volume inconnu)")
    if not still:
        c = lead or min(ok, key=lambda c: c.month)
        return RollDecision(c, f"Passage forcé : {current.contract_id} à moins de {exclusion_days} jours de marché de sa date limite", True)
    if lead and lead.contract_id != current.contract_id and len(past) >= 2:
        prev = leader(past[-2])
        if prev and prev.contract_id == lead.contract_id:
            return RollDecision(lead, "Deux séances consécutives de domination en volume")
    return RollDecision(current, "Échéance conservée")
