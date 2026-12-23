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
        self.t0 = time.monotonic()

    def add(self, key, ms, n=1):
        q = self.d.get(key)
        if q is None:
            q = self.d[key] = deque(maxlen=self.cap)
        q.append((time.monotonic(), ms))
        self.count[key] = self.count.get(key, 0) + n

    def view(self, window=60):
        now = time.monotonic()
        return {k: {**quantiles([v for t, v in list(q) if t > now - window]), "total": self.count.get(k, 0)} for k, q in self.d.items()}
