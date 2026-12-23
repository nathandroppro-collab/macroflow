"""Temps : entiers en microsecondes UTC partout dans le moteur. Fuseaux IANA à l'affichage."""
from __future__ import annotations
from datetime import datetime, date, time, timezone, timedelta
from zoneinfo import ZoneInfo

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


def parse_iso(s: str, tz=timezone.utc) -> int:
    dt = datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
    return to_us(dt if dt.tzinfo else dt.replace(tzinfo=tz))
