"""Scénarios nommés de la séance fictive courante. Seule la trajectoire de marché est décrite ici."""
from __future__ import annotations
from dataclasses import dataclass, field
from ..timeutil import MIN, SEC, at, hm
from ..instruments import ROOTS
from .synthetic import Seg, simulate, to_events, merge, rng, BASE, ALIGN, DEMO_DAY, next_open, regime, levels_of

D, V, H = "drift", "vwap", "hold"
UP = [Seg(4, D, .75, vol=1.2), Seg(22, D, .52, vol=1.1)]                       # tendance d'ouverture, 26 min
PULL = [Seg(6, V, 1.4, k=.45, vol=.8, noise=.4, bias=-.08), Seg(1, V, .1, k=.9, vol=.9, noise=.3, bias=-.05)]                          # retour vers le VWAP
BOUNCE = [Seg(1, D, 1.15, vol=2.6, bias=.32, noise=.25), Seg(2, D, 1.0, vol=2.4, bias=.32, noise=.25)]
RUN = [Seg(12, D, .55, vol=1.4, bias=.16), Seg(10, D, .18, vol=1.2)]
FADE = [Seg(6, D, -.75, vol=1.5, bias=-.2), Seg(8, D, -.2)]


def neg(segs):
    from dataclasses import replace
    return [replace(s, d=-s.d, gap=-s.gap, dip=-s.dip, bias=None if s.bias is None else -s.bias) for s in segs]


@dataclass
class Scenario:
    key: str
    title: str
    desc: str
    segs: dict                                 # actif -> segments
    align: dict = field(default_factory=dict)  # actif -> (minute, niveau, décalage en u)
    macro: list = field(default_factory=list)
    start: str = "10:05"                       # heure New York de mise en pause initiale
    controls: list = field(default_factory=list)
    outage: tuple | None = None                # (actif, début, fin) : messages retenus puis rattrapés
    learn: str = ""
    config: dict = field(default_factory=dict)  # réglages conseillés pour voir l'effet étudié


FLAT = [Seg(500, H, noise=.8, vol=.8)]


def _m(ev, hh, kind, **d):
    return (at(DEMO_DAY, hh) if isinstance(hh, str) else hh, ev, kind, d)


def macro_demo(hh="10:30", late=0):
    """Calendrier fictif accompagnant tous les scénarios de démonstration."""
    pre = at(DEMO_DAY, "07:00")
    T = at(DEMO_DAY, hh)
    base = dict(country="US", source="Calendrier fictif MACROFLOW", fictive=True)
    M = [(pre, "DEMO-IPC", "schedule", dict(family="CPI", title="IPC mensuel (fictif)", kind="major", unit="%", transform="variation mensuelle CVS", period="février 2026", scheduled=T, prev_initial=.2, **base)),
         (pre, "DEMO-IPC", "consensus", dict(value=.3)),
         (T + 1_200_000 + late * MIN, "DEMO-IPC", "release", dict(value=.4, prev_revised=.3, official_at=T + late * MIN)),
         (pre, "DEMO-STOCKS", "schedule", dict(family="STOCKS", title="Stocks des grossistes (fictif)", kind="low", unit="%", transform="variation mensuelle", period="janvier 2026", scheduled=at(DEMO_DAY, "11:15"), prev_initial=.1, **base)),
         (pre, "DEMO-STOCKS", "consensus", dict(value=.2, label="estimation personnelle")),
         (at(DEMO_DAY, "11:15") + 2 * SEC, "DEMO-STOCKS", "release", dict(value=.2, official_at=at(DEMO_DAY, "11:15"))),
         (at(DEMO_DAY, "13:30"), "DEMO-IPC", "revision", dict(value=.5)),
         (pre, "DEMO-FOMC", "schedule", dict(family="FOMC", title="Décision de taux (fictive)", kind="fomc", unit="%", transform="borne haute de la fourchette", period="mars 2026", scheduled=at(DEMO_DAY, "14:00"),
                                             conference=True, conf_start=at(DEMO_DAY, "14:30"), conf_end_sched=at(DEMO_DAY, "15:15"), prev_initial=4.0, **base)),
         (pre, "DEMO-FOMC", "consensus", dict(value=4.0)),
         (at(DEMO_DAY, "14:00") + 900_000, "DEMO-FOMC", "release", dict(value=4.0, official_at=at(DEMO_DAY, "14:00"))),
         (at(DEMO_DAY, "15:21"), "DEMO-FOMC", "conference_end", {})]
    return sorted(M, key=lambda m: m[0])


