"""Import local CSV / Parquet : détection des colonnes, fuseau, contrôle ligne par ligne, stockage Parquet versionné."""
from __future__ import annotations
import csv, io, json, re, shutil, time, uuid
from datetime import datetime, date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from ..timeutil import to_us, SEC, MIN, ny_date, iso
from ..instruments import SPECS, ROOTS, Contract, select_contract
from ..calendars.market import MarketCalendar
from .synthetic import Ticks, to_events, merge, LAT

KINDS = {
    "trades": {"req": ["event_time_utc", "instrument_id", "price", "quantity"], "opt": ["received_at_utc", "venue", "sequence", "trade_id", "aggressor_side", "flags"]},
    "quotes": {"req": ["event_time_utc", "instrument_id", "best_bid", "bid_size", "best_ask", "ask_size"], "opt": ["received_at_utc", "sequence"]},
    "bars": {"req": ["start_utc", "instrument_id", "open", "high", "low", "close", "volume"], "opt": ["end_utc", "timeframe", "is_final"]},
}
ALIAS = {"event_time_utc": ["event_time", "timestamp", "time", "ts", "ts_event", "date", "datetime", "heure"], "received_at_utc": ["received_at", "ts_recv", "recv_time"], "instrument_id": ["symbol", "symbole", "instrument", "ticker", "contract"],
         "price": ["prix", "last", "trade_price"], "quantity": ["qty", "size", "volume", "quantite", "quantité"], "aggressor_side": ["side", "aggressor", "sens"], "trade_id": ["id"], "sequence": ["seq"],
         "best_bid": ["bid", "bid_price", "bid_px"], "best_ask": ["ask", "ask_price", "ask_px"], "bid_size": ["bid_sz", "bidsize"], "ask_size": ["ask_sz", "asksize"],
         "start_utc": ["start", "timestamp", "time", "date", "datetime"], "end_utc": ["end"], "open": ["o", "ouverture"], "high": ["h", "haut"], "low": ["l", "bas"], "close": ["c", "cloture", "clôture"], "volume": ["v", "vol"], "timeframe": ["tf"], "is_final": ["final"]}
SIDES = {"BUY": 1, "SELL": -1, "UNKNOWN": 0, "": 0, "NONE": 0, "N": 0, "ACHAT": 1, "VENTE": -1}
MAX_ERR = 200


def read_rows(path: Path):
    """(colonnes, itérateur de dictionnaires texte). Aucune évaluation du contenu."""
    if path.suffix.lower() in (".parquet", ".pq"):
        f = pq.ParquetFile(path)
        def it():
            for b in f.iter_batches(50_000):
                yield from b.to_pylist()
        return f.schema_arrow.names, it()
    raw = path.open("r", encoding="utf-8-sig", newline="")
    head = raw.read(8192)
    raw.seek(0)
    try:
        dia = csv.Sniffer().sniff(head, ",;\t|")
    except csv.Error:
        dia = csv.excel
    rd = csv.DictReader(raw, dialect=dia)
    return rd.fieldnames or [], rd


def detect(cols: list[str]) -> dict:
    """Type probable et correspondance des colonnes."""
    low = {c.lower().strip(): c for c in cols}
    best = None
    for k, d in KINDS.items():
        m = {f: next((low[a] for a in [f, *ALIAS.get(f, [])] if a in low), None) for f in d["req"] + d["opt"]}
        if k == "trades" and "open" in low:
            continue
        miss = [f for f in d["req"] if not m[f]]
        if best is None or (len(miss), -len(d["req"])) < best[0]:
            best = ((len(miss), -len(d["req"])), k, m, miss)
    return {"kind": best[1], "mapping": best[2], "missing": best[3]}


def _time(v, tz):
    if isinstance(v, datetime):
        return to_us(v if v.tzinfo else v.replace(tzinfo=tz))
    s = str(v).strip()
    if re.fullmatch(r"\d{10,19}", s):
        n = int(s)
        return n * SEC if n < 10**11 else n * 1000 if n < 10**14 else n if n < 10**17 else n // 1000
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return to_us(dt if dt.tzinfo else dt.replace(tzinfo=tz))


def _num(v):
    x = float(str(v).replace(" ", "").replace(",", ".")) if not isinstance(v, (int, float)) else float(v)
    if x != x or abs(x) == float("inf"):
        raise ValueError("nombre non fini")
    return x


