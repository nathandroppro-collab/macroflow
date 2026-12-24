"""Chapitres 05 A6 et 11 : statistiques recalculées à la main, échantillons propres, comparaison des seuils à coûts égaux."""
from types import SimpleNamespace as NS
import pytest
from helpers import *
from macroflow.backtest import metrics as MT, runner as RN
from macroflow.config import common_doc
from macroflow.timeutil import hm


def done(net, r=None, day=17, h="10:00", inst="MES", side=1, fees=800, exits=1, entries=1, mins=5, mae=3, mfe=7):
    t = at(DEMO_DAY.replace(day=day), h)
    return NS(net_cents=lambda: net, gross_cents=lambda: net + fees, r_net=net / 10_000 if r is None else r, fees=fees, slip_ticks=8, spread_ticks=4, tick_cents=125, entry_qty=4, t_open=t, t_close=t + mins * MIN, mae=mae, mfe=mfe, inst=inst, side=side,
              strategy="A", mode="hybrid", exit_reason="stop", exits=[0] * exits, entries=[0] * entries)


def test_statistiques_a_la_main():
    """Taux de réussite, moyennes, espérance, profit factor, série, coûts, exposition et drawdown sur la valeur liquidative, positions ouvertes comprises."""
    L = [done(10_000, exits=3), done(-5_000, inst="MNQ", side=-1), done(-2_500, entries=2), done(20_000, h="11:00", mins=25), done(0)]; t = at(DEMO_DAY, "10:00")
    eq = [(t + k * MIN, 5_000_000 + x) for k, x in enumerate((0, 10_000, 4_000, 7_000, -2_000, 12_000, 11_000))]
    m = MT.summarize(L, eq, 5_000_000, 300)
    assert (m["trades"], m["entries"], m["partial_exits"], m["net"], m["gross"], m["fees"], m["worst_streak"]) == (5, 6, 2, 22_500, 26_500, 4_000, 2)
    assert m["win_rate"] == 40 and m["avg_win"] == 15_000 and m["avg_loss"] == -3_750 and m["expectancy"] == 4_500 and m["profit_factor"] == 4 and m["median_r"] == 0 and m["mean_r"] == pytest.approx(.45)
    assert m["drawdown"] == {"cents": 12_000, "pct": pytest.approx(100 * 12_000 / 5_010_000), "duration_min": 3} and m["exposure_min"] == 45 and (m["slippage"], m["spread"], m["avg_cost"]) == (5_000, 2_500, 2_300)
    assert m["mae"] == 3 and m["mfe"] == 7 and m["splittable_pct"] == 100 and m["expectancy_ci"] is None and "déjà dans les prix" in m["cost_note"]
    b = MT.breakdown(L); assert b["inst"]["MNQ"]["net"] == -5_000 and b["side"]["vente"]["trades"] == 1 and b["hour_inst"]["11h"]["MES"]["net"] == 20_000 and set(b) == {"hour_inst", "inst", "side", "hour", "strategy", "mode", "exit"}
    z = MT.summarize([], [], 5_000_000); assert z["win_rate"] is z["profit_factor"] is z["expectancy"] is None and z["why_nd"]["win_rate"] == "aucun trade" and MT.summarize(L[:1], eq, 5_000_000)["why_nd"]["profit_factor"] == "aucune perte"


def test_incertitude_et_concentration_par_seance():
    """Intervalle par rééchantillonnage de journées entières, reproductible ; concentration du gain sur les trois meilleures séances signalée."""
    L = [done(1_000 * (d - 14), day=d) for d in range(9, 21)] + [done(60_000, day=23)]; m = MT.summarize(L, [], 5_000_000); a, b = m["expectancy_ci"]
    assert a < m["expectancy"] < b and m == {**MT.summarize(L, [], 5_000_000), "r_list": m["r_list"]} and m["days"] == 13 and m["concentration"] == pytest.approx(100 * 71_000 / m["net"])


