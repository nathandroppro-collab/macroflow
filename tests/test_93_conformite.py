"""Conformité au texte : valeurs initiales et bornes recopiées du cahier des charges, couleurs, mesures de bout en bout, et table de traçabilité elle-même."""
import ast, json, re, time
from pathlib import Path
import pytest
from helpers import *
from macroflow.config import PARAMS
from macroflow.macro_releases import sources as MS
ROOT = Path(__file__).resolve().parents[1]


def test_valeurs_initiales_du_cahier_des_charges():
    """Chapitres 03 à 09 : chaque valeur chiffrée du texte, recopiée à la main, est bien celle du profil initial."""
    T = dict(session_start="09:30 09:30 08:20", session_end="16:00 16:00 13:30", first_entry="09:50 09:50 08:40", last_entry="15:40 15:40 13:10", force_flat="15:55 15:55 13:25")          # chapitre 03
    N = dict(profile_row_ticks=(4, 8, 5), fp_row_ticks=(1, 4, 2), fp_min_dominant=(10, 8, 3), spread_max=(1, 2, 3), d3_min=(.10, .12, .10), rvol_min=(1.10, 1.20, 1.15), rvol_cum_min=(1.05, 1.10, 1.05), stop_margin=(1, 2, 2), slippage=(1, 2, 1))
    U = dict(slope_min=.10, slope_flat=.05, band_1=1, band_2=2, band_3=3, value_area_pct=70, composite_sessions=5, coverage_min=90, divergence_window=30, fp_ratio=3, fp_stack=3, absorption_delta=.25, absorption_pctile=80, rvol_sessions=20, atr_period=14,            # 05
             w5_v=.30, w5_p=.20, w5_f=.50, w30_v=.45, w30_p=.30, w30_f=.25, range_flow=.25, undecided_gap=.10, band5_atr=.50, band30_atr=.75, horizon_scalp=5, horizon_day=30, model_min_sessions=60, model_min_obs=300, model_min_class=30, model_max_ece=.08, model_min_bin=30, model_validity=30,   # 05 A
             gex_strike_s=5, gex_level_s=10, gex_flip_range=5, gex_age_under=2, gex_age_vol=30, gex_age_net=60, gex_coverage=95,                                                                                          # 05 B
             zone_tol_atr=.15, zone_tol_min=2, level_dist_atr=.50, confirm_bars=2, entry_valid_min=2, stop_min_atr1=.50, stop_max_atr5=1.50, space_min_r=1, space_unknown_reject=False, strategy_a=True, strategy_b=False, strategy_a_intra=False, b_range_min=15, b_rvol5=1.50, b_retest_min=5,          # 06
             macro_major_before=10, macro_major_after=10, macro_fomc_before=15, macro_fomc_conf_after=15, macro_fomc_after=20, macro_high_before=5, macro_high_after=5, macro_spread_ok_s=30, macro_flat_before=False,                                                                          # 06 A
             scalp_tp_r=1, scalp_time_min=8, day_tp_r=3, trail_start_r=1.5, trail_atr5=1.5, hyb_tp1_r=1, hyb_tp2_r=2, hyb_tp3_r=5,                                                                                       # 07
             start_equity_cents=5_000_000, risk_trade_pct=.20, risk_open_pct=.40, daily_loss_pct=.80, max_entries_day=6, max_entries_inst=3, max_positions=2, max_contracts=4, loss_pause_min=10, max_consec_losses=3, group_exclusive=True,                                       # 08
             fee_side_cents=100, latency_ms=150, margin_cents=300_000, quote_max_age=2, feed_alert=5)                                                                                                                 # 09
    c = [effective(default_doc(), r) for r in ROOTS]
    for k, v in T.items():
        assert [x[k] for x in c] == v.split(), k
    for k, v in N.items():
        assert tuple(x[k] for x in c) == v, k
    for k, v in U.items():
        assert {x[k] for x in c} == {v}, k
    B = {p.key: (p.lo, p.hi) for p in PARAMS}; assert {k: B[k] for k in ("value_area_pct", "fp_ratio", "fp_stack", "rvol_sessions", "atr_period")} == dict(value_area_pct=(50, 95), fp_ratio=(1.5, 6), fp_stack=(2, 5), rvol_sessions=(10, 60), atr_period=(5, 50))
    assert [(SPECS[r].tick, SPECS[r].tick_cents, SPECS[r].point_cents) for r in ROOTS] == [(.25, 125, 500), (.25, 50, 200), (.10, 100, 1000)] and all(x.macro_filter == "strict" for x in c)


def test_couleurs_du_theme():
    css, ts = (ROOT / "web/src/styles.css").read_text("utf-8"), (ROOT / "web/src/theme.ts").read_text("utf-8")
    assert all(c in css and c in ts for c in ("#0B1017", "#121B26", "#E7EDF5", "#44C8FF")) and "tabular-nums" in css


