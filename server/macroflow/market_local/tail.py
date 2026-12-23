"""Lecture d'un fichier local mis à jour en continu. Seule source « continue » admise dans cette version."""
from __future__ import annotations
from pathlib import Path
from zoneinfo import ZoneInfo
from ..instruments import SPECS
from ..adapters.files import SIDES, _time, root_of


class Tail:
    """Lecteur de fichier local mis à jour en continu (CSV unifié T/Q), avec point de contrôle et dédoublonnage.

    Lignes : T,event_time,received_at,instrument,sequence,trade_id,price,quantity,side
             Q,event_time,received_at,instrument,sequence,bid,bid_size,ask,ask_size
    """

    def __init__(self, path, offset=0):
        self.path, self.offset, self.buf, self.errors = Path(path), offset, b"", 0

    def poll(self, limit=1 << 20) -> list[tuple]:
        try:
            size = self.path.stat().st_size
        except FileNotFoundError:
            return []
        if size < self.offset:                       # fichier tronqué ou remplacé
            raise RuntimeError("Fichier source tronqué : flux bloqué, nouvelle séquence à vérifier")
        with self.path.open("rb") as f:
            f.seek(self.offset)
            chunk = f.read(limit)
        self.offset += len(chunk)
        *lines, self.buf = (self.buf + chunk).split(b"\n")
        out = []
        for ln in lines:
            try:
                x = ln.decode("utf-8").strip().split(",")
                if len(x) < 9 or x[0] not in "TQ":
                    if ln.strip() and x[0] not in ("type", "kind"):
                        self.errors += 1
                    continue
                r = root_of(x[3])
                sp = SPECS[r]
                Z = ZoneInfo("UTC")
                t, rv, sq = _time(x[1], Z), _time(x[2], Z) if x[2] else None, int(x[4]) if x[4] else None
                if x[0] == "T":
                    ev = (rv or t, 1, r, t, sq, sp.ticks(float(x[6])), int(x[7]), SIDES[x[8].upper()], x[5] or None)
                else:
                    ev = (rv or t, 0, r, t, sq, sp.ticks(float(x[5])), int(x[6]), sp.ticks(float(x[7])), int(x[8]))
                if None in (ev[5], ev[7]):
                    raise ValueError("prix hors incrément")
                out.append(ev)
            except Exception:
                self.errors += 1
        return out

    @property
    def backlog(self):
        """Octets présents dans le fichier et pas encore lus."""
        try:
            return max(0, self.path.stat().st_size - self.offset)
        except FileNotFoundError:
            return 0

    @property
    def checkpoint(self):
        return self.offset - len(self.buf)
