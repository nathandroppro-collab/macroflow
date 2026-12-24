"""Chapitres 04 et 05, point par point : trous de données, références du RVOL, indicateurs vérifiés sur des barres écrites à la main."""
from datetime import date, timedelta
from types import SimpleNamespace as NS
import pytest
from helpers import *
from macroflow.adapters import files as FL
from macroflow.indicators import core as I
from macroflow.timeutil import iso

HEAD = "event_time_utc,instrument_id,sequence,trade_id,price,quantity,aggressor_side,flags\n"


def fill(st, d, per_slot, skip=(), price=400):
    """Une séance entière, un même volume par minute, sauf les créneaux de `skip`."""
    w = CAL.window(d, st.cfg); st.open_session(w)
    for i in range(w.slots):
        if i not in skip:
            st.trade(w.start + i * MIN + SEC, w.start + i * MIN + SEC, price, per_slot, 1)
    return w


# --- Trous de données ------------------------------------------------------------------------------------------------
def test_trou_de_sequence_repare_ou_non():
    """Messages manquants : entrées bloquées, minute incomplète, RVOL N/D. Arrivés avant la clôture, ils réparent le trou et la minute redevient comparable."""
    for late in (False, True):
        e = engine(("MES",)); st = e.states["MES"]; t = e.now + SEC; p = st.last
        ev = lambda k, dt: e.process((t + dt, 1, "MES", t + dt, k, p, 10, 1, f"s{k}"))
        ev(50, 0); ev(53, SEC); assert st.status == "gap" and st.lost == {51, 52} and not {g["key"]: g for g in e.gates("MES")}["feed"]["ok"]
        if late:
            ev(51, 2 * SEC); assert st.status == "gap"; ev(52, 3 * SEC); assert st.status == "ok" and any("Trou réparé" in j["msg"] for j in e.journal)
        e.advance(t + 2 * MIN); m = next(x for x in st.cur.minutes if x.start == t // MIN * MIN)
        assert m.partial is not late and (m.rvol is None) is not late and (m.rvol_cum is None) is not late and m.v == (40 if late else 20)
        from macroflow.analysis.scanner import components
        assert any("messages manquants" in x for x in components(st, 30)["missing"]) is not late
    e._control("MES", st, "resync"); assert st.status == "ok"
    ev(900_000, 200 * SEC); assert st.status == "gap" and st.lost == {-1}; ev(400_000, 201 * SEC); assert st.status == "gap" and st.issues["séquence hors ordre"]          # trou géant : jamais déclaré réparé


def test_references_du_rvol_sans_creneau_incomplet():
    """Une minute incomplète sort de la moyenne de son créneau, et la séance sort des cumuls à partir de là. Une clôture anticipée n'est jamais une référence."""
    st = state(); days = CAL.trading_days(date(2026, 3, 17), -14)
    for d in days[:-1]:
        if d == days[3]:
            w = CAL.window(d, st.cfg); st.open_session(w); st.partial.add(w.start + 5 * MIN); st.close_session(); st.sessions.pop(); fill(st, d, 1000); st.partial.add(st.cur.w.start + 5 * MIN)
        else:
            fill(st, d, 100)
        st.close_session()
    fill(st, days[-1], 100); st.close_session(); s = st.cur or st.sessions[-1]
    assert st.ref_v[5].count(None) == 1 and st.ref_c[4].count(None) == 0 and st.ref_c[5].count(None) == st.ref_c[300].count(None) == 1
    assert s.minutes[5].rvol == 1.0 and s.minutes[300].rvol_cum == 1.0 and s.minutes[4].rvol == pytest.approx(100 / ((12 * 100 + 1000) / 13))
    n = state(); L = CAL.trading_days(date(2026, 12, 1), -14)                                # vendredi 27 novembre 2026 : clôture à 13:00
    for d in L[:-1]:
        fill(n, d, 100); n.close_session()
    fill(n, L[-1], 100); assert date(2026, 11, 27) in L and date(2026, 11, 27) not in n.ref_days and len(n.ref_days) == 12 and L[0] in n.ref_days


def test_trous_prouves_d_un_historique(client, tmp_path):
    """Numérotation garantie par la source : chaque numéro compte, corrections et annulations comprises. Le trou bloque jusqu'à la séance suivante, pas jusqu'à la fin du jeu."""
    a, b = at(DEMO_DAY, "10:00"), at(DEMO_DAY + timedelta(1), "10:00"); L = []
    for k, (t, q, fl, tid) in enumerate([(a, 5, "", "1"), (a + SEC, 5, "", "2"), (a + 2 * SEC, 6, "CORR", "2"), (a + 3 * SEC, 5, "CANCEL", "1"), (a + 4 * SEC, 5, "", "3")], 100):
        L.append(f"{iso(t)},MES-TEST,{k},{tid},6900.00,{q},BUY,{fl}\n")
    L.append(f"{iso(a + 90 * SEC)},MES-TEST,108,4,6900.00,5,BUY,\n")                            # 105 à 107 absents
    L += [f"{iso(a + (90 + 60 * k) * SEC)},MES-TEST,{108 + k},m{k},6900.00,5,BUY,\n" for k in range(1, 5)]
    L += [f"{iso(b + k * SEC)},MES-TEST,{k + 1},n{k},6900.00,5,BUY,\n" for k in range(3)]       # numérotation reprise à 1 le lendemain
    f = tmp_path / "t.csv"; f.write_text(HEAD + "".join(L), "utf-8"); m = {c: c for c in HEAD.strip().split(",")}
    _, r = FL.parse(f, "trades", m); assert r["holes"] == [["MES", "MES-TEST", a + 4 * SEC, a + 90 * SEC, 3]] and r["sequence"] == {"numbered": 13, "gaps": 1, "missing": 3}
    def send(txt, **k):
        t = client.post("/imports/validate", files={"file": ("t.csv", txt.encode())}).json(); return client.post("/imports", json={"token": t["token"], "name": "trou", "kind": "trades", "mapping": t["mapping"], "rights": True, **k})
    x = send(HEAD + "".join(L)).json(); assert x["report"]["sequence"]["declared"] is False and "holes" not in x["report"] and not client.app.state.hub.data.holes(x["dataset"]["id"], "MES", "MES-TEST", 0, b)
    x = send(HEAD + "".join(L), sequence_contiguous=True).json(); D = client.app.state.hub.data; i = x["dataset"]["id"]; assert len(D.holes(i, "MES", "MES-TEST", 0, b)) == 1 and D.holes(i, "MES", "MES-TEST", b, b + MIN) == []
    assert client.get(f"/datasets/{i}/plan").json()["holes"] == {"n": 1, "missing": 3, "days": [str(DEMO_DAY)]}
    assert "aucun numéro" in send((HEAD + "".join(L)).replace("sequence", "autre"), sequence_contiguous=True).json()["error"]
    for view in ("observed", "corrected"):
        ev = D.events(i, {"MES": "MES-TEST"}, a - MIN, b + MIN, view); assert [e[5] for e in ev if e[1] == 2] == ["hole"] and all(e[4] is None for e in ev)
        e = engine(("MES",), start=a); [e.process(z) for z in ev if z[0] < b]; st = e.states["MES"]
        assert st.status == "gap" and st.issues["trou de séquence"] == 3; assert [z.partial for z in st.cur.minutes[-5:]] == [True, True, False, False, False] and st.cur.minutes[-5].rvol is not None and st.cur.minutes[-4].rvol is st.cur.minutes[-1].rvol_cum is None
        e.advance(b); assert st.status == "ok" and any("Nouvelle séance" in j["msg"] for j in e.journal)


def test_anomalies_signalees(tmp_path):
    """Réception absente, carnet croisé, taille invalide, prix hors grille, doublon, annulation orpheline : chacun est nommé. Deux transactions identiques restent deux transactions."""
    H = "event_time_utc,instrument_id,price,quantity,aggressor_side,trade_id,flags\n"; t = iso(T0); f = tmp_path / "a.csv"
    f.write_text(H + "".join(f"{t},MES-X,{p},{q},BUY,{i},{fl}\n" for p, q, i, fl in ((6900, 5, 1, ""), (6900, 5, 2, ""), (6900, 5, 2, ""), (6900.1, 5, 3, ""), (6900, 0, 4, ""), (6900, 5, 9, "CANCEL"))), "utf-8")
    c, r = FL.parse(f, "trades", {k: k for k in H.strip().split(",")}); assert r["valid"] == 2 and c["price"] == [27600, 27600] and [e["line"] for e in r["error_lines"]] == [5, 6]
    assert {k.split(" :")[0] for k in r["warnings"]} == {"doublon écarté (trade_id)", "annulation sans transaction d'origine, ignorée", "heure de réception absente"} and c["recv"][0] - c["t"][0] == FL.LAT
    st = state(); w = CAL.window(DEMO_DAY, st.cfg); st.open_session(w); [st.trade(w.start, w.start, 400, 5, 1) for _ in range(2)]; assert st.close_minute().v == 10
    assert not st.quote(1, 1, 10, 5, 10, 5) and not st.quote(1, 1, 10, 5, 9, 5) and not st.quote(1, 1, 10, 0, 11, 5) and st.issues == {"cotation verrouillée ou croisée": 2, "taille de cotation invalide": 1} and st.bid is None


# --- VWAP et profils ---------------------------------------------------------------------------------------------------
def test_vwap_hebdomadaire_bandes_et_pente():
    """Semaine du calendrier de marché, remise à zéro le lundi. Bandes = dispersion des prix. La pente ne franchit jamais la remise à zéro."""
    st = state(); fri, mon, tue = date(2026, 3, 13), date(2026, 3, 16), date(2026, 3, 17)
    for d, p in ((fri, 300), (mon, 400), (tue, 430)):
        w = fill(st, d, 10, price=p)
        if d != tue:
            st.close_session()
    st.close_minute(); n = CAL.window(mon, st.cfg).slots; assert st.week_vwap()[0] == pytest.approx((400 * n + 430) / (n + 1)) and st.cur.minutes[-1].vwap == 430
    for _ in range(14):
        st.close_minute()
    assert [b.S for b in st.bars[5] if b.ses == tue] == [None] * 3; [st.close_minute() for _ in range(5)]; assert st.bars[5][-1].S == 0.0 and I.slope(410, 400, 20) == .5 and I.slope(410, 400, 0) is None is I.slope(410, None, 20)
    x = state(); w = CAL.window(tue, x.cfg); x.open_session(w); [x.trade(w.start, w.start, p, 10, 1) for p in (400, 404)]; m = x.close_minute(); assert (m.vwap, m.sigma) == (402, 2)        # ±1 sigma : 400 à 404


def test_composite_zone_de_valeur_et_noeuds():
    """Composite des cinq dernières séances closes, zone de valeur réglable, HVN et LVN lissés sur trois rangées, bords écartés."""
    st = state(value_area_pct=50.0); days = CAL.trading_days(date(2026, 3, 17), -7)
    for k, d in enumerate(days[:-1]):
        fill(st, d, 10, price=1000 + 100 * k); st.close_session()
        assert st.comp_levels is None or k >= 5
    st.open_session(CAL.window(days[-1], st.cfg)); assert min(st.comp_px) == 1100 and max(st.comp_px) == 1500 and st.prev_levels["poc"] == 1500 // 4 * 4
    px = {100: 5, 101: 10, 102: 20, 103: 40, 104: 20, 105: 10, 106: 5}
    assert (lambda L: (L["val"], L["vah"]))(I.profile_levels(px, 1, 50)) == (102, 104) and (lambda L: (L["val"], L["vah"]))(I.profile_levels(px, 1, 95)) == (100, 106)
    v = [1, 9, 20, 60, 20, 9, 1, 0, 1, 9, 30, 90, 30, 9, 1]; H, L = I.nodes({100 + i: x for i, x in enumerate(v) if x}, 1); assert H == [111] and L == [107] and I.nodes({1: 5, 2: 9}, 1) == ([], [])


# --- CVD et Footprint ----------------------------------------------------------------------------------------------------
def bars(st, rows, d=DEMO_DAY):
    """rows : (haut, bas, clôture, achats, ventes[, inconnu]) minute par minute."""
    w = CAL.window(d, st.cfg); st.open_session(w)
    for i, (h, l, c, b, s, *u) in enumerate(rows):
        t = w.start + i * MIN + SEC
        for p, q, sd in ((h, b, 1), (l, s, -1), (c, u[0] if u else 0, 0)):
            if q:
                st.trade(t, t, p, q, sd)
        st.accs[t // MIN * MIN].c = c
    for _ in rows:
        st.close_minute()
    return st.cur.minutes


@pytest.mark.parametrize("side", [1, -1])
def test_divergence_datee_de_sa_confirmation(side):
    """Prix plus haut, CVD plus bas : divergence datée deux barres après le second pivot. Écart de plus de 30 barres, CVD conforme ou option éteinte : rien."""
    P = lambda p: p if side > 0 else 2000 - p
    def run_(gap, d2, **kw):
        st = state(**kw); hs = [1000, 1002, 1010, 1002, 1000] + [1000] * gap + [1001, 1003, 1012, 1003, 1001]; k2 = 5 + gap + 2; R = []
        for i, h in enumerate(hs):
            q = 20 if i <= 2 else d2 if i == k2 - 1 else 0
            b, s = (10 + max(q, 0), 10 + max(-q, 0)) if side > 0 else (10 + max(-q, 0), 10 + max(q, 0))
            R.append((max(P(h), P(h - 4)), min(P(h), P(h - 4)), P(h - 2), b, s))
        return st, bars(st, R), k2
    st, m, k = run_(3, -50); x, = st.divergences(); assert x["sens"] == ("baissière" if side > 0 else "haussière") and x["to"] == m[k].start and x["confirmed_at"] == m[k + 2].end and x["from"] == m[2].start
    assert run_(3, 50)[0].divergences() == [] == run_(40, -50)[0].divergences() == run_(3, -50, divergence_enabled=False)[0].divergences()
    st.cur.minutes.pop(); st.cur.minutes.pop(); assert st.divergences() == []                                              # une barre de confirmation manque : rien n'est annoncé


@pytest.mark.parametrize("side", [1, -1])
def test_absorption_possible_puis_confirmee(side):
    """Ventes agressives absorbées près d'un niveau : possible à la clôture, confirmée seulement si la suivante dépasse le sommet. Miroir pour l'autre sens."""
    P = lambda p: p if side > 0 else 2000 - p; F = lambda D, vol, c, prev, h=1010, l=1000: I.absorption(NS(h=max(P(h), P(l)), l=min(P(h), P(l)), c=P(c)), None if D is None else side * D, vol, prev, .25, 80)
    V = list(range(1, 31)); assert F(-.25, 25, 1007, V) == side and F(-.24, 25, 1007, V) == 0 == F(-.25, 24, 1007, V) == F(-.25, 25, 1006, V) == F(None, 25, 1007, V) == F(-.25, 25, 1007, V[:29])
    assert F(-.9, 99, 1000, V, h=1000, l=1000) == 0                                                                       # amplitude nulle
    for nxt, conf in ((1011, side), (1010, 0)):
        st = state(); R = [(max(P(1001), P(999)), min(P(1001), P(999)), P(1000), 10, 10)] * 31; hi, lo = max(P(1006), P(1000)), min(P(1006), P(1000))
        b, s = (30, 70) if side > 0 else (70, 30); m = bars(st, R + [(hi, lo, P(1005), b, s), (max(P(nxt - 4), P(nxt - 6)), min(P(nxt - 4), P(nxt - 6)), P(nxt - 4), 10, 10)])
        assert m[-2].ab_cand == side and m[-2].fp_event == 0 and m[-1].ab_conf == (side if nxt - 4 > 1006 else 0)


def test_couverture_exigee_sur_chaque_barre():
    """Une seule minute sous 90 % de volume classé suffit à rendre D3 et le Footprint N/D ; l'inconnu reste dans le volume et le VWAP."""
    m = bars(state(), [(1000, 1000, 1000, 9, 0, 1), (1000, 1000, 1000, 5, 4, 1), (1000, 1000, 1000, 60, 29, 11), (1000, 1000, 1000, 10, 0), (1000, 1000, 1000, 10, 0), (1000, 1000, 1000, 0, 30)])
    assert [x.d3 for x in m[:5]] == [None] * 5 and m[5].d3 == pytest.approx(-10 / 50) and m[2].fp_event is None and m[2].v == 100 and m[2].cov == 89 and m[5].cvd == 9 + 1 + 31 + 10 + 10 - 30


# --- ATR ------------------------------------------------------------------------------------------------------------------
def test_atr_par_unite_de_temps_et_entre_seances():
    """Wilder poursuivi d'une séance à l'autre avec la dernière clôture pour le gap ; barre tronquée exclue ; période réglable."""
    st = state(atr_period=5); D = CAL.trading_days(date(2026, 3, 17), -3)
    for d, p in zip(D, (1000, 1000, 1100)):
        w = fill(st, d, 1, price=p)
        if d != D[-1]:
            st.close_session()
    assert {tf: st.atr[tf].value for tf in (1, 5, 15, 60)} == {1: 0, 5: 0, 15: 0, 60: 0}; [st.close_minute() for _ in range(5)]
    assert st.atr[1].value == pytest.approx(20 * .8 ** 4) and st.atr[5].value == 20 and st.atr[15].value == 0 and st.bars[5][-1].tr == 100 and [b for b in st.bars[60] if not b.complete] != []
