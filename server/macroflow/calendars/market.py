"""Calendriers de séance. Le calendrier DÉMO est fictif et calculé par règles ; un calendrier externe s'importe."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date, timedelta
from ..timeutil import at, MIN, NY, CHICAGO


@dataclass(frozen=True)
class Window:
    """Fenêtre d'étude d'une séance, bornes en µs UTC."""
    day: date
    start: int
    end: int
    first_entry: int
    last_entry: int      # borne exclue
    flat: int            # clôture forcée
    early: bool = False

    @property
    def slots(self) -> int:
        return (self.end - self.start) // MIN


def _nth(y, m, wd, n):
    d = date(y, m, 1)
    d += timedelta((wd - d.weekday()) % 7)
    return d + timedelta(7 * (n - 1))


def _easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mo, da = divmod(h + l - 7 * m + 114, 31)
    return date(y, mo, da + 1)


def _obs(d):
    return d - timedelta(1) if d.weekday() == 5 else d + timedelta(1) if d.weekday() == 6 else d


def rule_holidays(y: int) -> set[date]:
    last_mon_may = max(d for d in (date(y, 5, 31) - timedelta(i) for i in range(7)) if d.weekday() == 0)
    return {_obs(date(y, 1, 1)), _nth(y, 1, 0, 3), _nth(y, 2, 0, 3), _easter(y) - timedelta(2), last_mon_may,
            _obs(date(y, 6, 19)), _obs(date(y, 7, 4)), _nth(y, 9, 0, 1), _nth(y, 11, 3, 4), _obs(date(y, 12, 25))}


class MarketCalendar:
    """known=False => l'automatisation externe est bloquée pour la date."""

    def __init__(self, name: str, holidays: set[date] | None = None, early: dict[date, str] | None = None,
                 tz: str = "America/New_York", rules: bool = False, days: set[date] | None = None):
        self.name, self.rules, self.tz = name, rules, (CHICAGO if tz == "America/Chicago" else NY)
        self.holidays, self.early, self.days = holidays or set(), early or {}, days

    @classmethod
    def demo(cls):
        return cls("Calendrier fictif MACROFLOW (règles)", rules=True)

    @classmethod
    def from_dict(cls, d: dict):
        p = date.fromisoformat
        return cls(d.get("name", "import"), {p(x) for x in d.get("holidays", [])},
                   {p(k): v for k, v in d.get("early_closes", {}).items()}, d.get("timezone", "America/New_York"),
                   bool(d.get("rules")), {p(x) for x in d["days"]} if d.get("days") else None)

    def early_close(self, d: date) -> int | None:
        if d in self.early:
            return at(d, self.early[d], self.tz)
        if self.rules and (d == _nth(d.year, 11, 3, 4) + timedelta(1) or (d.month, d.day) == (12, 24)):
            return at(d, "13:00", NY)
        return None

    def is_open(self, d: date) -> bool:
        if self.days is not None:
            return d in self.days
        return d.weekday() < 5 and d not in self.holidays and not (self.rules and d in rule_holidays(d.year))

    def known(self, d: date) -> bool:
        return self.days is None or d in self.days

    def trading_days(self, start: date, n: int) -> list[date]:
        out, d, step = [], start, timedelta(1 if n > 0 else -1)
        while len(out) < abs(n):
            if self.is_open(d):
                out.append(d)
            d += step
        return out if n > 0 else out[::-1]

    def window(self, d: date, p: dict) -> Window | None:
        """p : session_start, session_end, first_entry, last_entry, force_flat (HH:MM New York)."""
        if not self.is_open(d):
            return None
        s, e, fe, le, fl = (at(d, p[k]) for k in ("session_start", "session_end", "first_entry", "last_entry", "force_flat"))
        ec = self.early_close(d)
        early = ec is not None and ec < e
        if early:
            e, le, fl = ec, min(le, ec - 20 * MIN), min(fl, ec - 5 * MIN)
        return Window(d, s, e, fe, max(fe, le), fl, early)
