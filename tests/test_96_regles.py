"""Chapitres 06 à 09, règle par règle. Les règles d'entrée sont jugées sur des barres écrites à la main, à l'achat puis à la vente."""
from types import SimpleNamespace as NS
import pytest
from helpers import *
from macroflow.portfolio.trade import split_lots
from macroflow.risk.manager import RiskManager, size, unit_risk_cents
from macroflow.strategies.rules import StrategyBook

W0 = at(DEMO_DAY, "10:00")
SIDES = pytest.mark.parametrize("side", [1, -1])


class Lab:
    """Actif réduit à ce que lisent les règles. Écrit pour un achat ; `side = -1` donne le miroir exact autour de 1000 ticks."""

    def __init__(self, side=1, **cfg):
        self.side, self.log_ = side, []
        m = lambda p: p if side > 0 else 2000 - p
        L = {"poc_mid": m(1000), "vah": m(1010), "val": m(990)}
        if side < 0:
            L = {"poc_mid": L["poc_mid"], "vah": L["val"], "val": L["vah"]}
        self.st = NS(cfg=effective(with_values(default_doc(), **cfg), "MES"), spec=SPECS["MES"], prev_levels=L, atr={1: NS(value=4.0), 5: NS(value=20.0)}, cur=NS(day=DEMO_DAY, minutes=[]), bars={5: [], 15: []})
        self.st.tolerance = lambda a=None: InstrumentState.tolerance(self.st, a)
        self.st.last_tf = lambda tf: self.st.bars[tf][-1] if self.st.bars[tf] else None
        self.book = StrategyBook(NS(states={"MES": self.st}, log=lambda *a, **k: self.log_.append(a[2]), run_id="r"))
        self.book.skip = ()
        self.tf(5); self.tf(15)
        self.bar(1015, 1050, 1012, 1015)                       # départ hors de la zone, sommet de séance à 1050

    def tf(self, n, S=.20, c=1015, vwap=1008, atr=20.0, end=W0, rvol=1.0):
        m = self.m
        self.st.bars[n].append(NS(ses=DEMO_DAY, start=end - n * MIN, end=end, complete=True, S=self.side * S, c=m(c), vwap=m(vwap), atr=atr, rvol=rvol))

    def m(self, p):
        return p if self.side > 0 else 2000 - p

    def bar(self, o, h, l, c, vwap=1008, d3=.30, rvol=1.5, stack=3, absorb=False):
        M, m = self.st.cur.minutes, self.m
        t = W0 - MIN + len(M) * MIN
        b = NS(start=t, end=t + MIN, o=m(o), c=m(c), h=max(m(h), m(l)), l=min(m(h), m(l)), vwap=m(vwap), d3=None if d3 is None else self.side * d3, rvol=rvol, empty=False, stk_b=[], stk_s=[], ab_conf=self.side if absorb else 0)
        if stack:
            setattr(b, "stk_b" if self.side > 0 else "stk_s", [(0, 0, stack)])
        M.append(b)
        return self.book.step("MES", self.st, b) if len(M) > 1 else []


GOOD = dict(o=1010, h=1013, l=1009, c=1012)                        # V = 1008, A = 20 donc T = 3 : zone de 1005 à 1011


@SIDES
def test_a_signal_de_reference(side):
    """Contact, confirmation dans la même minute : déclenchement un tick au-delà, stop derrière la séquence, quantités miroir."""
    x = Lab(side); s, = x.bar(**GOOD)
    assert s.status == "détecté" and s.side == side and s.T == 3 and s.V == x.m(1008) and s.level == ("vah" if side > 0 else "val")
    assert (s.trigger, s.stop, s.dist, s.invalid) == (x.m(1014), x.m(1008), 6, x.m(1009))


@SIDES
@pytest.mark.parametrize("why, prep", [
    ("pente sous le seuil", lambda x: x.tf(5, S=.099)), ("clôture 5 min du mauvais côté", lambda x: x.tf(5, c=1008)), ("clôture 15 min du mauvais côté", lambda x: x.tf(15, c=1007)),
    ("niveau à 0,50 ATR exactement", lambda x: x.st.prev_levels.update({k: x.m(1018 if k != "poc_mid" else 1040) for k in x.st.prev_levels})), ("départ sur le bord de la zone", lambda x: x.bar(1013, 1014, 1012, 1012, vwap=1009))])
