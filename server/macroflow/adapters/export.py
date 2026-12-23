"""Écriture d'événements au schéma d'import (CSV ou Parquet) : exemples fournis et tests d'aller-retour."""
from __future__ import annotations
import csv
from pathlib import Path
from ..instruments import SPECS
from ..timeutil import iso
from .synthetic import LAT, to_events

T_COLS = ["event_time_utc", "received_at_utc", "venue", "instrument_id", "sequence", "trade_id", "price", "quantity", "aggressor_side", "flags"]
Q_COLS = ["event_time_utc", "received_at_utc", "instrument_id", "sequence", "best_bid", "bid_size", "best_ask", "ask_size"]
SIDE = {1: "BUY", -1: "SELL", 0: "UNKNOWN"}


def rows(events, symbols: dict):
    """(transactions, cotations) en lignes conformes au schéma. symbols : actif -> symbole négociable."""
    T, Q = [], []
    for e in events:
        sp = SPECS[e[2]]
        f = lambda x: round(x * sp.tick, sp.decimals)
        if e[1] == 1:
            T.append([iso(e[3]), iso(e[0]), sp.venue, symbols[e[2]], e[4], e[8], f(e[5]), e[6], SIDE[e[7]], ""])
        elif e[1] == 0:
            Q.append([iso(e[3]), iso(e[0]), symbols[e[2]], e[4], f(e[5]), e[6], f(e[7]), e[8]])
    return T, Q


def write(path: Path, cols, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".parquet":
        import pyarrow as pa, pyarrow.parquet as pq
        pq.write_table(pa.table({c: [r[i] for r in data] for i, c in enumerate(cols)}), path, compression="zstd", compression_level=9)
        return
    with path.open("w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(cols)
        w.writerows(data)


def session_events(ticks: dict, tag=""):
    """Événements d'une séance fictive {actif: Ticks}, un numéro de séquence continu par actif."""
    return [e for r, tk in ticks.items() for e in to_events(tk, r, f"{tag}{r}:", lat=LAT)]
