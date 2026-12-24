"""Mesures de latence et de débit. Les durées locales utilisent l'horloge monotone ; un écart non mesurable reste inconnu."""
from __future__ import annotations
import time
from collections import deque


def quantiles(xs):
    if not xs:
        return {"n": 0, "p50": None, "p95": None, "p99": None, "max": None}
    s = sorted(xs)
    q = lambda p: s[min(len(s) - 1, int(p * (len(s) - 1) + .5))]
    return {"n": len(s), "p50": q(.5), "p95": q(.95), "p99": q(.99), "max": s[-1]}


class Meter:
    def __init__(self, keep_s=900, cap=60000):
        self.d: dict[str, deque] = {}
        self.keep, self.cap = keep_s, cap
        self.count: dict[str, int] = {}
        self.wall0, self.mono0 = time.time(), time.monotonic()

    def add(self, key, value, n=1):
        """value : mesure (ms ou nombre) ; n : événements représentés par cette mesure, pour le débit."""
        q = self.d.get(key)
        if q is None:
            q = self.d[key] = deque(maxlen=self.cap)
        q.append((time.monotonic(), value, n))
        self.count[key] = self.count.get(key, 0) + n

    def view(self, window=60):
        now = time.monotonic()
        out = {}
        for k, q in list(self.d.items()):
            w = [x for x in list(q) if x[0] > now - window]
            out[k] = {**quantiles([v for _, v, _ in w]), **({"over_10s": sum(v > 10_000 for _, v, _ in w), "over_20s": sum(v > 20_000 for _, v, _ in w)} if k.startswith("analyse_") else {}), "total": self.count.get(k, 0), "rate": round(sum(n for *_, n in w) / window, 1)}
        return out

    def drift_ms(self):
        """Écart entre l'horloge murale et l'horloge monotone depuis le démarrage."""
        return round(((time.time() - self.wall0) - (time.monotonic() - self.mono0)) * 1000, 2)