def test_a_contexte_et_zone(side, why, prep):
    """Chaque condition de contexte manquante suffit à écarter le contact."""
    x = Lab(side); prep(x)
    assert x.bar(**GOOD) == [], why


@SIDES
def test_a_seuils_inclus(side):
    """S = 0,10, D3 et RVOL au seuil exact sont acceptés ; contact au bord extérieur de la zone accepté."""
    x = Lab(side); x.tf(5, S=.10); c = x.st.cfg
    assert len(x.bar(1012, 1014, 1011, 1013, d3=c.d3_min, rvol=c.rvol_min)) == 1
    y = Lab(side); assert y.bar(1013, 1014, 1012, 1013) == [] and not y.book.setups                      # un tick au-delà : aucun contact


@SIDES
@pytest.mark.parametrize("miss", [dict(d3=.09), dict(d3=None), dict(rvol=1.09), dict(stack=0), dict(o=1012, c=1012), dict(vwap=1012), dict(c=1008, o=1007, l=1006)])
def test_a_confirmation_simultanee(side, miss):
    """Il manque un seul critère : pas de signal, la zone reste ouverte. L'absorption confirmée remplace l'empilement, elle seule."""
    x = Lab(side); assert x.bar(**{**GOOD, **miss}) == [] and len(x.book.setups) == 1
    y = Lab(side); assert len(y.bar(**GOOD, stack=0, absorb=True)) == 1


@SIDES
def test_a_trois_barres_puis_expiration(side):
    """Contact, puis deux minutes au plus. La zone ne bouge pas pendant l'attente ; un nouveau signal exige un nouveau départ de l'extérieur."""
    no = dict(o=1008, h=1011, l=1007, c=1010, stack=0)                                                     # touche la zone et clôture dedans
    x = Lab(side); x.bar(**no); x.bar(**no); s, = x.bar(**{**GOOD, "vwap": 1010, "l": 1006}); assert s.V == x.m(1008) and s.T == 3 and s.stop == x.m(1005)
    y = Lab(side); [y.bar(**no) for _ in range(3)]; assert not y.book.setups and "expirée" in y.log_[-1]
    assert y.bar(**{**GOOD, "c": 1011}) == [] and not y.book.setups                                        # la clôture précédente est restée dans la zone
    y.bar(1012, 1016, 1012, 1016); s, = y.bar(**GOOD); assert s.status == "détecté"


@SIDES
def test_a_invalidation_prioritaire(side):
    """Clôture sous V − T ou contexte 5 min inversé : annulation, même si la barre confirme par ailleurs."""
    x = Lab(side); x.bar(**{**GOOD, "stack": 0}); assert x.bar(1006, 1007, 1003, 1004) == [] and not x.book.setups and "invalidation" in x.log_[-1]
    y = Lab(side); y.bar(**{**GOOD, "stack": 0}); y.tf(5, S=-.02, end=W0 + 2 * MIN); assert y.bar(**GOOD) == [] and "contexte 5 min inversé" in y.log_[-1]
    z = Lab(side); z.bar(**{**GOOD, "stack": 0}); z.bar(1009, 1010, 1005, 1006, stack=0); assert z.book.setups                                   # clôture à V − 2 : encore dans la tolérance


@SIDES
def test_a_stop_minimal_maximal(side):
    """Distance minimale de 0,50 ATR 1 min, arrondie au tick supérieur ; refus au-delà de 1,50 ATR 5 min."""
    x = Lab(side); x.st.atr[1].value = 13.1; s, = x.bar(**GOOD); assert s.dist == 7 and s.stop == x.m(1007)
    y = Lab(side); y.st.atr[5].value = 4.0; s, = y.bar(**GOOD); assert s.status == "détecté" and s.dist == 6           # 1,5 x 4 = 6 : encore admis
    z = Lab(side); z.st.atr[5].value = 3.9; s, = z.bar(**GOOD); assert s.status == "refusé" and "Distance du stop" in s.reason