def root_of(sym: str):
    s = str(sym).upper().split(":")[-1]
    return next((r for r in ROOTS if re.match(rf"^{r}([^A-Z]|[FGHJKMNQUVXZ]\d|$|-)", s)), None)


def parse(path: Path, kind: str, mapping: dict, tz: str = "UTC", limit: int | None = None):
    """Contrôle chaque ligne. Renvoie (colonnes validées, rapport)."""
    zone = ZoneInfo(tz)
    _, rows = read_rows(path)
    g = lambda r, f: r.get(mapping.get(f)) if mapping.get(f) else None
    out: dict[str, list] = {}
    errs, nerr, n, prev, warn = [], 0, 0, {}, {}
    W = lambda k: warn.__setitem__(k, warn.get(k, 0) + 1)
    seen = set()

    def push(**kv):
        for k, v in kv.items():
            out.setdefault(k, []).append(v)
    for line, r in enumerate(rows, 2):
        if limit and n >= limit:
            break
        n += 1
        try:
            sym = str(g(r, "instrument_id") or "").strip()
            root = root_of(sym)
            if not root:
                raise ValueError(f"instrument « {sym} » non pris en charge (MES, MNQ ou MGC attendu ; ES, NQ, GC, ETF et CFD ne les remplacent pas)")
            sp = SPECS[root]

            def px(f):
                v = _num(g(r, f))
                t = sp.ticks(v)
                if t is None:
                    raise ValueError(f"{f} = {v:g} hors incrément de {sp.tick:g}")
                if t <= 0:
                    raise ValueError(f"{f} doit être positif")
                return t
            if kind == "bars":
                t = _time(g(r, "start_utc"), zone)
                tf = str(g(r, "timeframe") or "1").lower().rstrip("min").strip() or "1"
                if tf != "1":
                    raise ValueError("seules les bougies 1 minute sont acceptées ; les autres sont reconstruites")
                if t % MIN:
                    raise ValueError("début de bougie non aligné sur la minute")
                fin = str(g(r, "is_final") if g(r, "is_final") is not None else "true").lower()
                if fin in ("false", "0", "non"):
                    W("bougie non finale ignorée"); continue
                o, h, l, c = (px(f) for f in ("open", "high", "low", "close"))
                if not (l <= min(o, c) and h >= max(o, c)):
                    raise ValueError("haut / bas incohérents avec ouverture et clôture")
                v = int(_num(g(r, "volume")))
                if v < 0:
                    raise ValueError("volume négatif")
                push(root=root, contract=sym, t=t, recv=t + MIN, o=o, h=h, l=l, c=c, v=v)
            else:
                t = _time(g(r, "event_time_utc"), zone)
                rv = g(r, "received_at_utc")
                rc = _time(rv, zone) if rv not in (None, "") else None
                if rc is not None and rc < t:
                    W("réception antérieure à l'événement, horloge à vérifier")
                sq = g(r, "sequence")
                sq = int(_num(sq)) if sq not in (None, "") else -1
                if kind == "quotes":
                    b, a = px("best_bid"), px("best_ask")
                    bs, as_ = int(_num(g(r, "bid_size"))), int(_num(g(r, "ask_size")))
                    if a <= b:
                        W("cotation verrouillée ou croisée ignorée"); continue
                    if min(bs, as_) <= 0:
                        raise ValueError("taille de cotation invalide")
                    push(root=root, contract=sym, t=t, recv=rc if rc is not None else t + LAT, seq=sq, bid=b, bsz=bs, ask=a, asz=as_)
                else:
                    q = _num(g(r, "quantity"))
                    if q <= 0 or q != int(q):
                        raise ValueError(f"quantité {q:g} invalide (entier positif attendu)")
                    fl = str(g(r, "flags") or "").upper()
                    if "CANCEL" in fl:
                        W("transaction annulée ignorée"); continue
                    sd = str(g(r, "aggressor_side") or "").strip().upper()
                    if sd not in SIDES:
                        raise ValueError(f"agresseur « {sd} » inconnu : BUY, SELL ou UNKNOWN attendu ; traduisez d'abord les codes de la source")
                    tid = str(g(r, "trade_id") or "")
                    if tid:
                        if (sym, tid) in seen:
                            W("doublon écarté (trade_id)"); continue
                        seen.add((sym, tid))
                    push(root=root, contract=sym, t=t, recv=rc if rc is not None else t + LAT, seq=sq, price=px("price"), qty=int(q), side=SIDES[sd], tid=tid or f"L{line}", sec="CORR" in fl)
                if prev.get(sym, 0) > t:
                    W("ligne hors ordre chronologique, triée à la lecture")
                prev[sym] = max(prev.get(sym, 0), t)
                if rc is None:
                    W(f"heure de réception absente : hypothèse de {LAT // 1000} ms")
        except (ValueError, TypeError, KeyError) as e:
            nerr += 1
            if len(errs) < MAX_ERR:
                errs.append({"line": line, "message": str(e) or "valeur illisible"})
    ok = len(next(iter(out.values()), []))
    rep = {"kind": kind, "rows": n, "valid": ok, "errors": nerr, "error_lines": errs, "warnings": warn}
    if ok:
        ts = out["t"]
        rep.update(first=iso(min(ts)), last=iso(max(ts)), contracts=sorted(set(out["contract"])), roots=sorted(set(out["root"])))
        if kind == "trades":
            v = np.array(out["qty"]); s = np.array(out["side"])
            rep["signed_pct"] = round(100 * float(v[s != 0].sum()) / float(v.sum()), 2)
    return out, rep


