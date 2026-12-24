"""Import local CSV / Parquet : détection des colonnes, fuseau, contrôle ligne par ligne, stockage Parquet versionné."""
from __future__ import annotations
import csv, io, json, re, shutil, time, uuid
from collections import OrderedDict
from datetime import datetime, date, timedelta
from pathlib import Path
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from ..timeutil import to_us, SEC, MIN, ny_date, iso, parse_iso, number, zone as zone_of
from ..instruments import SPECS, ROOTS, Contract, eligibility, select_contract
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


def _time(v, tz, f=""):
    if isinstance(v, datetime):
        return to_us(v if v.tzinfo else v.replace(tzinfo=tz))
    s = str(v if v is not None else "").strip()
    if re.fullmatch(r"\d{10,19}", s):
        n = int(s)
        return n * SEC if n < 10**11 else n * 1000 if n < 10**14 else n if n < 10**17 else n // 1000
    return parse_iso(s, tz, f)


def root_of(sym: str):
    s = str(sym).upper().split(":")[-1]
    return next((r for r in ROOTS if re.match(rf"^{r}([^A-Z]|[FGHJKMNQUVXZ]\d|$|-)", s)), None)


def parse(path: Path, kind: str, mapping: dict, tz: str = "UTC", limit: int | None = None):
    """Contrôle chaque ligne. Renvoie (colonnes validées, rapport)."""
    zone = zone_of(tz)
    _, rows = read_rows(path)
    g = lambda r, f: r.get(mapping.get(f)) if mapping.get(f) else None
    out: dict[str, list] = {}
    errs, nerr, n, prev, warn = [], 0, 0, {}, {}
    pos: dict = {}                      # (symbole, trade_id) -> position de la version d'origine
    W = lambda k: warn.__setitem__(k, warn.get(k, 0) + 1)
    seen, raw = set(), {}               # raw : numérotation de chaque message lu, corrections, annulations et doublons compris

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
                v = number(g(r, f), f)
                t = sp.ticks(v)
                if t is None:
                    raise ValueError(f"{f} = {v:g} hors incrément de {sp.tick:g}")
                if t <= 0:
                    raise ValueError(f"{f} doit être positif")
                return t
            if kind == "bars":
                t = _time(g(r, "start_utc"), zone, "start_utc")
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
                v = int(number(g(r, "volume"), "volume"))
                if v < 0:
                    raise ValueError("volume négatif")
                push(root=root, contract=sym, t=t, recv=t + MIN, o=o, h=h, l=l, c=c, v=v)
            else:
                t = _time(g(r, "event_time_utc"), zone, "event_time_utc")
                rv = g(r, "received_at_utc")
                rc = _time(rv, zone, "received_at_utc") if rv not in (None, "") else None
                if rc is not None and rc < t:
                    W("réception antérieure à l'événement, horloge à vérifier")
                sq = g(r, "sequence")
                sq = int(number(sq, "sequence")) if sq not in (None, "") else -1
                if sq >= 0 and kind == "trades":
                    T, Q = raw.setdefault((root, sym), ([], []))
                    T.append(t); Q.append(sq)
                if kind == "quotes":
                    b, a = px("best_bid"), px("best_ask")
                    bs, as_ = int(number(g(r, "bid_size"), "bid_size")), int(number(g(r, "ask_size"), "ask_size"))
                    if a <= b:
                        W("cotation verrouillée ou croisée ignorée"); continue
                    if min(bs, as_) <= 0:
                        raise ValueError("taille de cotation invalide")
                    push(root=root, contract=sym, t=t, recv=rc if rc is not None else t + LAT, seq=sq, bid=b, bsz=bs, ask=a, asz=as_)
                else:
                    q = number(g(r, "quantity"), "quantity")
                    if q <= 0 or q != int(q):
                        raise ValueError(f"quantité {q:g} invalide (entier positif attendu)")
                    fl = str(g(r, "flags") or "").upper()
                    tid = str(g(r, "trade_id") or "")
                    old = pos.get((sym, tid)) if tid else None
                    if "CANCEL" in fl:                       # la vue observée garde la transaction, la vue corrigée l'écarte
                        if old is None:
                            W("annulation sans transaction d'origine, ignorée")
                        else:
                            out["view"][old] = 1; W("transaction annulée : retirée de la seule vue corrigée")
                        continue
                    sd = str(g(r, "aggressor_side") or "").strip().upper()
                    if sd not in SIDES:
                        raise ValueError(f"agresseur « {sd} » inconnu : BUY, SELL ou UNKNOWN attendu ; traduisez d'abord les codes de la source")
                    if "CORR" in fl:
                        if old is None:
                            W("correction sans transaction d'origine, ignorée"); continue
                        out["view"][old] = 1
                        push(root=root, contract=sym, t=out["t"][old], recv=out["recv"][old], seq=out["seq"][old], price=px("price"), qty=int(q), side=SIDES[sd], tid=f"{tid}#c{line}", view=2)
                        W("transaction corrigée : vue observée et vue corrigée conservées")
                        continue
                    if tid:
                        if (sym, tid) in seen:
                            W("doublon écarté (trade_id)"); continue
                        seen.add((sym, tid))
                    push(root=root, contract=sym, t=t, recv=rc if rc is not None else t + LAT, seq=sq, price=px("price"), qty=int(q), side=SIDES[sd], tid=tid or f"L{line}", view=0)
                    if tid:
                        pos[(sym, tid)] = len(out["view"]) - 1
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
        rt = np.array(out["root"])
        rep["by_root"] = {r: {"rows": int((rt == r).sum())} for r in rep["roots"]}
        if kind == "trades":
            v = np.array(out["qty"]); s = np.array(out["side"])
            pct = lambda m: round(100 * float(v[m & (s != 0)].sum()) / float(v[m].sum()), 2)
            rep["signed_pct"] = pct(np.ones(len(v), bool))
            for r in rep["roots"]:
                rep["by_root"][r]["signed_pct"] = pct(rt == r)
            rep["holes"] = sequence_holes(raw)
            rep["sequence"] = {"numbered": sum(len(q) for _, q in raw.values()), "gaps": len(rep["holes"]), "missing": sum(h[4] for h in rep["holes"])}
    return out, rep