@SIDES
def test_a_espace_disponible(side):
    """Prochain niveau à moins de 1 R : refus. Niveaux de la zone de contact et barre de confirmation ignorés. Sans niveau : accepté, ou refusé par la variante."""
    x = Lab(side); x.st.cur.minutes[0].h, x.st.cur.minutes[0].l = (1019, 1012) if side > 0 else (988, 981); s, = x.bar(**GOOD); assert s.status == "refusé" and s.space_r == pytest.approx(5 / 6)
    y = Lab(side); y.st.cur.minutes[0].h, y.st.cur.minutes[0].l = (1020, 1012) if side > 0 else (988, 980); s, = y.bar(**GOOD); assert s.status == "détecté" and s.space_r == 1.0
    for variant, status in ((False, "détecté"), (True, "refusé")):
        z = Lab(side, space_unknown_reject=variant); z.st.cur.minutes[0].h, z.st.cur.minutes[0].l = (1013, 1012) if side > 0 else (988, 987); s, = z.bar(**GOOD); assert s.space_r is None and s.status == status


def test_b_cassure_et_nouveau_test():
    """Plage des 15 premières minutes, clôture 5 min au-delà d'un tick avec volume, retour dans les cinq minutes, un seul essai."""
    def lab(rvol=1.5, c5=1022, S=.10):
        x = Lab(strategy_a=False, strategy_b=True); x.st.cur.minutes.clear(); x.st.bars[5].clear(); t0 = W0 - MIN
        for i in range(15):
            x.bar(1010, 1020 if i == 4 else 1012, 1008, 1010, stack=0)
        for i in range(5):
            if i == 4:
                x.tf(5, S=S, c=c5, end=t0 + 20 * MIN, rvol=rvol)
            x.bar(1018, 1023, 1017, 1022, stack=0)
        return x
    back = dict(o=1021, h=1024, l=1020, c=1023)
    x = lab(); s, = x.bar(**back); assert s.strat == "B" and s.V == 1020 and s.trigger == 1025 and x.book.b_state["MES"][1] == "fini" and x.bar(**back) == []
    assert lab(rvol=1.49).bar(**back) == [] == lab(c5=1021).bar(**back) == lab(S=.09).bar(**back)                    # volume, un tick de trop peu, pente
    y = lab(); [y.bar(1026, 1028, 1025, 1027, stack=0) for _ in range(5)]; assert y.bar(**back) == []                 # retour trop tardif
    z = lab(); z.bar(1018, 1019, 1015, 1016, stack=0); assert z.book.b_state["MES"][1] == "fini" and z.bar(**back) == []      # clôture repassée sous H − T


# --- Arbitrage, attente et déclenchement ---------------------------------------------------------------------------
def pending(e, r="MES", **kw):
    s = signal(e, r, **kw); e._arbitrate([s], e.now); assert s.status == "ordre en attente", s.reason
    return s


def fresh(e, t):
    for r in ROOTS:
        quote(e, r, e.states[r].last, t)
    e.advance(t)


def test_conflit_de_sens_et_priorite_a():
    """Achat et vente simultanés sur un actif : deux refus. A et B dans le même sens : A seule."""
    e = engine(); a, b = signal(e, side=1), signal(e, side=-1)
    assert e._filter_conflicts("MES", [a, b]) == [] and {a.status, b.status} == {"refusé"} and "simultanés" in a.reason
    x, y = signal(e, strat="B"), signal(e, strat="A")
    assert e._filter_conflicts("MES", [x, y]) == [y] and x.reason == "priorité à la stratégie A"


def test_deux_actifs_departages_par_le_cout_puis_l_ordre():
    """Même minute, plusieurs actifs : le coût relatif au risque le plus faible passe d'abord ; à égalité, MES, MNQ puis MGC."""
    e = engine(); a, b = signal(e, "MES", dist=8), signal(e, "MNQ", dist=80); e._arbitrate([a, b], e.now)
    assert b.cost_ratio < a.cost_ratio and b.status == "ordre en attente" and "Groupe Indices US" in a.reason
    e = engine(); L = [signal(e, r) for r in ("MGC", "MNQ", "MES")]
    for r in ROOTS:                                                                        # coûts rendus proportionnels à la valeur du tick : égalité parfaite
        e.cfg[r].fee_side_cents, e.cfg[r].slippage = e.states[r].spec.tick_cents, 1
    e._arbitrate(L, e.now); assert len({s.cost_ratio for s in L}) == 1 and [s.inst for s in L] == ["MES", "MNQ", "MGC"] and [s.status for s in L] == ["ordre en attente", "refusé", "ordre en attente"]


