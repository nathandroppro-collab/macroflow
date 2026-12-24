"""Temps : entiers en microsecondes UTC partout dans le moteur. Fuseaux IANA à l'affichage."""
from __future__ import annotations
import re
from datetime import datetime, date, time, timezone, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

NY, PARIS, CHICAGO = ZoneInfo("America/New_York"), ZoneInfo("Europe/Paris"), ZoneInfo("America/Chicago")
SEC = 1_000_000
MIN = 60 * SEC
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def to_us(dt: datetime) -> int:
    d = dt.astimezone(timezone.utc) - _EPOCH
    return (d.days * 86400 + d.seconds) * SEC + d.microseconds


def from_us(us: int, tz=timezone.utc) -> datetime:
    return (_EPOCH + timedelta(microseconds=us)).astimezone(tz)


def at(d: date, hhmm: str, tz=NY) -> int:
    h, m = hhmm.split(":")[:2]
    return to_us(datetime.combine(d, time(int(h), int(m)), tzinfo=tz))


def ny_date(us: int) -> date:
    return from_us(us, NY).date()


def iso(us: int | None) -> str | None:
    return None if us is None else from_us(us).isoformat().replace("+00:00", "Z")


def hm(us: int, tz=NY, sec: bool = False) -> str:
    return from_us(us, tz).strftime("%H:%M:%S" if sec else "%H:%M")


def parse_iso(s: str, tz=timezone.utc, field: str = "") -> int:
    """Date ISO vers µs UTC. Les formats ambigus (jour/mois) sont refusés plutôt que devinés."""
    s = str(s or "").strip()
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError((f"{field} : " if field else "") + (f"date « {s[:40]} » illisible, format attendu 2026-03-17T14:30:00Z" if s else "date absente")) from None
    return to_us(dt if dt.tzinfo else dt.replace(tzinfo=tz))


def zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(str(name).strip())
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise ValueError(f"fuseau « {name} » inconnu, exemple : America/New_York") from None


def number(v, field: str = "valeur") -> float:
    """Nombre saisi à la française ou à l'anglaise."""
    if v is None or str(v).strip() == "":
        raise ValueError(f"{field} : valeur absente")
    try:
        x = float(v) if isinstance(v, (int, float)) else float(re.sub(r"[\s\u00a0\u202f]", "", str(v)).replace(",", "."))
    except ValueError:
        raise ValueError(f"{field} : « {str(v)[:40]} » n'est pas un nombre") from None
    if x != x or x in (float("inf"), float("-inf")):
        raise ValueError(f"{field} : nombre non fini")
    return x