def test_nom_et_perimetre(client):
    """MACROFLOW partout, macroflow pour les identifiants ; versions figées ; écoute sur la seule boucle locale ; premier affichage d'une annonce daté."""
    client.post("/bot/start", json={}); client.post("/replay", json={"action": "seek", "t": at(DEMO_DAY, "10:32")}); X = client.get("/exports/trades?fmt=json").json(); assert X["application"] == "MACROFLOW" and X["donnees_fictives"] is True and client.get("/openapi.json").json()["info"]["title"] == "MACROFLOW"
    assert "<title>MACROFLOW" in (ROOT / "web/dist/index.html").read_text("utf-8") and json.loads((ROOT / "web/package.json").read_text("utf-8"))["name"].startswith("macroflow") and all("MACROFLOW" in p.read_text("utf-8") for p in ROOT.glob("*.md"))
    req = [x for f in ("requirements.txt", "requirements-dev.txt") for x in (ROOT / f).read_text("utf-8").splitlines() if x.strip() and not x.startswith(("#", "-r"))]; assert req and all("==" in x for x in req) and not re.search(r'"[\^~]', json.dumps(json.loads((ROOT / "web/package.json").read_text("utf-8")).get("dependencies", {})))
    assert 'host="127.0.0.1"' in (ROOT / "server/macroflow/__main__.py").read_text("utf-8") and "0.0.0.0" not in "".join(p.read_text("utf-8") for p in (ROOT / "server/macroflow").rglob("*.py"))
    e = next(x for x in client.get("/macro/calendar").json()["events"] if x["event_id"] == "DEMO-IPC"); e = client.get("/macro/calendar").json()["events"][0]; assert e["scheduled"] <= e["official_at"] < e["received_at"] <= e["displayed_at"]


def test_messages_originaux_conserves(tmp_path):
    """Chaque réponse reçue est gardée telle quelle, horodatée, vingt au plus par source."""
    clk = [1_800_000_000.0]; f = MS.Fetcher(tmp_path, transport=lambda u, h: (200, {}, b"message %d" % clk[0]), clock=lambda: clk[0])
    for _ in range(23):
        f.get("fed_monetary"); clk[0] += 3600
    L = sorted((tmp_path / "originaux").glob("fed_monetary*.raw")); assert len(L) == 20 and L[-1].read_bytes() == b"message %d" % (clk[0] - 3600) and re.search(r"\.\d{8}T\d{6}\.raw$", L[0].name)


def test_mesures_du_navigateur_et_alerte_immediate(client):
    """Réception et première image mesurées par le navigateur, décalage d'horloge avec incertitude. Une alerte critique n'attend pas la cadence d'affichage. La provenance est journalisée."""
    client.get("/state")
    with client.websocket_connect("/stream?mode=demo") as ws:
        J = ws.receive_json()["journal"]; assert any(j["type"] == "FLUX" and "Source : DÉMO FICTIVE" in j["msg"] for j in J)
        ws.send_json({"type": "lat", "received": [12.5, 14.5], "samples": [21.0], "rtt_ms": 3.0, "offset_ms": -40.2, "uncertainty_ms": 1.5, "at": 1}); ws.send_json({"type": "ping", "c0": 5}); ws.send_json({"type": "rate", "ms": 1000})
        while (x := ws.receive_json())["ch"] != "pong":
            pass
        assert x["c0"] == 5 and x["s1"] > 0
        d = client.get("/latency").json(); assert d["w60"]["serveur_reception_ms"]["n"] == 2 and d["w60"]["serveur_affichage_estime_ms"]["p50"] == 21 and next(iter(d["display"].values()))["uncertainty_ms"] == 1.5 and "envoi_ms" in d["w900"]
        client.post("/bot/start", json={}); time.sleep(.3); t = time.perf_counter(); client.post("/bot/kill", json={})
        while "killed" not in json.dumps(x := ws.receive_json()) or not (x["d"].get("bot") or {}).get("killed"):
            pass
        assert time.perf_counter() - t < .6                                                    # cadence réglée à une seconde
    s = client.post("/replay", json={"action": "load", "source": {"type": "scenario", "key": "rebond"}}).json(); J = client.app.state.hub.rt("demo").eng.journal
    assert s["source"]["key"] == "rebond" and any("Source :" in j["msg"] and "précédente :" in j["msg"] for j in J)


def rows():
    ch = None
    for line in (ROOT / "scripts/exigences.txt").read_text("utf-8").splitlines():
        if line.startswith("## "):
            ch = line[3:].split(" | ")[0]
        elif "::" in line and not line.startswith("#"):
            a, b, c = (x.strip() for x in line.split("::")); yield ch, a, b, c.split()


def test_tracabilite():
    """Chaque exigence cite un test ou un document qui existe ; tous les chapitres et les quarante assertions y sont ; aucun test n'est laissé sans exigence."""
    T = {n.name for f in (ROOT / "tests").glob("test_*.py") for n in ast.parse(f.read_text("utf-8")).body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")}
    R, used, num = list(rows()), set(), set()
    for ch, req, where, proof in R:
        assert proof and where, req
        for p in proof:
            if re.fullmatch(r"\d+", p):
                c = {t for t in T if t.startswith(f"test_{int(p):02d}_")}; num.add(int(p))
            elif p.startswith("nav:"):
                c = {t for t in T if t.startswith("test_16_" + p[4:])}
            elif p.startswith("doc:"):
                assert (ROOT / "docs" / p[4:]).exists(), p; continue
            elif re.fullmatch(r"ci|reel:\d\d/\d\d/\d{4}", p):
                continue
            else:
                c = {t for t in T if t == "test_" + p}
            assert c, f"{req} : preuve « {p} » introuvable"; used |= c
        assert req[0] in "~-!" or any(not p.startswith("doc:") for p in proof) or ch in ("14", "04 A"), f"{req} : aucune preuve exécutée"
    assert [c for c in dict.fromkeys(r[0] for r in R)] == ["01", "02", "03", "04", "04 A", "04 B", "05", "05 A", "05 B", "06", "06 A", "07", "08", "09", "10", "11", "11 A", "12", "13", "14"] and num == set(range(1, 41))
    assert not (left := T - used), f"tests sans exigence : {sorted(left)}"
    doc = (ROOT / "docs/TRACABILITE.md").read_text("utf-8"); assert all(r[1].lstrip("~-!+ ").replace("|", "\\|") in doc for r in R), "docs/TRACABILITE.md à régénérer : python scripts/generer_docs.py"