def test_validite_de_deux_minutes_sans_reactivation():
    """Stop d'entrée valable deux minutes. Expiré, il ne revient jamais, même si le prix passe ensuite."""
    e = engine(); s = pending(e); t = e.now
    for k in range(1, 121):
        fresh(e, t + k * SEC)
    assert s.status == "expiré" and not e.intents and not e.risk.s.reservations
    trade(e, "MES", s.trigger + 2, t + 125 * SEC); fresh(e, t + 127 * SEC); assert not e.trades and s.status == "expiré"
    e._place(s, e.now, 10_000); assert e.broker.orders["O:" + s.signal_id + ":E"].status == "expiré" and not [o for o in e.broker.work["MES"] if o.role == "entry"]


@SIDES
def test_creux_d_invalidation_casse_avant_le_declenchement(side):
    e = engine(); s = pending(e, side=side); trade(e, "MES", s.invalid, e.now + SEC); assert e.intents
    trade(e, "MES", s.invalid - side, e.now + SEC); assert s.status == "annulé" and "invalidation" in s.reason and not e.risk.s.reservations


@pytest.mark.parametrize("why, do", [
    ("Spread", lambda e, t: quote(e, "MES", e.states["MES"].last, t, sp=3)), ("cotation", lambda e, t: None), ("macro", lambda e, t: e.command("macro", event_id="Z", kind="schedule", data=dict(family="CPI", title="Annonce inattendue", kind="major", unit="%", scheduled=t))),
    ("trou", lambda e, t: e._control("MES", e.states["MES"], "gap")), ("pause", lambda e, t: e.command("pause"))])
def test_blocage_pendant_l_attente(why, do):
    """Spread élargi, cotation figée, annonce inattendue, trou de données ou pause : l'ordre d'entrée non exécuté est annulé et son risque libéré."""
    e = engine(); s = pending(e); t = e.now
    for k in range(1, 6):
        for r in ("MNQ", "MGC"):
            quote(e, r, e.states[r].last, t + k * SEC)
        do(e, t + k * SEC) if k == 1 else None
        e.advance(t + k * SEC + 10)
    assert s.status == "annulé" and why.lower() in s.reason.lower() and not e.intents and not e.risk.s.reservations and not e.trades, s.reason


def test_entree_declenchee_sans_cotation_annulee():
    """Stop d'entrée touché alors que la cotation est périmée : aucun prix inventé, aucune exécution tardive au retour des cotations."""
    e = engine(); s = pending(e); t = e.now
    trade(e, "MES", s.trigger, t + 3 * SEC); e.advance(t + 6 * SEC); assert s.status == "annulé" and not e.trades
    quote(e, "MES", s.trigger + 40, t + 60 * SEC); e.advance(t + 61 * SEC); assert not e.trades and not e.intents


@SIDES
def test_stop_jamais_eloigne_apres_execution(side):
    """Écart d'exécution : la distance réelle est recalculée, le stop reste où il était."""
    e = engine(); s = pending(e, side=side); trade(e, "MES", s.trigger, e.now + SEC); quote(e, "MES", s.trigger + (2 if side > 0 else -3), e.now + 100_000); e.advance(e.now + SEC); tr = next(iter(e.trades.values()))
    assert tr.stop == tr.stop0 == s.stop and tr.r_ticks == side * (tr.avg - s.stop) > s.dist
    assert sum(o.rem for o in e.broker.work["MES"] if o.role == "stop") == tr.open_qty


# --- Sorties ---------------------------------------------------------------------------------------------------------
def goto(e, r, p, t, side=1, q=50):
    """Cotation puis transaction au prix demandé, du côté défavorable à la position."""
    quote(e, r, p - (0 if side > 0 else 1), t); trade(e, r, p, t + 10, q, side)


def bar5(e, r="MES", side=1, S=.2, over=5, atr=20.0):
    st = e.states[r]; w = float(st.last)
    st.bars[5].append(NS(ses=st.cur.day, start=e.now - 5 * MIN, end=e.now, complete=True, S=side * S, c=w + side * over, vwap=w, atr=atr, rvol=1.0))