def sequence_holes(raw: dict) -> list[list]:
    """Messages absents d'après la numérotation de la source : [actif, contrat, heure avant, heure après, nombre]. Chaque journée de marché est jugée à part."""
    out = []
    for (root, con), (T, Q) in raw.items():
        t, q = np.array(T, np.int64), np.array(Q, np.int64)
        day = _market_day(t)
        for d in np.unique(day):
            k = day == d
            o = np.argsort(q[k], kind="stable")
            tt, qq = t[k][o], q[k][o]
            for i in np.flatnonzero(np.diff(qq) > 1).tolist():
                a, b = int(tt[i]), int(tt[i + 1])
                out.append([root, con, min(a, b), max(a, b), int(qq[i + 1] - qq[i] - 1)])
    return sorted(out, key=lambda h: h[3])


def _market_day(t):
    """Journée de marché : le soir à partir de 18:00 New York appartient au lendemain."""
    h = t // (60 * MIN)                                        # le décalage horaire ne change qu'à une heure pleine
    u, inv = np.unique(h, return_inverse=True)
    return np.array([ny_date(int(x) * 60 * MIN + 6 * 60 * MIN).toordinal() for x in u])[inv]


def preview(path: Path, n=12):
    cols, rows = read_rows(path)
    smp = []
    for i, r in enumerate(rows):
        if i >= n:
            break
        smp.append({k: (str(v) if v is not None else "") for k, v in r.items() if k is not None})
    return {"columns": cols, "sample": smp, **detect(cols)}


def classify_by_quotes(tt, tp, qt, qb, qa, max_age_us):
    """Côté estimé d'après la dernière cotation reçue : achat à l'ask ou au-dessus, vente au bid ou en dessous, sinon 0."""
    i = np.searchsorted(qt, tt, side="right") - 1
    ok = i >= 0
    j = np.maximum(i, 0)
    ok &= (tt - qt[j]) <= max_age_us
    return np.where(ok & (tp >= qa[j]), 1, np.where(ok & (tp <= qb[j]), -1, 0))


VIEWS = {"observed": "(0, 1)", "corrected": "(0, 2)"}