def pad(segs, n, r):
    """Complète la séance par un régime ordinaire."""
    k = sum(s.n for s in segs)
    return segs + (regime(r, n - k) if k < n else [])


MGC_DOWN = [Seg(30, D, -.10), Seg(38, D, -.42, vol=1.1)] + neg(PULL) + [Seg(1, D, -1.7, vol=2.0, bias=-.31, noise=.3), Seg(2, D, -1.5, vol=1.9, bias=-.31, noise=.3)] + neg(RUN)
_up = UP + PULL + BOUNCE + RUN
SHOCK = [Seg(1, D, 0, gap=-2.2, vol=4, bias=-.3, noise=2), Seg(3, D, -1.0, vol=3, bias=-.28, noise=1.6), Seg(6, D, .5, vol=2), Seg(8, H, vol=1.3)]

SCENARIOS: dict[str, Scenario] = {s.key: s for s in [
    Scenario("demo", "Parcours guidé : attente, rebond, annonce, reprise",
             "Le MES tend et revient sur son VWAP avant une annonce fictive de 10:30. Les entrées sont suspendues, les trois actifs réagissent, puis le bot redevient admissible.",
             {"MES": UP + PULL + BOUNCE + [Seg(12, D, .5, vol=1.4, bias=.15), Seg(12, H)] + SHOCK + [Seg(12, D, .62, vol=1.3), *PULL] + BOUNCE + RUN,
              "MNQ": [Seg(18, D, .45, vol=1.2), Seg(20, D, .12), Seg(22, H)] + SHOCK + [Seg(18, D, .62, vol=1.3), *PULL] + BOUNCE + RUN,
              "MGC": [Seg(40, D, -.12), Seg(50, D, -.2), Seg(40, H)] + neg(SHOCK) + [Seg(18, D, .6, vol=1.2), *PULL] + BOUNCE + RUN},
             {"MES": (33, "vah", 0), "MNQ": (100, "poc_mid", 0), "MGC": (172, "vah", 0)}, start="10:00",
             learn="Lancez l'analyse, démarrez le bot, puis avancez : le bot attend un niveau, confirme, protège, et s'arrête avant l'annonce."),
    Scenario("rebond", "Tendance haussière avec rebond", "Le MES revient sur un VWAP montant, proche de la VAH de la veille, puis repart avec un déséquilibre acheteur.",
             {"MES": _up, "MNQ": FLAT, "MGC": FLAT}, {"MES": (33, "vah", 0)}, start="09:58"),
    Scenario("rejet", "Vente avec rejet", "Le MGC baisse, remonte sur son VWAP et le rejette.", {"MES": FLAT, "MNQ": FLAT, "MGC": MGC_DOWN}, {"MGC": (75, "val", 0)}, start="09:32"),
    Scenario("fausse_cassure", "Fausse cassure", "Le MNQ casse le haut de sa plage initiale, revient dedans et invalide.",
             {"MES": FLAT, "MNQ": [Seg(15, H, noise=.6), Seg(10, D, .7, vol=2.0, bias=.2), Seg(3, D, -1.6, vol=1.6, bias=-.25), Seg(12, D, -.4), Seg(20, H)], "MGC": FLAT}, start="09:44", config={"strategy_b": True}),
    Scenario("cassure", "Cassure et nouveau test (stratégie B)", "Le MES sort de sa plage initiale avec du volume, revient tester le niveau cassé, puis repart.",
             {"MES": [Seg(15, H, noise=.55), Seg(5, D, .1, noise=.6), Seg(5, D, 1.7, vol=2.6, bias=.24, noise=.4), Seg(3, D, -2.45, vol=.8, noise=.3, bias=-.08), *BOUNCE, *RUN], "MNQ": FLAT, "MGC": FLAT},
             {"MES": (15, "vah", 1.5)}, start="09:52", config={"strategy_b": True}),
    Scenario("plat", "Marché plat", "Trois marchés sans pente : la stratégie A reste en attente.", {r: FLAT for r in ROOTS}, start="10:20"),
    Scenario("absorption", "Absorption sans confirmation", "Des ventes agressives sont absorbées près du VWAP, mais la barre suivante ne dépasse pas le sommet.",
             {"MES": UP + [Seg(6, V, 1.4, k=.45, vol=.8, noise=.4, bias=-.05), Seg(1, D, -.15, dip=1.7, bias=-.24, vol=3.4, noise=.4), Seg(1, D, -.35, bias=-.08, vol=.8, noise=.3), Seg(3, D, -.5, bias=-.2, vol=1.1), Seg(20, H)], "MNQ": FLAT, "MGC": FLAT},
             {"MES": (33, "vah", 0)}, start="10:00"),
    Scenario("groupe", "Refus MES / MNQ simultané", "Les deux indices confirment à la même minute : un seul peut occuper le groupe.",
             {"MES": _up, "MNQ": _up, "MGC": FLAT}, {"MES": (33, "vah", 0), "MNQ": (33, "vah", 0)}, start="09:58"),
    Scenario("spread", "Élargissement de spread", "Le spread du MES passe à 3 ticks au moment de la confirmation.",
             {"MES": UP + PULL + [Seg(1, D, 1.15, vol=2.6, bias=.32, noise=.25, spread=3), Seg(2, D, 1.0, vol=2.4, bias=.32, noise=.25, spread=3), Seg(3, D, .4, spread=3), Seg(20, D, .3)], "MNQ": FLAT, "MGC": FLAT},
             {"MES": (33, "vah", 0)}, start="09:58"),
    Scenario("perimee", "Donnée périmée", "Les cotations du MES se figent alors que les transactions continuent.",
             {"MES": UP + PULL + [Seg(1, D, 1.15, vol=2.6, bias=.32, noise=.25, quotes=False), Seg(2, D, 1.0, vol=2.4, bias=.32, noise=.25, quotes=False), Seg(3, D, .4, quotes=False), Seg(20, D, .3)], "MNQ": FLAT, "MGC": FLAT},
             {"MES": (33, "vah", 0)}, start="09:58"),
    Scenario("gap_stop", "Gap à travers le stop", "Après l'entrée, le prix saute sous le stop : l'exécution est dégradée.",
             {"MES": UP + PULL + BOUNCE + [Seg(1, D, .1, noise=.4), Seg(3, D, -.4, gap=-6.5, vol=3, bias=-.3), Seg(20, H)], "MNQ": FLAT, "MGC": FLAT}, {"MES": (33, "vah", 0)}, start="09:58"),
    Scenario("coupure", "Coupure puis reprise", "Le flux MES s'interrompt en position, puis rattrape son retard. Les protections restent en place.",
             {"MES": _up, "MNQ": FLAT, "MGC": FLAT}, {"MES": (33, "vah", 0)}, start="09:58", outage=("MES", "10:09:30", "10:12:20")),
    Scenario("contradictoire", "Signaux contradictoires", "Le MNQ reste au-dessus de son VWAP pendant que le flux vend nettement.",
             {"MES": UP + [Seg(12, D, .1, bias=-.3, vol=1.4), Seg(30, H)], "MNQ": UP + [Seg(14, D, .12, bias=-.33, vol=1.5), Seg(30, H)], "MGC": FLAT}, start="10:08"),
    Scenario("incomplet", "Données manquantes", "Un quart du volume du MGC n'a pas d'agresseur connu : l'analyse stricte devient N/D.",
             {"MES": UP + [Seg(30, D, .2)], "MNQ": UP + [Seg(30, H)], "MGC": [Seg(320, H, unk=.28)]}, start="10:10"),
]}