@SIDES
def test_sorties_par_mode(side):
    """Scalping : +1 R. Day trading : +3 R. Hybride : 50/25/25 à +1, +2 et +5 R. Le stop initial est le même partout."""
    P = {}
    for mode in ("scalping", "day", "hybrid"):
        e = engine(("MES",), exit_mode=mode, isolated=True); tr = enter(e, side=side, dist=8); R = tr.r_ticks
        P[mode] = {o.role: (side * (o.px - tr.avg) / R, o.qty) for o in e.broker.work["MES"] if o.typ == "limit"}
        assert [o.px for o in e.broker.work["MES"] if o.typ == "stop" and o.role == "stop"] == [tr.stop0]
    r = lambda d: {k: (round(a), q) for k, (a, q) in d.items()}
    assert r(P["scalping"]) == {"tp1": (1, 4)} and r(P["day"]) == {"tp3": (3, 4)} and r(P["hybrid"]) == {"tp1": (1, 2), "tp2": (2, 1), "tp3": (5, 1)}


def test_duree_maximale_du_scalp():
    """Huit minutes au plus pour le scalping et l'hybride avant TP1 ; jamais pour le day trading."""
    for mode, out in (("scalping", True), ("hybrid", True), ("day", False)):
        e = engine(("MES",), exit_mode=mode, isolated=True); tr = enter(e); t = tr.t_open
        for k in range(1, 8 * 60 + 4):
            quote(e, "MES", e.states["MES"].last, t + k * SEC)
        assert bool(e.closed) is out and (not out or e.closed[0].exit_reason == "durée maximale du scalp" and 480 * SEC <= e.closed[0].t_close - t < 482 * SEC), mode


@SIDES
def test_sortie_sur_cloture_opposee(side):
    """Clôture 1 min opposée au VWAP avec D3 contraire : sortie. Une seule des deux conditions ne suffit pas."""
    for d3, over, out in ((-.10, -1, True), (-.09, -1, False), (-.10, 1, False), (None, -1, False)):
        e = engine(("MES",), exit_mode="scalping", isolated=True); tr = enter(e, side=side); st = e.states["MES"]
        e._exit_on_close(tr, st, NS(start=tr.t_open, end=tr.t_open + MIN, c=1000 + side * over, vwap=1000.0, d3=None if d3 is None else side * d3))
        assert bool([o for o in e.broker.orders.values() if o.role == "exit"]) is out, (d3, over)


def test_continuation_apres_tp1():
    """Après TP1 : clôture 5 min du bon côté, S favorable, RVOL cumulé au seuil du profil et D3 du bon signe. Il en manque un : sortie du reste."""
    for S, over, rv, d3, keep in ((.01, 1, 1.05, .01, True), (0, 1, 1.05, .01, False), (.01, 0, 1.05, .01, False), (.01, 1, 1.04, .01, False), (.01, 1, 1.05, 0, False), (.01, 1, None, .01, False)):
        e = engine(("MES",), exit_mode="hybrid", isolated=True); tr = enter(e, dist=8); st = e.states["MES"]
        bar5(e, S=S, over=over); m = st.cur.minutes[-1]; m.rvol_cum, m.d3 = rv, d3
        goto(e, "MES", tr.target(1) + 1, e.now + SEC)
        assert tr.tp1_done and bool([o for o in e.broker.orders.values() if o.role == "exit"]) is not keep, (S, over, rv, d3)
        assert tr.stop == tr.stop0                                                          # atteindre TP1 ne déplace pas le stop à l'entrée


@SIDES
def test_stop_suiveur(side):
    """Activé à +1,5 R observé, à 1,5 ATR 5 min du meilleur prix, recalculé aux clôtures de cinq minutes et jamais éloigné."""
    e = engine(("MES",), exit_mode="day", isolated=True); tr = enter(e, side=side, dist=10); st, a = e.states["MES"], tr.avg; b = lambda: NS(start=e.now - MIN, end=st.bars[5][-1].end, c=0, vwap=0.0, d3=None)
    goto(e, "MES", int(a + side * 1.4 * tr.r_ticks), e.now + SEC, side); bar5(e, side=side, atr=4.0); e._exit_on_close(tr, st, b()); assert not tr.trail_on and tr.stop == tr.stop0
    top = int(a + side * 2.5 * tr.r_ticks); goto(e, "MES", top, e.now + SEC, side); assert tr.trail_on and tr.stop == tr.stop0          # activé, pas encore déplacé
    bar5(e, side=side, atr=4.0); e._exit_on_close(tr, st, b()); assert tr.stop == top - side * 6 and [o.px for o in e._children(tr, "stop")] == [tr.stop]
    goto(e, "MES", top - side * 2, e.now + SEC, side); bar5(e, side=side, atr=9.0); e._exit_on_close(tr, st, b()); assert tr.stop == top - side * 6