def test_exemples_sans_interruption(monkeypatch):
    """Un exemple d'apprentissage exige une fenêtre complète : une seule minute vide, coupée ou incomplète l'écarte. Un par cadence, même sans trade."""
    from macroflow.analysis import scanner
    monkeypatch.setattr(scanner, "components", lambda st, h: {"p0": 100, "atr": 4.0}); monkeypatch.setattr("macroflow.analysis.model.feature_vector", lambda k: [1.0])
    w = CAL.window(DEMO_DAY, effective(default_doc(), "MES"))
    def go(break_):
        M = [NS(start=w.start + i * MIN, end=w.start + (i + 1) * MIN, tradable=True, empty=False, partial=False, c=100) for i in range(20)]
        if break_:
            setattr(M[12], break_, break_ != "tradable")
        st = NS(cfg=effective(default_doc(), "MES"), cur=NS(w=w, minutes=[], day=DEMO_DAY, contract_id="X"), sessions=[], contract_id="X"); e = NS(states={"MES": st}, hooks=[])
        def drive(s, on_engine, progress=None):
            on_engine(e)
            for m in M:
                st.cur.minutes.append(m); [h(e, m.end, ["MES"]) for h in e.hooks]
        monkeypatch.setattr(RN, "drive", drive); return [(x["t"] - w.start) // MIN for x in RN.collect_examples({}, 5)["MES"]]
    assert go(None) == [5, 10, 15] and all(go(b) == [5, 15] for b in ("empty", "tradable", "partial"))


def test_seuils_communs_a_couts_egaux():
    """Comparer des seuils personnalisés à des seuils communs exige les mêmes séances et les mêmes coûts : seuls les seuils changent."""
    d = with_values(default_doc(), slope_min=.13); d["overrides"]["MES"]["rvol_min"] = 1.4; c = common_doc(d); a, b = (lambda x: {r: effective(x, r) for r in ROOTS})(d), (lambda x: {r: effective(x, r) for r in ROOTS})(c)
    for r in ROOTS:
        assert all(b[r][k] == a["MES"][k] for k in ("d3_min", "rvol_min", "rvol_cum_min", "stop_margin", "spread_max", "fp_row_ticks", "profile_row_ticks", "fp_min_dominant", "slope_min")) and all(b[r][k] == a[r][k] for k in ("slippage", "fee_side_cents", "session_start", "force_flat"))
    p = RN.plan_personal({"doc": d}); assert p[0]["doc"] == d and p[1]["doc"] == c and b["MNQ"].slippage == 2 and d["overrides"]["MNQ"]["d3_min"] == .12


def test_decoupage_chronologique():
    """60 / 20 / 20 dans l'ordre, sans chevauchement ; fenêtres glissantes 60 + 20 par pas de 20, arrêtées avant le test scellé ; profondeur insuffisante : aucune fenêtre."""
    D = list(range(200)); a, b, c = RN.split_dates(D); assert a + b + c == D and (len(a), len(b), len(c)) == (120, 40, 40)
    W = RN.walk_forward(D); assert [(x[0], x[-1], y[0], y[-1]) for x, y in W] == [(0, 59, 60, 79), (20, 79, 80, 99), (40, 99, 100, 119), (60, 119, 120, 139), (80, 139, 140, 159)] and all(max(y) < min(c) for _, y in W) and RN.walk_forward(D[:99]) == []


# --- Variante OHLCV et chaînes d'un autre contrat ------------------------------------------------------------------------
def test_ohlcv_barre_ambigue():
    """Stop et objectif dans la même barre : scénario défavorable, trade ambigu. Ouverture au-delà du stop : prix dégradé. Première exécution à la barre suivante."""
    from macroflow.backtest.ohlcv import resolve_bar, simulate
    for s, m in ((1, lambda x: x), (-1, lambda x: 200 - x)):
        hl = lambda h, l: (max(m(h), m(l)), min(m(h), m(l)))
        assert resolve_bar(s, m(95), m(110), m(100), *hl(111, 95)) == (m(95), "stop", True) and resolve_bar(s, m(95), m(110), m(100), *hl(108, 94)) == (m(95), "stop", False)
        assert resolve_bar(s, m(95), m(110), m(100), *hl(110, 96)) is None and resolve_bar(s, m(95), m(110), m(100), *hl(111, 96)) == (m(110), "objectif", False) and resolve_bar(s, m(95), m(110), m(90), *hl(120, 88)) == (m(90), "stop franchi à l'ouverture", False)
    c = effective(default_doc(), "MES"); b = lambda o, h, l, x: dict(t=0, o=o, h=h, l=l, c=x, v=100)
    up = [b(1000 + i, 1002 + i, 999 + i, 1001 + i) for i in range(20)]; v = sum((x["h"] + x["l"] + x["c"]) / 3 for x in up) / 20
    touch = b(int(v) + 1, int(v) + 4, int(v) - 1, int(v) + 3); entry = b(int(v) + 4, int(v) + 6, int(v) - 40, int(v) + 5); r = simulate([up + [touch, entry]], SPECS["MES"], c)
    assert r["engine"] == "OHLCV simplifié" and r["n"] == 1 and r["ambiguous"] == 1 and r["trades"][0]["why"] == "stop" and simulate([up + [touch]], SPECS["MES"], c)["n"] == 0


def test_chaine_d_options_d_un_autre_contrat(tmp_path):
    """Une chaîne ES ou NQ reste une référence distincte, même si l'on coche « correspondance vérifiée » : informative, jamais superposée au micro-contrat."""
    from macroflow.api.app import parse_chain
    from macroflow.gex.core import assess, compute
    H = "option_id,kind,strike,expiry,timezone,multiplier,style,open_interest,oi_available_at,implied_volatility,value_time,source_contract,underlying,underlying_time\n"; t = at(DEMO_DAY, "10:00")
    for src, ok in (("ESM6", False), ("MESM6", True)):
        f = tmp_path / "c.csv"; f.write_text(H + f"a,C,6900,2026-03-20T16:00,America/New_York,5,european,100,2026-03-17T08:00,0.2,2026-03-17T09:59,{src},6900,2026-03-17T09:59\n", "utf-8")
        ch, rep = parse_chain(f, "MES", "essai", True, False, 100.0); s = compute(ch, t, 6900); st, why = assess(ch, t, effective(default_doc(), "MES"), s, True, "")
        assert (rep["matched"], ch.matched, rep["source_contract"]) == (ok, ok, src) and st == "informatif" and ("correspondance non vérifiée avec ESM6" in why) is not ok


# --- Chapitre 12 : points d'accès et modules exigés -------------------------------------------------------------------------
def test_api_et_modules_exiges(client):
    """Chaque route du cahier des charges existe, avec description et schéma ; chaque module demandé est un dossier séparé."""
    from pathlib import Path
    want = {"get": "/health /instruments /state /signals /trades /positions /orders /configs /backtests/{} /decisions/{} /exports/{} /analyses /analyses/{} /feeds/status /latency /macro/calendar /macro/releases /macro/series /macro/events/{}/reaction",
            "post": "/imports/validate /imports /configs/validate /configs /replay /backtests /bot/start /bot/pause /bot/resume /bot/kill /bot/reconcile /analyses /analyses/{}/cancel /models/validate /feeds/test /feeds/reconnect"}
    import re
    have = {}
    for p, v in client.get("/openapi.json").json()["paths"].items():
        for m, d in v.items():
            q = re.sub(r"\{[^}]*\}", "{}", p); have[(m, q)] = d
            for x in next((x["schema"].get("enum", []) for x in d.get("parameters", []) if x["in"] == "path"), []):      # /bot/{action} : actions énumérées
                have[(m, q.replace("{}", x))] = d
    for m, L in want.items():
        for p in L.split():
            assert (m, p) in have and len(have[(m, p)].get("summary", "") + have[(m, p)].get("description", "")) > 20, (m, p)
    root = Path(__file__).resolve().parents[1]; mods = "adapters market_data calendars indicators strategies risk execution portfolio backtest storage api market_local macro_calendar macro_releases economic_series event_study telemetry"
    assert all((root / "server/macroflow" / x).is_dir() for x in mods.split()) and all((root / x).is_dir() for x in ("web", "tests", "docs"))
    with client.websocket_connect("/stream?mode=demo") as ws:
        x = ws.receive_json(); assert x["ch"] == "snapshot" and x["seq"] == 1 and x["ts"] and x["d"]["now"] and set(x["d"]["insts"]) == set(ROOTS)          # instantané initial horodaté et numéroté


# --- Plans d'étude du laboratoire ----------------------------------------------------------------------------------------------
def test_plans_de_robustesse():
    """Coûts normaux, doubles et triples, délais de 50, 150 et 500 ms, paramètres voisins, retrait de chaque filtre : une seule chose change à la fois."""
    d = default_doc(); base = RN.spec(doc=d); diff = lambda a, b: {k for r in ROOTS for k in effective(a, r) if effective(a, r)[k] != effective(b, r)[k]}
    S = RN.PLANS["stress"](base); assert [s["label"] for s in S] == ["Coûts x1", "Coûts x2", "Coûts x3", "Délai 50 ms", "Délai 150 ms", "Délai 500 ms"]
    for s, k in zip(S[:3], (1, 2, 3)):
        assert all(effective(s["doc"], r)[c] == k * effective(d, r)[c] for r in ROOTS for c in ("slippage", "fee_side_cents")) and diff(d, s["doc"]) <= {"slippage", "fee_side_cents"}
    assert [effective(s["doc"], "MES").latency_ms for s in S[3:]] == [50, 150, 500] and diff(d, S[3]["doc"]) == {"latency_ms"}
    N = RN.PLANS["neighbors"](base); assert len(N) == 9 and all(len(diff(d, s["doc"])) == 1 for s in N[1:]) and N[0]["doc"] == d
    A = RN.PLANS["ablation"](base); assert A[0]["skip"] == [] and set(A[1]["skip"]) == set(RN.SKIP_REF) and [s["skip"] for s in A[2:]] == [["level"], ["c15"], ["d3"], ["rvol"], ["fp"], ["space"]] and all(s["doc"] == d for s in A)
    E = RN.PLANS["exits"](base); assert [(s["exit_mode"], s["isolated"]) for s in E] == [(m, i) for i in (True, False) for m in ("scalping", "day", "hybrid")]


def test_retirer_un_filtre_garde_les_garde_fous():
    """Sans aucun filtre d'opportunité, le bot propose davantage d'entrées, mais limites de risque, stop maximal, fenêtre horaire et suspensions macro tiennent toujours."""
    A = RN.PLANS["ablation"](RN.spec(sessions=5, roots=["MES"])); full, ref = RN.run_spec(A[0]), RN.run_spec(A[1]); c = effective(default_doc(), "MES")
    assert ref["signals"] > full["signals"] and ref["reconcile"] == full["reconcile"] == [] and ref["config"] == full["config"]
    from collections import Counter
    from macroflow.timeutil import ny_date
    n = Counter(ny_date(t["t_open"]) for t in ref["trades"]); assert max(n.values()) <= c.max_entries_inst and all(t["entry_qty"] <= c.max_contracts for t in ref["trades"])
    assert all(c.first_entry <= hm(t["t_open"]) < c.last_entry and hm(t["t_close"]) <= "15:56" for t in ref["trades"]) and all(-m["cents"] >= -.02 * 5_000_000 for m in [ref["metrics"]["drawdown"]])
    W = [e["windows"]["MES"] for e in ref["macro_events"] if e["windows"].get("MES")]; assert W and not [t for t in ref["trades"] if any(a <= t["t_open"] < (b or 1 << 62) for a, b, _ in W)]