def build(sc: Scenario, prev, window, seed="demo", day=DEMO_DAY):
    """Événements de la séance courante du scénario, translatés pour approcher les niveaux de la veille.

    prev : {actif: Ticks de la veille} ; window(actif, jour) : fenêtre de référence. Aucun réglage utilisateur n'intervient.
    """
    out = []
    for root in ROOTS:
        w = window(root, day)
        r = rng(seed, sc.key, root)
        p0 = next_open(root, int(prev[root].tp[-1]), seed, day)
        ext0 = min(w.start, at(day, "08:00"))
        n0 = (w.start - ext0) // MIN
        pre = simulate(root, ext0, [Seg(n0, H, vol=.25, noise=.6)], p0, r, 390, vscale=.35) if n0 else None
        if n0:
            p0 = int(pre.tp[-1])
        tk = simulate(root, w.start, pad(list(sc.segs[root]), w.slots, r), p0, r, w.slots)
        if root in sc.align:
            m, lv, off = sc.align[root]
            k = ALIGN[root]
            sh = round((levels_of(prev[root], root)[lv] + off * BASE[root][1] - tk.vwap_path[m]) / k) * k
            tk.shift(sh)
            if n0:
                pre.shift(sh)
        if n0:
            tk = pre.concat(tk)
        ev = [e for e in to_events(tk, root, f"{sc.key}:{root}:") if e[3] < w.end + 5 * MIN]
        if sc.outage and sc.outage[0] == root:
            ev = outage(ev, root, *(at(day, x[:5]) + int(x[6:]) * SEC for x in sc.outage[1:]))
        out.append(ev)
    return merge(out)