def preview(path: Path, n=12):
    cols, rows = read_rows(path)
    smp = []
    for i, r in enumerate(rows):
        if i >= n:
            break
        smp.append({k: (str(v) if v is not None else "") for k, v in r.items() if k is not None})
    return {"columns": cols, "sample": smp, **detect(cols)}


class Datasets:
    def __init__(self, base: Path):
        self.base = Path(base)
        self.base.mkdir(parents=True, exist_ok=True)

    def path(self, ds):
        if not re.fullmatch(r"[a-z0-9\-]{1,60}", ds):
            raise ValueError("identifiant de jeu invalide")
        return self.base / ds

    def list(self):
        return sorted((self.meta(p.name) for p in self.base.iterdir() if (p / "meta.json").exists()), key=lambda m: m["created"], reverse=True)

    def meta(self, ds):
        return json.loads((self.path(ds) / "meta.json").read_text("utf-8"))

    def save(self, name, kind, cols, report, info: dict, ds=None):
        """info : source, provenance, rights{calc,storage,replay}, delay_s, contracts{id:{...}}, calendar, fictive."""
        ds = ds or re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] + "-" + uuid.uuid4().hex[:6]
        d = self.path(ds)
        d.mkdir(exist_ok=True)
        m = self.meta(ds) if (d / "meta.json").exists() else {"id": ds, "name": name, "created": time.time(), "files": {}, "version": 0}
        part = f"{kind}-{m['version'] + 1}.parquet"
        pq.write_table(pa.table(cols), d / part, compression="zstd")
        m["files"].setdefault(kind, []).append({"file": part, "report": {k: v for k, v in report.items() if k != "error_lines"}})
        m["version"] += 1
        m.update({k: v for k, v in info.items() if v is not None})
        m["level"], m["capabilities"] = self._level(m)
        (d / "meta.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), "utf-8")
        self._cal = {}
        return m

    @staticmethod
    def _level(m):
        f = m["files"]
        tr = f.get("trades")
        sg = min((x["report"].get("signed_pct", 0) for x in tr), default=0) if tr else 0
        q = bool(f.get("quotes"))
        lv = "A" if tr and sg >= 50 and q else "B" if tr and q else "B" if tr else "C"
        cap = {"VWAP": "exact" if tr else "approché (HLC3)", "Volume Profile": "exact" if tr else "approximatif", "CVD": "exact" if tr and sg >= 50 else "estimable" if tr and q else "indisponible",
               "Footprint": "exact" if tr and sg >= 50 else "estimable" if tr and q else "indisponible", "RVOL": "exact", "ATR": "exact", "Exécution simulée": "tick" if tr and q else "barre suivante (variante OHLCV)"}
        return lv, cap

    def remove(self, ds):
        shutil.rmtree(self.path(ds))

    # --- lecture --------------------------------------------------------------------------------
    def table(self, ds, kind, where="", cols="*"):
        import duckdb
        fs = [str(self.path(ds) / x["file"]) for x in self.meta(ds)["files"].get(kind, [])]
        if not fs:
            return None
        con = duckdb.connect()
        try:
            return con.execute(f"SELECT {cols} FROM read_parquet(?) {where}", [fs]).to_arrow_table() if hasattr(con, "to_arrow_table") else con.execute(f"SELECT {cols} FROM read_parquet(?) {where}", [fs]).fetch_arrow_table()
        finally:
            con.close()

    def volumes(self, ds):
        """{racine: {jour NY: {contrat: volume}}}"""
        m = self.meta(ds)
        kind = "trades" if "trades" in m["files"] else "bars"
        t = self.table(ds, kind, "GROUP BY 1,2,3", f"root, contract, (t // 3600000000) AS hr, sum({'qty' if kind == 'trades' else 'v'})::BIGINT AS vol")
        out: dict = {}
        for r in t.to_pylist():
            d = ny_date(r["hr"] * 3600 * SEC)
            x = out.setdefault(r["root"], {}).setdefault(d, {})
            x[r["contract"]] = x.get(r["contract"], 0) + r["vol"]
        return out

    def calendar(self, ds):
        m = self.meta(ds)
        return (MarketCalendar.from_dict(m["calendar"]), True) if m.get("calendar") else (MarketCalendar.demo(), bool(m.get("fictive")))

    def contracts(self, ds):
        p = lambda x: date.fromisoformat(x) if x else None
        return {k: Contract(k, root_of(k), v.get("month", ""), p(v.get("last_trade")), p(v.get("first_notice")), v.get("provider_id", k)) for k, v in self.meta(ds).get("contracts", {}).items()}

    def plan(self, ds):
        """Échéance active par racine et par séance, et motifs de blocage de l'automatisation."""
        cal, known = self.calendar(ds)
        vol, con = self.volumes(ds), self.contracts(ds)
        fict = bool(self.meta(ds).get("fictive"))
        out, block, notes = {}, {}, []
        for r, dv in vol.items():
            cur, days = None, sorted(d for d in dv if cal.is_open(d))
            ids = {c for d in dv.values() for c in d}
            allc = [con.get(i, Contract(i, r, "")) for i in ids]
            if not known:
                block[r] = "Calendrier de séance non fourni : automatisation bloquée"
            for d in days:
                if any(c.missing() for c in allc) and not fict:
                    c = max(dv[d], key=dv[d].get)
                    cur = con.get(c, Contract(c, r, ""))
                    block.setdefault(r, f"Référentiel incomplet pour {c} : " + ", ".join(cur.missing() or ["métadonnées"]))
                elif fict:
                    cur = Contract(max(dv[d], key=dv[d].get), r, "")
                else:
                    span = [d + timedelta(i) for i in range(400)]
                    dec = select_contract(cur, allc, d, [x for x in span if cal.is_open(x)], vol[r])
                    if dec.contract is None:
                        block[r] = dec.reason; break
                    if cur is None or dec.contract.contract_id != cur.contract_id:
                        notes.append({"day": str(d), "root": r, "contract": dec.contract.contract_id, "reason": dec.reason, "forced": dec.forced})
                    cur = dec.contract
                out.setdefault(r, {})[d] = cur.contract_id
        return {"contracts": out, "block": block, "rolls": notes, "days": sorted({d for x in out.values() for d in x})}

    def ticks(self, ds, root, contract, a, b) -> Ticks | None:
        t = self.table(ds, "trades", f"WHERE root='{root}' AND contract='{contract.replace(chr(39), '')}' AND t>={int(a)} AND t<{int(b)} ORDER BY recv, seq, t")
        if t is None:
            return None
        k = Ticks()
        c = lambda n: t.column(n).to_numpy()
        k.root, k.tt, k.tp, k.tq, k.ts = root, c("t"), c("price"), c("qty"), c("side")
        k.qt = np.zeros(0, np.int64)
        return k

    def bars(self, ds, root, contract, a, b):
        t = self.table(ds, "bars", f"WHERE root='{root}' AND contract='{contract.replace(chr(39), '')}' AND t>={int(a)} AND t<{int(b)} ORDER BY t")
        return [] if t is None else t.to_pylist()

    def events(self, ds, contracts: dict, a, b):
        """Événements [a, b[ des contrats actifs, triés par réception."""
        L = []
        contiguous = bool(self.meta(ds).get("sequence_contiguous"))   # sinon un saut de numéro ne prouve pas un trou
        for root, con in contracts.items():
            w = f"WHERE root='{root}' AND contract='{con.replace(chr(39), '')}' AND t>={int(a)} AND t<{int(b)}"
            t, q = self.table(ds, "trades", w), self.table(ds, "quotes", w)
            sq = lambda x: x if contiguous and x >= 0 else None
            if q is not None:
                L.append([(r["recv"], 0, root, r["t"], None, r["bid"], r["bsz"], r["ask"], r["asz"]) for r in q.to_pylist()])
            if t is not None:
                L.append([(r["recv"], 1, root, r["t"], sq(r["seq"]), r["price"], r["qty"], r["side"], r["tid"]) for r in t.to_pylist()])
            else:
                L.append([(r["recv"], 3, root, r["t"], None, r["o"], r["h"], r["l"], r["c"], r["v"]) for r in self.bars(ds, root, con, a, b)])
        return merge(L)


def export_ticks(tk: Ticks, sym: str, folder: Path, prefix=""):
    """Écrit des exemples CSV conformes au schéma d'import (données fictives)."""
    sp = SPECS[tk.root]
    folder.mkdir(parents=True, exist_ok=True)
    f = lambda x: f"{x * sp.tick:.{sp.decimals}f}"
    with (folder / f"{prefix}transactions.csv").open("a", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        if h.tell() == 0:
            w.writerow(KINDS["trades"]["req"][:1] + ["received_at_utc", "venue", "instrument_id", "sequence", "trade_id", "price", "quantity", "aggressor_side", "flags"])
        for i, (t, p, q, s) in enumerate(zip(tk.tt.tolist(), tk.tp.tolist(), tk.tq.tolist(), tk.ts.tolist())):
            w.writerow([iso(t), iso(t + LAT), sp.venue, sym, i, f"{sym}-{t}-{i}", f(p), q, {1: "BUY", -1: "SELL", 0: "UNKNOWN"}[s], ""])
    with (folder / f"{prefix}cotations.csv").open("a", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        if h.tell() == 0:
            w.writerow(["event_time_utc", "received_at_utc", "instrument_id", "sequence", "best_bid", "bid_size", "best_ask", "ask_size"])
        for i, (t, b, bs, a, as_) in enumerate(zip(tk.qt.tolist(), tk.qb.tolist(), tk.qbs.tolist(), tk.qa.tolist(), tk.qas.tolist())):
            w.writerow([iso(t), iso(t + LAT), sym, i, f(b), bs, f(a), as_])


class Tail:
    """Lecteur de fichier local mis à jour en continu (CSV unifié T/Q), avec point de contrôle et dédoublonnage.

    Lignes : T,event_time,received_at,instrument,sequence,trade_id,price,quantity,side
             Q,event_time,received_at,instrument,sequence,bid,bid_size,ask,ask_size
    """

    def __init__(self, path, offset=0):
        self.path, self.offset, self.buf, self.errors = Path(path), offset, b"", 0

    def poll(self, limit=1 << 20) -> list[tuple]:
        try:
            size = self.path.stat().st_size
        except FileNotFoundError:
            return []
        if size < self.offset:                       # fichier tronqué ou remplacé
            raise RuntimeError("Fichier source tronqué : flux bloqué, nouvelle séquence à vérifier")
        with self.path.open("rb") as f:
            f.seek(self.offset)
            chunk = f.read(limit)
        self.offset += len(chunk)
        *lines, self.buf = (self.buf + chunk).split(b"\n")
        out = []
        for ln in lines:
            try:
                x = ln.decode("utf-8").strip().split(",")
                if len(x) < 9 or x[0] not in "TQ":
                    if ln.strip() and x[0] not in ("type", "kind"):
                        self.errors += 1
                    continue
                r = root_of(x[3])
                sp = SPECS[r]
                Z = ZoneInfo("UTC")
                t, rv, sq = _time(x[1], Z), _time(x[2], Z) if x[2] else None, int(x[4]) if x[4] else None
                if x[0] == "T":
                    ev = (rv or t, 1, r, t, sq, sp.ticks(float(x[6])), int(x[7]), SIDES[x[8].upper()], x[5] or None)
                else:
                    ev = (rv or t, 0, r, t, sq, sp.ticks(float(x[5])), int(x[6]), sp.ticks(float(x[7])), int(x[8]))
                if None in (ev[5], ev[7]):
                    raise ValueError("prix hors incrément")
                out.append(ev)
            except Exception:
                self.errors += 1
        return out

    @property
    def checkpoint(self):
        return self.offset - len(self.buf)
