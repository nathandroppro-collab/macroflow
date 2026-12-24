"""Écrit les fichiers d'exemple du dossier samples/. Toutes les données sont FICTIVES et reproductibles.

    python scripts/generer_exemples.py            petits fichiers seulement
    python scripts/generer_exemples.py --long     ajoute treize séances des trois actifs, en Parquet
"""
from __future__ import annotations
import argparse, struct, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
from macroflow.adapters import export as EX, synthetic as syn              # noqa: E402
from macroflow.adapters.formats import EPOQUE                              # noqa: E402
from macroflow.engine import factory as F                                  # noqa: E402
from macroflow.instruments import SPECS                                    # noqa: E402
from macroflow.gex.core import demo_chain                                  # noqa: E402
from macroflow.timeutil import at, iso, SEC, MIN, from_us, NY              # noqa: E402

OUT = ROOT / "samples"
SYM = {r: f"{r}-DEMO" for r in ("MES", "MNQ", "MGC")}
T0 = at(syn.DEMO_DAY, "09:30")


def small():
    """Trois minutes de MES dont chaque résultat se recalcule de tête. Voir samples/LISEZMOI.md."""
    L = [(1, 6900.00, 100, "BUY"), (12, 6900.25, 200, "SELL"), (40, 6900.50, 700, "BUY"),                                    # minute 1 : VWAP et variance
         (61, 6900.50, 70, "BUY"), (75, 6900.50, 30, "SELL"), (90, 6900.50, 20, "UNKNOWN"),                                  # minute 2 : delta et couverture
         (121, 6900.75, 20, "SELL"), (125, 6901.00, 60, "BUY"), (130, 6901.00, 30, "SELL"), (135, 6901.25, 90, "BUY"), (140, 6901.25, 40, "SELL"), (150, 6901.50, 120, "BUY")]   # minute 3 : empilement
    rows = [[iso(T0 + s * SEC), iso(T0 + s * SEC + 20_000), "CME", "MES-DEMO", i + 1, f"P{i + 1}", f"{p:.2f}", q, sd, ""] for i, (s, p, q, sd) in enumerate(L)]
    EX.write(OUT / "petit" / "transactions.csv", EX.T_COLS, rows)
    q = [[iso(T0 + s * SEC), iso(T0 + s * SEC + 20_000), "MES-DEMO", i + 1, f"{b:.2f}", 20, f"{b + .25:.2f}", 20] for i, (s, b) in enumerate([(0, 6899.75), (11, 6900.25), (39, 6900.25), (60, 6900.25), (74, 6900.50), (89, 6900.25), (120, 6900.75), (124, 6900.75), (129, 6901.00), (134, 6901.00), (139, 6901.25), (149, 6901.25)])]
    EX.write(OUT / "petit" / "cotations.csv", EX.Q_COLS, q)
    EX.write(OUT / "petit" / "bougies.csv", ["start_utc", "end_utc", "instrument_id", "timeframe", "open", "high", "low", "close", "volume", "is_final"],
             [[iso(T0 + m * MIN), iso(T0 + m * MIN + MIN), "MES-DEMO", 1, o, h, l, c, v, "true"] for m, (o, h, l, c, v) in enumerate([("6900.00", "6900.50", "6900.00", "6900.50", 1000), ("6900.50", "6900.50", "6900.50", "6900.50", 120), ("6900.75", "6901.50", "6900.75", "6901.50", 360)])])


def side_files():
    H = "event_id;family;title;period;unit;transform;scheduled;timezone;source;country;kind;instruments;previous;previous_revised;consensus;consensus_at;label;known_at;value;official_at;received_at;conference;conference_end"
    (OUT / "macro").mkdir(parents=True, exist_ok=True)
    (OUT / "macro" / "calendrier-historique-fictif.csv").write_text("\n".join([H,
        "FICTIF-CPI;CPI;IPC mensuel (fictif);février 2026;%;variation mensuelle CVS;2026-03-17T10:30;America/New_York;Exemple MACROFLOW;US;major;MES|MNQ|MGC;0,2;0,3;0,3;2026-03-16T12:00;consensus;2026-03-01T09:00;0,4;2026-03-17T10:30:00;2026-03-17T10:30:01;;",
        "FICTIF-FOMC;FOMC;Décision de taux (fictive);mars 2026;%;borne haute;2026-03-17T14:00;America/New_York;Exemple MACROFLOW;US;fomc;MES|MNQ|MGC;4;;4;2026-03-16T12:00;estimation personnelle;2026-03-01T09:00;4;2026-03-17T14:00:00;2026-03-17T14:00:01;oui;2026-03-17T15:21"]) + "\n", "utf-8")
    (OUT / "macro" / "serie-fictive.csv").write_text("series_id,label,theme,unit,period,value,source\n" + "".join(f"DEMO_PCE,PCE mensuel (FICTIF),inflation,%,2025-{m:02d},{v},Exemple MACROFLOW\n" for m, v in enumerate((.3, .4, .1, .2, .2, .3, .2, .3, .3, .2, .1, .3), 1)), "utf-8")
    (OUT / "macro" / "tableau-bea-fictif.csv").write_text('"Table fictive au format BEA. Percent Change From Preceding Period"\n"[Percent] Seasonally adjusted"\n"Exemple MACROFLOW, valeurs inventées"\nLine,,2026,2026\nLine,,JAN,FEB\n1,"Personal consumption expenditures (FICTIF)",0.3,0.4\n26,"PCE excluding food and energy (FICTIF)",0.2,---\n', "utf-8")
    t = at(syn.DEMO_DAY, "10:00")
    c = demo_chain("MES", 6900.0, t, syn.DEMO_DAY)
    ny = lambda u: from_us(u, NY).strftime("%Y-%m-%dT%H:%M:%S")
    cols = "option_id,kind,strike,expiry,timezone,multiplier,style,open_interest,oi_date,oi_available_at,implied_volatility,rate,gamma,gamma_unit,value_time,net_dealer,net_method,net_time,source_contract,underlying,underlying_time".split(",")
    EX.write(OUT / "options" / "chaine-MES-fictive.csv", cols, [[o.option_id, o.kind, f"{o.strike:g}", ny(o.expiry), "America/New_York", 5, o.style, o.oi, o.oi_date, ny(o.oi_at), o.iv, o.rate, "", "", ny(o.vol_at), o.net, "hypothèse fictive", ny(o.net_at), "MES-DEMO", 6900, ny(t)] for o in c.options])
    ev = [e for e in F.scenario_events("rebond") if e[1] < 2 and e[3] < T0 + 2 * MIN and e[3] >= T0]
    (OUT / "flux").mkdir(parents=True, exist_ok=True)
    f = lambda e, k: f"{e[k] * EX.SPECS[e[2]].tick:.2f}"
    (OUT / "flux" / "flux-fictif.csv").write_text("type,event_time,received_at,instrument,sequence,trade_id,price,quantity,side\n" + "".join(f"T,{iso(e[3])},{iso(e[0])},{SYM[e[2]]},,{e[8]},{f(e, 5)},{e[6]},{EX.SIDE[e[7]]}\n" if e[1] else f"Q,{iso(e[3])},{iso(e[0])},{SYM[e[2]]},,{f(e, 5)},{e[6]},{f(e, 7)},{e[8]}\n" for e in ev), "utf-8")