def test_un_contrat_en_hybride():
    """Un seul contrat : scalp par défaut. Variante conditionnelle : visée +5 R, une seule fraction, sortie si la continuation manque à +1 R."""
    e = engine(("MES",), exit_mode="hybrid", isolated=True, iso_qty=1); tr = enter(e); assert tr.label == "hybride réduit à un scalp" and [o.role for o in e._children(tr)] == ["stop", "tp1"]
    doc = with_values(default_doc(), hyb_single="conditional"); e = engine(("MES",), doc=doc, exit_mode="hybrid", isolated=True, iso_qty=1); tr = enter(e, dist=8)
    assert tr.label == "conditionnel" and [(o.role, o.qty) for o in e._children(tr)] == [("stop", 1), ("tp3", 1)]
    goto(e, "MES", tr.target(1), e.now + SEC); goto(e, "MES", tr.target(1), e.now + SEC); goto(e, "MES", tr.target(1), e.now + SEC); assert e.closed and "continuation" in e.closed[0].exit_reason and len(e.closed[0].exits) == 1


def test_arrondi_des_objectifs():
    """Objectif arrondi au tick supérieur à l'achat, inférieur à la vente : jamais plus proche que prévu."""
    from macroflow.portfolio.trade import Trade as Tr
    for side, want in ((1, 1011), (-1, 989)):
        t = Tr("x", "MES", side, "A", "day", "v", "s", 0, 0, 0, 4, 1.0, 125); t.entry_qty, t.entry_sum, t.r_ticks = 4, 4000, 10.1; assert t.target(1) == want


# --- Risque ----------------------------------------------------------------------------------------------------------
def test_budget_plus_petit_des_trois():
    """Budget : plus petit entre risque par trade, reliquat du risque global et capacité quotidienne restante."""
    g = effective(with_values(default_doc(), risk_trade_pct=1.0, risk_open_pct=2.5, daily_loss_pct=3.0), "MES"); rm = RiskManager({"MES": g}, 1_000_000)
    assert rm.budget(1_000_000, 0)["budget"] == 10_000 and rm.budget(1_000_000, 18_000)["budget"] == 7_000 and rm.budget(975_000, 0)["budget"] == 5_000
    rm.reserve("x", "MES", 20_000, 0); assert rm.budget(1_000_000, 0)["budget"] == 5_000; rm.release("x")
    assert rm.budget(1_020_000, 25_000, 24_000)["budget"] == 0 and rm.budget(1_020_000, 5_000, 24_000)["budget"] == 10_000        # le gain latent n'est pas compté deux fois
    assert size(1449.99, 1450, 4, 1e9, 1) == 0 and size(2900, 1450, 4, 1e9, 1) == 2 and unit_risk_cents(SPECS["MNQ"], 40, 4, 60, 2) == 46 * 50 + 120


def test_capacite_quotidienne_au_pire_cas():
    """Position en perte latente : la capacité restante compte la perte déjà subie, puis celle qui reste jusqu'au stop, une seule fois chacune."""
    e = engine(("MES",)); tr = enter(e, dist=12); quote(e, "MES", tr.trigger - 6, e.now + SEC); b = e.budget()
    worst = tr.open_qty * (tr.avg - tr.stop + e.cfg["MES"].slippage) * 125 + 2 * tr.fees
    assert b["daily_left"] == pytest.approx(e.risk.daily_limit - worst) and b["global_left"] == pytest.approx(5_000_000 * e.cfg["MES"].risk_open_pct / 100 - e.open_risk())


def test_depassement_du_budget_a_l_execution():
    """Écart d'exécution : reliquat annulé, puis réduction jusqu'à revenir sous le budget. Le stop ne bouge pas."""
    e = engine(("MES",)); s = pending(e, dist=12); trade(e, "MES", s.trigger, e.now + SEC); quote(e, "MES", s.trigger + 20, e.now + 100_000); quote(e, "MES", s.trigger + 20, e.now + 400_000); e.advance(e.now + SEC)
    tr = next(iter(e.trades.values())); assert any("Écart d'exécution" in j["msg"] for j in e.journal) and tr.open_qty < s.qty and tr.open_qty * tr.risk_cents / tr.entry_qty <= tr.budget_cents and tr.stop == s.stop


