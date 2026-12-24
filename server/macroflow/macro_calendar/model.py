"""Événements macro versionnés, surprises et fenêtres de suspension. Aucune règle « chiffre => sens de marché »."""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from ..config import words
from ..timeutil import MIN, at, ny_date

INF = 1 << 62


@dataclass
class MacroEvent:
    event_id: str
    family: str                     # CPI, CORE_PCE, NFP, FOMC, ...
    title: str
    kind: str = "low"               # major | fomc | high | low
    country: str = "US"
    source: str = ""
    link: str = ""
    provider_id: str = ""
    period: str = ""
    unit: str = ""                  # "%", "emplois", ...
    transform: str = ""             # "variation mensuelle CVS", ...
    scheduled: int | None = None
    precision: str = "minute"       # minute | approximatif | jour (heure inconnue)
    tz: str = "America/New_York"    # fuseau dans lequel la source donne l'horaire
    status: str = "prévu"           # prévu | publié | annulé | reporté | révisé
    known_at: int = 0
    official_at: int | None = None  # heure de publication vérifiée
    received_at: int | None = None  # première réception serveur
    first_value: float | None = None
    value: float | None = None
    prev_initial: float | None = None
    prev_revised: float | None = None
    consensus_log: list = field(default_factory=list)   # [(reçu_à, valeur, 'consensus' | 'estimation personnelle')]
    provider_estimate: float | None = None
    conference: bool = False
    conf_start: int | None = None
    conf_end_sched: int | None = None
    conf_end: int | None = None     # fin confirmée
    manual_clear: int | None = None
    manual_note: str = ""
    instruments: list = field(default_factory=lambda: ["MES", "MNQ", "MGC"])
    versions: list = field(default_factory=list)
    fictive: bool = False
    version: int = 0
    version_released: int = 0       # version de la première publication
    displayed_at: int | None = None # premier affichage, horloge du jeu

    # --- mesures ------------------------------------------------------------------------------
    def frozen_consensus(self):
        """Dernier consensus reçu strictement avant la publication vérifiée ET avant la première réception."""
        lim = min(x for x in (self.official_at, self.received_at, INF) if x is not None)
        if lim == INF:
            lim = None
        elif self.official_at is None and self.scheduled is not None:
            lim = min(lim, self.scheduled)       # heure effective incertaine : borne prudente
        ok = [c for c in self.consensus_log if lim is None or c[0] < lim]
        return ok[-1] if ok else None

    def surprise(self):
        c = self.frozen_consensus()
        return None if c is None or self.first_value is None else round(self.first_value - c[1], 10)

    def revision(self):
        return None if self.prev_revised is None or self.prev_initial is None else round(self.prev_revised - self.prev_initial, 10)

    def apply(self, t: int, kind: str, d: dict):
        self.version += 1
        self.versions.append({"t": t, "type": kind, **d})
        if kind == "schedule":
            for k, v in d.items():
                if hasattr(self, k):
                    setattr(self, k, v)
            self.known_at = self.known_at or t
        elif kind == "consensus":
            self.consensus_log.append((t, d["value"], d.get("label", "consensus")))
        elif kind == "release":
            if self.received_at is None:
                self.received_at, self.official_at, self.version_released = t, d.get("official_at"), self.version
                self.first_value = d.get("value")
                self.prev_revised = d.get("prev_revised", self.prev_revised)
            self.value = d.get("value", self.value)
            self.status = "publié"
        elif kind == "revision":
            self.value, self.status = d["value"], "révisé"
        elif kind == "cancel":
            self.status = "annulé"
        elif kind == "postpone":
            self.status, self.scheduled, self.precision = "reporté", d["scheduled"], d.get("precision", "minute")
        elif kind == "conference_end":
            self.conf_end = t
        elif kind == "manual_clear":
            self.manual_clear, self.manual_note = t, d.get("note", "")

    def level(self, cfg) -> str:
        """Importance pour cet actif : la liste personnalisée de l'atelier prime sur celle du calendrier."""
        cited = lambda v: any(x == self.family.upper() or x in self.title.upper() for x in words(v))
        if cfg.macro_skip and cited(cfg.macro_skip):
            return "low"
        return "high" if self.kind == "low" and cfg.macro_add and cited(cfg.macro_add) else self.kind

    def window(self, cfg, mode: str | None = None):
        """(début, fin | None si ouverte, motif) selon ce qui est connu ; None si l'événement ne bloque pas."""
        mode = mode or cfg.macro_filter
        kind = self.level(cfg)
        if mode == "off" or kind == "low" or self.status == "annulé" or self.scheduled is None:
            return None
        b, a = {"major": (cfg.macro_major_before, cfg.macro_major_after), "fomc": (cfg.macro_fomc_before, cfg.macro_fomc_after),
                "high": (cfg.macro_high_before, cfg.macro_high_after)}[kind]
        vague = self.precision == "jour"                     # seule la date est connue : le jour entier reste incertain
        m = cfg.macro_approx if self.precision == "approximatif" else 0
        start = max(at(ny_date(self.scheduled), "00:00") if vague else self.scheduled - (b + m) * MIN, self.known_at)
        why = "heure de publication inconnue" if vague else f"horaire approximatif, marge de {m} min" if m else ""
        if kind == "fomc" and self.conference:
            fin = self.conf_end if mode == "strict" else self.conf_end_sched
            end = fin + cfg.macro_fomc_conf_after * MIN if fin else None
            why = "" if fin else "fin de la conférence non confirmée"
        elif self.received_at is not None and (mode != "calendar" or vague):
            end, why = (self.received_at if vague or m else max(self.scheduled, self.received_at)) + a * MIN, ""
        elif mode == "calendar" and not vague:
            end = self.scheduled + (a + m) * MIN
        else:
            end, why = None, ", ".join(x for x in (why, "" if mode == "calendar" else "publication non reçue") if x)
        if self.manual_clear is not None and end is None:
            end, why = self.manual_clear, "levée manuelle documentée"
        return start, end, why

    def as_dict(self):
        d = asdict(self)
        c = self.frozen_consensus()
        d.update(consensus_uncertain=bool(c) and self.received_at is not None and self.official_at is None, consensus=c[1] if c else None, consensus_at=c[0] if c else None, consensus_label=c[2] if c else None,
                 surprise=self.surprise(), revision=self.revision())
        return d