class Datasets:
    def __init__(self, base: Path):
        self.base = Path(base)
        self._tk: OrderedDict = OrderedDict()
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
        return m

    @staticmethod
    def _level(m):
        """Niveau global (le plus faible des actifs) et capacités par actif."""
        f, per = m["files"], {}
        for r in ROOTS:
            g = lambda k: [x["report"]["by_root"][r] for x in f.get(k, []) if r in x["report"].get("by_root", {})]
            tr, q, br = g("trades"), g("quotes"), g("bars")
            if not (tr or br):
                continue
            sg = min((x["signed_pct"] for x in tr), default=0) >= 50 and m.get("signed_by_source", True)
            per[r] = {"level": "A" if tr and sg and q else "B" if tr else "C", "VWAP": "exact" if tr else "approché (HLC3)", "Volume Profile": "exact" if tr else "approximatif",
                      "CVD": "exact" if tr and sg else "estimable" if tr and q else "indisponible", "Footprint": "exact" if tr and sg else "estimable" if tr and q else "indisponible", "RVOL": "exact", "ATR": "exact",
                      "Exécution simulée": "à la transaction" if tr and q else "impossible sans cotations" if tr else "barre suivante (variante OHLCV)"}
        return max((x["level"] for x in per.values()), default="C"), per

    def check_sides(self, ds, limit=200_000):
        """Accord entre l'agresseur fourni et la cotation : révèle un codage inversé. None si non mesurable."""
        out = {}
        for r, d in self.meta(ds)["capabilities"].items():
            q = self.table(ds, "quotes", f"WHERE root='{r}' ORDER BY recv", "recv, bid, ask, contract")
            if q is None or not q.num_rows:
                continue
            t = self.table(ds, "trades", f"WHERE root='{r}' AND side<>0 AND view IN (0,1) AND recv>={q.column('recv')[0].as_py()} ORDER BY recv LIMIT {limit}", "recv, price, side, contract")
            if t is None or not t.num_rows:
                continue
            c = lambda x, n: x.column(n).to_numpy(zero_copy_only=False)
            con = c(t, "contract")[0]
            a, b = c(t, "contract") == con, c(q, "contract") == con
            if not b.any():
                continue
            e = classify_by_quotes(c(t, "recv")[a], c(t, "price")[a], c(q, "recv")[b], c(q, "bid")[b], c(q, "ask")[b], 2 * SEC)
            sd = c(t, "side")[a]
            k = e != 0
            if k.sum() >= 50:
                out[r] = round(100 * float((e[k] == sd[k]).mean()), 1)
        return out

    # --- données attachées à un jeu --------------------------------------------------------------
    def save_gex(self, ds, inst, chain):
        """Ajoute des relevés d'options ; chaque relevé garde ses heures de disponibilité."""
        from dataclasses import asdict
        f = self.path(ds) / f"gex-{inst}.json"
        d = json.loads(f.read_text("utf-8")) if f.exists() else None
        n = asdict(chain)
        if d:
            n["options"] = d["options"] + n["options"]
        f.write_text(json.dumps(n, ensure_ascii=False), "utf-8")
        return len(n["options"])

    def gex_chains(self, ds) -> dict:
        from ..gex.core import Chain, Opt
        out = {}
        for r in ROOTS:
            f = self.path(ds) / f"gex-{r}.json"
            if f.exists():
                d = json.loads(f.read_text("utf-8"))
                out[r] = Chain(**{**d, "options": [Opt(**o) for o in d["options"]]})
        return out

    def set_macro(self, ds, messages: list, note=""):
        """Calendrier historique du jeu, avec ses heures de réception."""
        m = self.meta(ds)
        m["macro_messages"] = sorted(messages, key=lambda x: x[0])
        m["macro_note"] = note
        (self.path(ds) / "meta.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), "utf-8")
        return m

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
            return con.sql(f"SELECT {cols} FROM read_parquet($f) {where}", params={"f": fs}).to_arrow_table()
        finally:
            con.close()

    def volumes(self, ds):
        """{racine: {jour NY: {contrat: volume}}}"""
        m = self.meta(ds)
        kind = "trades" if "trades" in m["files"] else "bars"
        t = self.table(ds, kind, ("WHERE view IN (0,1) " if kind == "trades" else "") + "GROUP BY 1,2,3 ORDER BY 1,2,3", f"root, contract, (t // 3600000000) AS hr, sum({'qty' if kind == 'trades' else 'v'})::BIGINT AS vol")
        out: dict = {}
        for r in t.to_pylist():
            d = ny_date(r["hr"] * 3600 * SEC)
            x = out.setdefault(r["root"], {}).setdefault(d, {})
            x[r["contract"]] = x.get(r["contract"], 0) + r["vol"]
        return {r: out[r] for r in ROOTS if r in out}          # ordre fixe, quel que soit celui de la base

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
        out, block, notes, due = {}, {}, [], []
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
            if days and not fict:                     # état des échéances à la dernière séance du jeu
                d = days[-1]
                span = [x for x in (d + timedelta(i) for i in range(400)) if cal.is_open(x)]
                for c in sorted(allc, key=lambda c: (c.month, c.contract_id)):
                    ok, left, why = eligibility(c, d, span, 5, cur if cur and cur.contract_id != c.contract_id else None)
                    due.append({"root": r, "contract": c.contract_id, "month": c.month, "last_trade": str(c.last_trade) if c.last_trade else None, "first_notice": str(c.first_notice) if c.first_notice else None, "days_left": left,
                                "volume": vol[r][d].get(c.contract_id, 0), "ok": ok, "reason": why, "active": out.get(r, {}).get(d) == c.contract_id, "day": str(d)})
        return {"contracts": out, "expiries": due, "block": block, "rolls": notes, "days": sorted({d for x in out.values() for d in x})}

    def ticks(self, ds, root, contract, a, b, view="observed", est_age_us=None) -> Ticks | None:
        """Transactions d'une séance passée. est_age_us : classe les agresseurs inconnus par la cotation antérieure."""
        key = (ds, self.meta(ds)["version"], root, contract, a, b, view, est_age_us)
        if key in self._tk:
            self._tk.move_to_end(key)
            return self._tk[key]
        w = f"WHERE root='{root}' AND contract='{contract.replace(chr(39), '')}' AND t>={int(a)} AND t<{int(b)}"
        t = self.table(ds, "trades", f"{w} AND view IN {VIEWS[view]} ORDER BY recv, seq, t")
        if t is None:
            return None
        k = Ticks()
        c = lambda n: t.column(n).to_numpy()
        k.root, k.tt, k.tp, k.tq, k.ts = root, c("t"), c("price"), c("qty"), c("side")
        k.qt = np.zeros(0, np.int64)
        if est_age_us and (k.ts == 0).any():
            q = self.table(ds, "quotes", f"{w} ORDER BY recv", "recv, bid, ask")
            if q is not None and q.num_rows:
                e = classify_by_quotes(c("recv"), k.tp, *(q.column(n).to_numpy() for n in ("recv", "bid", "ask")), est_age_us)
                k.ts = np.where(k.ts == 0, e, k.ts)
        self._tk[key] = k
        while len(self._tk) > 120:
            self._tk.popitem(last=False)
        return k

    def bars(self, ds, root, contract, a, b):
        t = self.table(ds, "bars", f"WHERE root='{root}' AND contract='{contract.replace(chr(39), '')}' AND t>={int(a)} AND t<{int(b)} ORDER BY t")
        return [] if t is None else t.to_pylist()

    def holes(self, ds, root, contract, a, b) -> list:
        """Trous prouvés par la source dans [a, b[. Vide si elle ne garantit pas une numérotation continue : un saut ne prouverait rien."""
        m = self.meta(ds)
        if not m.get("sequence_contiguous"):
            return []
        return [h for f in m["files"].get("trades", []) for h in f["report"].get("holes") or [] if h[0] == root and h[1] == contract and a <= h[3] < b]

    def events(self, ds, contracts: dict, a, b, view="observed"):
        """Événements [a, b[ des contrats actifs, triés par réception."""
        L = []
        for root, con in contracts.items():
            w = f"WHERE root='{root}' AND contract='{con.replace(chr(39), '')}' AND t>={int(a)} AND t<{int(b)}"
            t, q = self.table(ds, "trades", f"{w} AND view IN {VIEWS[view]}"), self.table(ds, "quotes", w)
            if q is not None:
                L.append([(r["recv"], 0, root, r["t"], None, r["bid"], r["bsz"], r["ask"], r["asz"]) for r in q.to_pylist()])
            if t is not None:
                L.append([(r["recv"], 1, root, r["t"], None, r["price"], r["qty"], r["side"], r["tid"]) for r in t.to_pylist()])
            if t is None or not t.num_rows:
                L.append([(r["recv"], 3, root, r["t"], None, r["o"], r["h"], r["l"], r["c"], r["v"]) for r in self.bars(ds, root, con, a, b)])
            L.append([(h[3] + LAT, 2, root, h[3], None, "hole", h[2], h[4]) for h in self.holes(ds, root, con, a, b)])
        return merge(L)