def test_ouverture_au_dela_du_stop():
    """Saut de prix au-delà du stop initial : sortie demandée tout de suite, perte réelle enregistrée telle quelle."""
    e = engine(("MES",)); tr = enter(e, dist=10); p = tr.stop - 40; goto(e, "MES", p, e.now + SEC, -1); quote(e, "MES", p, e.now + SEC)
    c = e.closed[0]; assert c.exits[0][2] == p - 1 - e.cfg["MES"].slippage and c.net_cents() == (c.exits[0][2] * 4 - c.entry_sum) * 125 - 800 < -3 * c.risk_cents


def test_pauses_plafonds_et_pertes_consecutives():
    """Pause après perte sur l'actif seul, plafonds d'entrées par jour et par actif, arrêt après trois pertes de suite, remise à zéro par un gain."""
    e = engine(); r = e.risk; t = e.now; f = lambda i: {c["key"]: c["ok"] for c in r.blocks(i, t, [], [])}
    r.on_closed("MES", -100, t); assert not f("MES")["loss_pause"] and f("MNQ")["loss_pause"] and r.blocks("MES", t + 10 * MIN, [], [])[1]["ok"] and not r.s.locked
    r.on_closed("MNQ", -100, t); r.on_closed("MGC", 0, t); assert r.s.consec_losses == 2; r.on_closed("MGC", 5, t); assert r.s.consec_losses == 0
    for _ in range(3):
        r.on_closed("MGC", -1, t)
    assert r.s.locked and "3 trades perdants" in r.s.lock_reason and not f("MNQ")["lock"]
    e = engine(); r = e.risk; g = r.g; r.s.entries_inst["MES"] = r.cfgs["MES"].max_entries_inst; assert not f("MES")["entries_inst"] and f("MGC")["entries_inst"]
    r.s.entries = g.max_entries_day; assert not f("MGC")["entries_day"] and not r.blocks("MGC", t, ["MES", "MNQ"], [])[-1]["ok"]


def test_perte_journaliere_franchie_par_une_cloture():
    """La limite est contrôlée à la clôture même du trade : l'ordre d'entrée en attente sur un autre actif tombe aussitôt, pas à la minute suivante."""
    e = engine(); tr = enter(e, dist=12); g = pending(e, "MGC", dist=14); e.request_exit(tr, "x")
    e.closed_net = -int(e.risk.daily_limit) + 1 - (e.equity() - e.start_equity); e._limits(); assert not e.risk.s.locked                 # à 1 cent de la limite ; le glissement de sortie la franchit
    e.advance(e.now + SEC); J = {j["type"]: j["t"] for j in e.journal if j["type"] in ("TRADE", "RISQUE")}
    assert e.closed and e.risk.s.locked and J["TRADE"] == J["RISQUE"] and g.status == "annulé" and "journalière" in g.reason and not e.intents and not e.risk.s.reservations


def test_etude_isolee_memes_entrees_de_reference():
    """Trois portefeuilles isolés : ni la perte journalière ni les pertes de suite n'annulent une entrée ou ne coupent un autre trade. Les trois styles gardent les mêmes entrées."""
    for mode in ("scalping", "day", "hybrid"):
        for isolated in (True, False):
            e = engine(isolated=isolated, exit_mode=mode); e.risk.g.max_consec_losses = 1; a, b = enter(e, "MES", dist=12), enter(e, "MGC", dist=14)
            e.risk.g.max_positions = 3; s = signal(e, "MGC", dist=14, t=e.now) if isolated else None
            if s:
                e._arbitrate([s], e.now); assert s.status == "ordre en attente", s.reason
            p = a.stop - 60; t = e.now
            for k in range(1, 5):                                                          # le MGC reste coté : seul le MES chute
                quote(e, "MGC", b.trigger - 1, t + k * SEC); goto(e, "MES", p, t + k * SEC + 1000, -1)
            assert a in e.closed and (b in e.trades.values()) is isolated and (s is None or s.status == "ordre en attente"), (mode, isolated, s and s.reason)