def standardized(history: list[float], s: float | None, minimum: int = 12, n: int = 24):
    """Surprise standardisée sur les surprises strictement antérieures de la même série."""
    h = history[-n:]
    if s is None or len(h) < minimum:
        return None
    m = sum(h) / len(h)
    sd = (sum((x - m) ** 2 for x in h) / (len(h) - 1)) ** 0.5
    return None if sd < 1e-12 else (s - m) / sd


class MacroBook:
    """Livre d'événements : n'applique que les messages reçus jusqu'à l'instant courant."""

    def __init__(self, messages=()):
        self.pending = sorted(messages, key=lambda m: m[0])   # (reçu_à, event_id, type, données)
        self.i = 0
        self.events: dict[str, MacroEvent] = {}

    def advance(self, t: int):
        new = []
        while self.i < len(self.pending) and self.pending[self.i][0] <= t:
            new.append(self.receive(*self.pending[self.i]))
            self.i += 1
        return new

    def receive(self, t, eid, kind, data):
        e = self.events.get(eid)
        if e is None:
            e = self.events[eid] = MacroEvent(eid, data.get("family", "?"), data.get("title", eid))
        e.apply(t, kind, data)
        return e, kind

    def next_message(self):
        return self.pending[self.i][0] if self.i < len(self.pending) else INF

    def status(self, inst: str, t: int, cfg):
        """Suspension applicable à `inst` à l'instant t, fenêtres chevauchantes fusionnées."""
        ws = []
        for e in self.events.values():
            if inst not in e.instruments:
                continue
            w = e.window(cfg)
            if w and (w[1] is not None or ny_date(e.scheduled) == ny_date(t)):
                ws.append((w[0], w[1] if w[1] is not None else INF, e, w[2]))
        act = [w for w in ws if w[0] <= t < w[1]]
        nxt = min((e for e in self.events.values() if e.scheduled and e.scheduled > t and e.status != "annulé" and inst in e.instruments), key=lambda e: e.scheduled, default=None)
        out = {"blocked": bool(act), "until": None, "open_ended": False, "reason": "", "events": [w[2].event_id for w in act],
               "next": None if nxt is None else {"event_id": nxt.event_id, "title": nxt.title, "scheduled": nxt.scheduled, "precision": nxt.precision, "kind": nxt.kind, "in_s": (nxt.scheduled - t) // 1_000_000}}
        if act:
            end = max(w[1] for w in act)
            moved = True
            while moved:                                   # fusion des fenêtres qui s'enchaînent
                moved = False
                for w in ws:
                    if w[0] <= end < w[1]:
                        end, moved = w[1], True
            out["open_ended"], out["until"] = end >= INF, None if end >= INF else end
            out["reason"] = " + ".join(w[2].title + (f" ({w[3]})" if w[3] else "") for w in act)
        return out