def typed(path, cols, data, skip=()):
    """Parquet compact : heures typées en UTC, colonnes facultatives omises."""
    import pyarrow as pa, pyarrow.parquet as pq
    from macroflow.timeutil import parse_iso
    path.parent.mkdir(parents=True, exist_ok=True)
    t = {}
    for i, c in enumerate(cols):
        if c in skip:
            continue
        v = [r[i] for r in data]
        t[c] = pa.array([parse_iso(x) for x in v], pa.timestamp("us", "UTC")) if c.endswith("_utc") else pa.array(v).dictionary_encode() if isinstance(v[0], str) else pa.array(v)
    pq.write_table(pa.table(t), path, compression="zstd", compression_level=15)


def lines(root, n, minutes=None):
    """(µs UTC, prix, bid, ask, quantité, sens) des transactions de n séances fictives ; la cotation est la dernière reçue avant chacune."""
    from datetime import timedelta
    import numpy as np
    days, tick, out = F.CAL.trading_days(syn.DEMO_DAY - timedelta(1), -n), SPECS[root].tick, []
    for _, tk in syn.history("demo", days, F.ref_window):
        k = tk[root]
        x = k.tt < k.tt[0] + (minutes or 10_000) * MIN
        i = np.maximum(np.searchsorted(k.qt, k.tt[x], side="right") - 1, 0)
        out += list(zip(k.tt[x].tolist(), *((v * tick).round(2).tolist() for v in (k.tp[x], k.qb[i], k.qa[i])), k.tq[x].tolist(), k.ts[x].tolist()))
    return out


def ninja(p: Path, L):
    """Forme de l'export « transactions » de NinjaTrader 8 : heure de New York, dernier prix, bid, ask, quantité."""
    p.write_text("".join(f"{from_us(t, NY):%Y%m%d %H%M%S %f}0;{a:g};{b:g};{c:g};{q}\n" for t, a, b, c, q, _ in L), "utf-8", newline="\n")
    return p


def scid(p: Path, L, mult=100):
    """Forme d'un fichier .scid de Sierra Chart : en-tête de 56 octets, 40 octets par transaction, prix en centièmes."""
    b = b"SCID" + struct.pack("<IIHHI", 56, 40, 1, 0, 0) + b"\0" * 36
    p.write_bytes(b + b"".join(struct.pack("<q4f4I", t + EPOQUE, 0, c * mult, bb * mult, a * mult, 1, q, q if s < 0 else 0, q if s > 0 else 0) for t, a, bb, c, q, s in L))
    return p


def platforms():
    (OUT / "plateformes").mkdir(exist_ok=True)
    ninja(OUT / "plateformes" / "MES 06-26.Last.txt", lines("MES", 3, 40))
    scid(OUT / "plateformes" / "MNQM26_FUT_CME.scid", lines("MNQ", 3, 40))


def long(n=12):
    """n séances de transactions, puis la séance « rebond » avec ses cotations."""
    T, Q = [], []
    for d, tk in F.synth_history()[-n:]:
        T += EX.rows(EX.session_events(tk, f"{d}:"), SYM)[0]
    t, q = EX.rows(F.scenario_events("rebond"), SYM)
    typed(OUT / "long" / "transactions-fictives.parquet", EX.T_COLS, T + t, skip=("trade_id", "sequence", "flags"))
    typed(OUT / "long" / "cotations-fictives.parquet", EX.Q_COLS, q, skip=("sequence",))
    print(len(T) + len(t), "transactions,", len(q), "cotations")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--long", action="store_true")
    o = a.parse_args()
    small(); side_files(); platforms()
    if o.long:
        long()
    for p in sorted(OUT.rglob("*.*")):
        print(f"{p.relative_to(ROOT)}  {p.stat().st_size / 1024:.0f} Ko")
