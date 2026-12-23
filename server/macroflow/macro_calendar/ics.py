"""Décodage des calendriers ICS et classement des publications officielles."""
from __future__ import annotations
import re
from datetime import datetime, timezone
from ..timeutil import to_us, NY


def decode_ics(raw: bytes | str) -> list[dict]:
    from zoneinfo import ZoneInfo
    s = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    s = re.sub(r"\r?\n[ \t]", "", s)
    out = []
    for blk in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", s, re.S):
        f = {}
        for ln in blk.strip().splitlines():
            k, _, v = ln.partition(":")
            f[k.split(";")[0].upper()] = (k, v.strip())
        if "DTSTART" not in f:
            continue
        k, v = f["DTSTART"]
        tz = re.search(r"TZID=([^;:]+)", k)
        zone = NY
        if tz:
            try:
                zone = {"US-Eastern": NY, "US/Eastern": NY}.get(tz.group(1)) or ZoneInfo(tz.group(1).strip('"'))
            except Exception:
                zone = NY
        exact = "T" in v
        dt = datetime.strptime(v.rstrip("Z"), "%Y%m%dT%H%M%S" if exact else "%Y%m%d").replace(tzinfo=timezone.utc if v.endswith("Z") else zone)
        un = lambda x: x.replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").replace("\\", "")
        out.append({"uid": f.get("UID", ("", ""))[1] or f"{v}-{f.get('SUMMARY', ('', ''))[1]}", "title": un(f.get("SUMMARY", ("", "Événement"))[1]), "scheduled": to_us(dt), "precision": "minute" if exact else "jour", "status": f.get("STATUS", ("", ""))[1], "link": f.get("URL", ("", ""))[1]})
    return sorted(out, key=lambda e: e["scheduled"])


def classify(title: str) -> tuple[str, str]:
    """(famille, importance) d'après l'intitulé officiel."""
    t = title.lower()
    for pat, fam, kind in ((r"consumer price|\bcpi\b", "CPI", "major"), (r"employment situation|nonfarm", "NFP", "major"), (r"personal income|\bpce\b", "CORE_PCE", "major"), (r"fomc|federal open market", "FOMC", "fomc"),
                           (r"producer price", "PPI", "high"), (r"gross domestic|\bgdp\b", "GDP", "high"), (r"retail sales", "RETAIL", "high"), (r"job openings|jolts", "JOLTS", "high"), (r"jobless claims|unemployment insurance", "CLAIMS", "high")):
        if re.search(pat, t):
            return fam, kind
    return "AUTRE", "low"