def outage(ev, root, a, b):
    """Coupure de [a, b[ : messages retenus puis livrés en rafale, encadrés par les commandes de contrôle."""
    c, n = b, 0                                 # le rattrapage englobe ce qui arrive pendant qu'il s'écoule
    while (k := sum(1 for e in ev if a <= e[0] < c)) != n:
        n, c = k, b + k * 200
    held = [(b + i * 200,) + e[1:] for i, e in enumerate(e for e in ev if a <= e[0] < c)]
    return [e for e in ev if e[0] < a] + [(a, 2, root, a, None, "disconnect")] + held + [(c, 2, root, c, None, "resync")] + [e for e in ev if e[0] >= c]


INCIDENTS = {"coupure": "Coupure du flux puis rattrapage", "trou": "Messages perdus (trou de séquence)", "spread": "Élargissement du spread", "fige": "Cotations figées", "saut": "Saut de prix"}


def inject(ev, i, t, root, kind, seconds=60, ticks=4):
    """Incident simulé sur les événements à venir d'un actif, à partir de l'indice i. Renvoie une nouvelle liste."""
    if kind not in INCIDENTS:
        raise ValueError("Incident inconnu")
    done, todo = ev[:i], ev[i:]
    mine, rest = [e for e in todo if e[2] == root], [e for e in todo if e[2] != root]
    end = t + int(seconds) * SEC
    if kind == "coupure":
        mine = outage(mine, root, t + 1, end)
    elif kind == "trou":                         # quelques messages manquent ; la resynchronisation arrive à la fin du délai
        k = [j for j, e in enumerate(mine) if e[1] in (0, 1)][:7]
        mine = [e for j, e in enumerate(mine) if j not in set(k)]
        mine = [e for e in mine if e[0] < end] + [(end, 2, root, end, None, "resync")] + [e for e in mine if e[0] >= end]
    elif kind == "spread":
        n = max(1, int(ticks))
        mine = [(*e[:5], e[5] - n // 2, e[6], e[7] + n - n // 2, e[8]) if e[1] == 0 and e[0] < end else e for e in mine]
    elif kind == "fige":
        mine = [e for e in mine if e[1] != 0 or e[0] >= end]
        if mine:                                 # les numéros retirés ne doivent pas passer pour un trou de séquence
            mine = [(e[0], e[1], e[2], e[3], None, *e[5:]) if e[1] in (0, 1) else e for e in mine]
    else:
        k = int(ticks)
        mine = [(*e[:5], e[5] + k, e[6], e[7] + k, e[8]) if e[1] == 0 else (*e[:5], e[5] + k, *e[6:]) if e[1] == 1 else e for e in mine]
    return done + merge([mine, rest])