def test_verrou_journalier_leve_a_minuit_new_york():
    """Le verrou tient jusqu'à 00:00 New York, pas avant, et repart du capital du moment."""
    e = engine(); e.closed_net = -100_000; e.advance(e.now + MIN); assert e.risk.s.locked
    m = at(DEMO_DAY, "00:00") + 24 * 60 * MIN; e.advance(m - SEC); assert e.risk.s.locked; e.advance(m + SEC); assert not e.risk.s.locked and e.risk.s.day_start_equity == 4_900_000


def test_marge_inconnue_ou_insuffisante():
    """Marge non renseignée ou capital insuffisant : aucune entrée automatique."""
    for cents, why in ((None, 0), (6_000_000, 0)):
        e = engine(); e.cfg["MES"].margin_cents = cents; s = signal(e); e._arbitrate([s], e.now); assert s.status == "refusé" and s.qty == why and "Quantité admissible" in s.reason


# --- Exécution simulée -----------------------------------------------------------------------------------------------
def test_prix_d_execution_et_latence():
    """Marché : meilleur ask ou bid après le délai, plus le glissement. Limite : il faut une transaction strictement au-delà."""
    e = engine(("MES",)); tr = enter(e, dist=20); e.request_exit(tr, "x"); o = next(o for o in e.broker.orders.values() if o.role == "exit"); t = e.now
    lat = e.cfg["MES"].latency_ms * 1000; quote(e, "MES", 27000, t + lat - 1000); assert not o.fills; quote(e, "MES", 27004, t + lat - 500); e.advance(t + lat + SEC // 2)
    assert o.fills and o.fills[0][1] == 27004 - e.cfg["MES"].slippage and o.fills[0][0] == t + lat
    e = engine(("MES",), exit_mode="scalping", isolated=True); tr = enter(e, dist=20); goal = tr.target(1); goto(e, "MES", goal, e.now + SEC, q=500); assert not tr.exits
    goto(e, "MES", goal + 1, e.now + SEC, q=3); assert tr.exit_qty == 3 and tr.exits[0][2] == goal and sum(o.rem for o in e._children(tr, "stop")) == tr.open_qty == 1      # exécution partielle : protection réduite d'autant


def test_stop_prioritaire_sur_l_objectif():
    """Même événement favorable au stop et à l'objectif d'une même barre : le stop déclenché d'abord garde la priorité, jamais de position inverse."""
    e = engine(("MES",), exit_mode="scalping", isolated=True); tr = enter(e, dist=8); t = e.now + SEC
    trade(e, "MES", tr.stop, t); trade(e, "MES", tr.target(1) + 5, t + 1000); quote(e, "MES", tr.stop - 1, t + 2000, sz=500); e.advance(t + SEC)
    n = sum(x[3] for x in e.closed[0].exits); assert not e.trades and n == e.closed[0].entry_qty == e.closed[0].exit_qty


def test_sortie_en_attente_de_prix_fiable():
    """Flux périmé : aucun prix récent fabriqué. La sortie reste demandée, visible, puis part à la première cotation utilisable."""
    e = engine(("MES",)); tr = enter(e); e.advance(e.now + 30 * SEC); e.request_exit(tr, "x"); e.advance(e.now + 5 * SEC); o = next(o for o in e.broker.orders.values() if o.role == "exit")
    assert o.waiting and not o.fills and tr.open_qty and any("attente de prix fiable" in j["msg"] for j in e.journal)
    quote(e, "MES", 27000, e.now + SEC); assert e.closed and e.closed[0].exits[0][2] == 27000 - e.cfg["MES"].slippage


def test_capital_brut_net_et_latent():
    """Net = brut − frais. Valeur = réalisé + latent au prix de liquidation, frais de sortie déduits ; le bid à l'achat, l'ask à la vente."""
    for side in (1, -1):
        e = engine(("MES",)); tr = enter(e, side=side); q, f = tr.open_qty, e.cfg["MES"].fee_side_cents; quote(e, "MES", 27000, e.now + SEC, sp=2); liq = 27000 if side > 0 else 27002
        assert e.liq(tr) == liq and e.equity() == 5_000_000 + side * (liq * q - tr.entry_sum) * 125 - 2 * q * f and tr.fees == q * f
        e.command("kill"); quote(e, "MES", 27000, e.now + SEC, sp=2, sz=500); e.advance(e.now + SEC); c = e.closed[0]; assert c.net_cents() == c.gross_cents() - c.fees and e.equity() == 5_000_000 + c.net_cents() and c.fees == 2 * q * f
