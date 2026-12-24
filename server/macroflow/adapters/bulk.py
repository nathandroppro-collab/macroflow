"""Import par blocs, pour les fichiers de plusieurs millions de lignes.

Une ligne « simple » (heure ISO, nombre à point décimal, sens connu) est contrôlée avec tout son bloc. Toute autre ligne repasse par le contrôle unitaire de files.py,
qui l'accepte ou donne le motif exact du rejet. Les deux chemins rendent donc les mêmes données et le même rapport ; un test le vérifie.
Les lignes valides partent au fur et à mesure dans un fichier Parquet : la mémoire ne dépend pas de la taille du fichier.
"""
from __future__ import annotations
import csv
from datetime import datetime, timedelta
from pathlib import Path
import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq
from ..instruments import SPECS, ROOTS
from ..timeutil import MIN, SEC, zone as zone_of
from . import files as FL, formats as FM

SEUIL = 8 << 20                                          # au-delà de 8 Mo, lecture par blocs
BLOC, LIGNES, H = 32 << 20, 1 << 20, 60 * MIN
# Dates qui existent toujours ; le 29 février repasse par le contrôle ligne par ligne.
JOUR = r"^(19[7-9]\d|20\d\d)-((0[13578]|1[02])-(0[1-9]|[12]\d|3[01])|(0[469]|11)-(0[1-9]|[12]\d|30)|02-(0[1-9]|1\d|2[0-8]))"
ISO, ZONE = JOUR + r"[T ]([01]\d|2[0-3]):[0-5]\d:[0-5]\d(\.\d{1,9})?", r"(Z|[+-](0\d|1[0-4]):[0-5]\d)$"
SCID = np.dtype([("t", "<i8"), ("o", "<f4"), ("h", "<f4"), ("l", "<f4"), ("c", "<f4"), ("n", "<u4"), ("v", "<u4"), ("b", "<u4"), ("a", "<u4")])
COLS = {"trades": ("root", "contract", "t", "recv", "seq", "price", "qty", "side", "tid", "view"), "quotes": ("root", "contract", "t", "recv", "seq", "bid", "bsz", "ask", "asz")}
TEXTE = {"root", "contract", "tid"}


JOINT = pa.schema([(c, pa.string() if c in TEXTE else pa.int64()) for c in FL.QUO])


def usable(path: Path, kind: str, f: FM.Format | None) -> bool:
    """Les bougies, peu nombreuses, et les petits fichiers gardent le contrôle ligne par ligne."""
    return kind in COLS and path.stat().st_size > SEUIL and (f is None or f.id in ("nt-ticks", "nt-replay", "ts-event", "scid"))


# --- colonnes entières -------------------------------------------------------------------------
_np = lambda a: a.to_numpy(zero_copy_only=False)
_is = lambda a, rx: _np(pc.fill_null(pc.match_substring_regex(a, rx), False)).astype(bool)
_only = lambda a, m: pc.if_else(pa.array(m), a, pa.scalar(None, a.type))


def _num(a):
    """(valeurs, lignes simples) : entiers ou nombres à point décimal, sans signe ni espace."""
    if pa.types.is_floating(a.type) or pa.types.is_integer(a.type):
        v = _np(a.cast(pa.float64()))
        return np.nan_to_num(v), np.isfinite(v)
    m = _is(a, r"^\d{1,15}(\.\d{1,12})?$")
    return np.nan_to_num(_np(pc.cast(_only(a, m), pa.float64()))), m


def _utc(us, zone):
    """Heures locales vers UTC. Le décalage ne change qu'à une heure pleine."""
    u, inv = np.unique(us // H, return_inverse=True)
    off = [int((datetime(1970, 1, 1) + timedelta(hours=int(x))).replace(tzinfo=zone).utcoffset().total_seconds()) * SEC for x in u]
    return us - np.array(off, np.int64)[inv]


def _times(a, zone):
    """(µs UTC, lignes simples)."""
    if pa.types.is_timestamp(a.type):
        ok = ~_np(a.is_null()).astype(bool)
        v = _np(pc.fill_null(a.cast(pa.timestamp("us", a.type.tz), safe=False).cast(pa.int64()), 0))
        return (v if a.type.tz else _utc(v, zone)), ok
    if pa.types.is_integer(a.type):
        a = a.cast(pa.string())
    out, ok = np.zeros(len(a), np.int64), np.zeros(len(a), bool)
    z = _is(a, ISO + ZONE)
    if z.any():
        out[z] = _np(pc.cast(a.filter(pa.array(z)), pa.timestamp("ns", "UTC")).cast(pa.int64())) // 1000
    n = ~z & _is(a, ISO + "$")
    if n.any():
        out[n] = _utc(_np(pc.cast(a.filter(pa.array(n)), pa.timestamp("ns")).cast(pa.int64())) // 1000, zone)
    e = ~z & ~n & _is(a, r"^\d{10,18}$")
    if e.any():
        x = _np(a.filter(pa.array(e)).cast(pa.int64()))
        out[e] = np.where(x < 10**11, x * SEC, np.where(x < 10**14, x * 1000, np.where(x < 10**17, x, x // 1000)))
    ok = z | n | e
    return out, ok


def _nt_times(a, zone):
    """« 20260302 093000 1230000 » : date, heure et dix-millionièmes de seconde, dans le fuseau choisi."""
    full, size = np.zeros(len(a), np.int64), _np(pc.fill_null(pc.binary_length(a), 0))
    n = 23 if (size == 23).any() else 15
    keep = size == n                                                          # les autres longueurs passent par le contrôle ligne par ligne
    a = a.filter(pa.array(keep))
    if not len(a):
        return full, keep
    off = np.frombuffer(a.buffers()[1], np.int32)[a.offset: a.offset + len(a) + 1]
    B = np.frombuffer(a.buffers()[2], np.uint8)[off[0]:off[-1]].reshape(-1, n).astype(np.int64) - 48
    blank = [8] + ([15] if n == 23 else [])
    D = np.delete(B, blank, 1)
    ok = ((D >= 0) & (D <= 9)).all(1) & (B[:, blank] == -16).all(1)
    v = lambda i, k: sum(D[:, i + j] * 10 ** (k - 1 - j) for j in range(k))
    y, mo, d, h, mi, s = v(0, 4), v(4, 2), v(6, 2), v(8, 2), v(10, 2), v(12, 2)
    last = np.array([0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31] + [0] * 87)[np.clip(mo, 0, 99)] + ((mo == 2) & (y % 4 == 0) & ((y % 100 != 0) | (y % 400 == 0)))
    ok &= (mo >= 1) & (mo <= 12) & (d >= 1) & (d <= last) & (h < 24) & (mi < 60) & (s < 60) & (y > 1970)
    yy = y - (mo <= 2); era = yy // 400; q = yy - era * 400
    days = era * 146097 + q * 365 + q // 4 - q // 100 + (153 * (mo + np.where(mo > 2, -3, 9)) + 2) // 5 + d - 1 - 719468
    us = ((days * 24 + h) * 60 + mi) * MIN + s * SEC + (v(14, 6) if n == 23 else 0)
    good = keep.copy()
    good[keep] = ok
    full[good] = _utc(us[ok], zone)
    return full, good


def _codes(a, table):
    """Colonne à peu de valeurs distinctes traduite par table(texte) -> entier, ou None si la valeur n'est pas simple."""
    d = pc.dictionary_encode(a)
    vals = [table(x) for x in d.dictionary.to_pylist()]
    lut, good = np.array([v if v is not None else 0 for v in vals] or [0], np.int64), np.array([v is not None for v in vals] or [False])
    i = _np(pc.fill_null(d.indices, 0)).astype(np.int64)
    ok = ~_np(a.is_null()).astype(bool)
    return lut[i], good[i] & ok


# --- lecture ------------------------------------------------------------------------------------
def _text(path, names, delim, used, progress, bad):
    size = max(1, path.stat().st_size)
    with path.open("rb") as raw:
        rd = pacsv.open_csv(raw, read_options=pacsv.ReadOptions(block_size=BLOC, column_names=names), parse_options=pacsv.ParseOptions(delimiter=delim, invalid_row_handler=lambda r: bad.append(r.number) or "skip"),
                            convert_options=pacsv.ConvertOptions(column_types={c: pa.string() for c in used}, include_columns=used, strings_can_be_null=False, include_missing_columns=True))
        for b in rd:
            progress(min(1.0, raw.tell() / size))
            yield {c: b.column(i) for i, c in enumerate(b.schema.names)}, b.num_rows


def _blocks(path, f, kind, mapping, tz, progress, bad):
    """Blocs préparés : champs déjà convertis, masque des lignes simples et lecture d'une ligne isolée."""
    zone, const = zone_of(tz), FL.fixed(mapping)
    if f and f.id == "scid":
        hs, rs, _ = FM.scid_head(path, 1)
        M = np.memmap(path, SCID, "r", hs, ((path.stat().st_size - hs) // rs,))
        for i in range(0, len(M), LIGNES):
            x = np.array(M[i:i + LIGNES])
            progress((i + len(x)) / len(M))
            yield {"n": len(x), "sym": const.get("instrument_id", ""), "t": (x["t"] - FM.EPOQUE, np.ones(len(x), bool)), "price": (np.round(x["c"].astype(np.float64) * f.scale, 2), np.isfinite(x["c"])), "qty": (x["v"].astype(np.float64), np.ones(len(x), bool)), "bid": (np.round(x["l"].astype(np.float64) * f.scale, 2), np.isfinite(x["l"])), "ask": (np.round(x["h"].astype(np.float64) * f.scale, 2), np.isfinite(x["h"])),
                   "side": (np.where((x["a"] > 0) & (x["b"] == 0), 1, np.where((x["b"] > 0) & (x["a"] == 0), -1, 0)), np.ones(len(x), bool)), "row": lambda k, x=x: FM.scid_row(tuple(v.item() for v in x[k]), f)}
        return
    if path.suffix.lower() in (".parquet", ".pq"):
        P, done = pq.ParquetFile(path), 0

        def src():
            nonlocal done
            for b in P.iter_batches(LIGNES, columns=sorted({c for c in mapping.values() if c and not c.startswith("=")})):
                done += b.num_rows
                progress(done / max(1, P.metadata.num_rows))
                yield {c: b.column(i) for i, c in enumerate(b.schema.names)}, b.num_rows
        it = src()
    else:
        names = [f"_{i}" for i in range(3 if f.id == "nt-ticks" else 5)] if f and f.first == 1 else None
        with path.open("r", encoding="utf-8-sig", newline="") as h:
            head = h.read(8192)
        try:
            delim = ";" if names else csv.Sniffer().sniff(head, ",;\t|").delimiter
        except csv.Error:
            delim = ","
        it = _text(path, names, delim, names or sorted({c for c in mapping.values() if c and not c.startswith("=")}), progress, bad)
    for C, n in it:
        if f and f.id.startswith("nt-"):
            p, q = _num(C["_1"]), _num(C["_2" if f.id == "nt-ticks" else "_4"])
            B = {"n": n, "sym": const.get("instrument_id", ""), "t": _nt_times(C["_0"], zone), "price": p, "qty": q, "row": lambda k, C=C: FM.nt_row([C[c][k].as_py() for c in C], f)}
            if f.id == "nt-replay":
                b, a = B["bid"], B["ask"] = _num(C["_2"]), _num(C["_3"])
                B["side"] = np.where((p[0] >= a[0]) & (a[0] > 0), 1, np.where((p[0] > 0) & (p[0] <= b[0]), -1, 0)), b[1] & a[1]
            yield B
            continue
        g = lambda k: C[mapping[k]] if mapping.get(k) and k not in const else None
        row = (lambda k, C=C: FM.table_row({c: C[c][k].as_py() for c in C}, f)) if f else (lambda k, C=C: {c: C[c][k].as_py() for c in C})
        B = {"n": n, "sym": const["instrument_id"] if "instrument_id" in const else g("instrument_id"), "t": _times(g("event_time_utc"), zone), "row": row}
        if g("received_at_utc") is not None:
            x = g("received_at_utc")
            void = _np(pc.fill_null(pc.equal(x, ""), True)).astype(bool) if pa.types.is_string(x.type) else _np(x.is_null()).astype(bool)
            v, ok = _times(x, zone)
            B["recv"] = v, ok, void
        if g("sequence") is not None:
            x = g("sequence")
            void = _np(pc.fill_null(pc.equal(x, ""), True)).astype(bool) if pa.types.is_string(x.type) else _np(x.is_null()).astype(bool)
            m = _is(x, r"^\d{1,18}$") if pa.types.is_string(x.type) else ~void
            B["seq"] = np.where(m, _np(pc.fill_null(pc.cast(_only(x, m), pa.int64()), -1)), -1), m | void
        if kind == "quotes":
            B |= {k: _num(g(c)) for k, c in (("bid", "best_bid"), ("bsz", "bid_size"), ("ask", "best_ask"), ("asz", "ask_size"))}
        else:
            B["price"], B["qty"] = _num(g("price")), _num(g("quantity"))
            if f and f.id == "ts-event" and pa.types.is_string(g("price").type):
                k = _is(g("price"), r"^\d{10,}$")
                B["price"] = np.where(k, B["price"][0] / 1e9, B["price"][0]), B["price"][1]
            if g("aggressor_side") is not None:
                tr = (lambda x: FL.SIDES.get(FM.AB.get((x or "").strip(), x))) if f and f.id == "ts-event" else (lambda x: FL.SIDES.get(str(x if x is not None else "").strip().upper()))
                x = g("aggressor_side")
                B["side"] = _codes(pc.fill_null(x, "") if pa.types.is_string(x.type) else x.cast(pa.string()), tr)
            if g("best_bid") is not None and g("best_ask") is not None:
                B |= {k: _num(g(c)) for k, c in (("bid", "best_bid"), ("ask", "best_ask"), ("bsz", "bid_size"), ("asz", "ask_size")) if g(c) is not None}
            if g("trade_id") is not None:
                B["tid"] = pc.fill_null(g("trade_id").cast(pa.string()), "")
            if g("flags") is not None:
                B["flags"] = pc.fill_null(g("flags").cast(pa.string()), "")
        yield B


class Correction(Exception):
    """Annulations ou corrections présentes : elles se rapportent à des lignes antérieures, le contrôle ligne par ligne s'en charge."""


def run(path: Path, kind: str, mapping: dict, tz: str, dest: Path, since: int | None = None, progress=lambda p: None) -> dict:
    """Contrôle le fichier et écrit ses lignes valides dans `dest` (Parquet). Rend le même rapport que files.parse."""
    import duckdb
    f = FM.recognise(path) if path.suffix.lower() not in (".parquet", ".pq") else None
    check, first, bad = FL.checker(kind, mapping, tz), f.first if f else 2, []
    warn, errs, nerr, n, valid, skipped = {}, [], 0, 0, 0, 0
    W = lambda k, m=1: warn.__setitem__(k, warn.get(k, 0) + int(m)) if m else None
    schema = pa.schema([(c, pa.string() if c in TEXTE else pa.int64()) for c in COLS[kind]])
    syms: dict[str, int] = {}                              # contrat -> code
    names, roots = [], []
    seen, prev, raw, by = np.zeros(0, np.uint64), {}, {}, {}
    joined = kind == "trades" and bool(mapping.get("best_bid") and mapping.get("best_ask"))
    last, lost, kept = {}, 0, {}                           # cotations jointes aux transactions
    side = pq.ParquetWriter(dest.with_suffix(".cotations"), JOINT, compression="zstd") if joined else None
    lo, hi, clock = None, None, FL.Clock(tz)
    con = duckdb.connect()

    def code(s):
        """Code du contrat, ou None si l'actif n'est pas suivi."""
        s = str(s if s is not None else "").strip()
        r = FL.root_of(s)
        if r is None:
            return None
        if s not in syms:
            syms[s] = len(names); names.append(s); roots.append(r)
        return syms[s]
    tmp = dest.with_suffix(".part")
    with pq.ParquetWriter(tmp, schema, compression="zstd") as out:
        for B in _blocks(path, f, kind, mapping, tz, progress, bad):
            m, start = B["n"], first + n
            n += m
            if "flags" in B and _is(B["flags"], "(?i)cancel|corr").any():
                raise Correction
            if isinstance(B["sym"], str):
                c = code(B["sym"])
                con_, ok = np.full(m, c or 0), np.full(m, c is not None)
            else:
                con_, ok = _codes(pc.fill_null(B["sym"].cast(pa.string()), ""), code)
            t, k = B["t"]; ok = ok & k
            tick = np.array([SPECS[r].tick for r in roots] or [1.0])[con_]

            def px(v, good):
                x = v / tick
                r = np.round(x)
                return r.astype(np.int64), good & (np.abs(x - r) < 1e-6) & (r > 0)
            V = {"t": t}
            seq, k = B.get("seq", (np.full(m, -1, np.int64), True)); ok &= k; V["seq"] = seq
            if "recv" in B:
                rv, k, void = B["recv"]; ok &= k | void
                late = void
                V["recv"] = np.where(void, t + FL.LAT, rv)
                early = ~void & (rv < t)
            else:
                late, early, V["recv"] = np.ones(m, bool), np.zeros(m, bool), t + FL.LAT
            crossed = None
            if kind == "trades":
                V["price"], k = px(*B["price"]); ok &= k
                q, k = B["qty"]; ok &= k & (q > 0) & (q == np.floor(q)); V["qty"] = q.astype(np.int64)
                s, k = B.get("side", (np.zeros(m, np.int64), True)); ok &= k; V["side"] = s
            else:
                for a, z in (("bid", "bsz"), ("ask", "asz")):
                    V[a], k = px(*B[a]); ok &= k
                    q, k = B[z]; ok &= k; V[z] = np.floor(q).astype(np.int64)
                crossed = ok & (V["ask"] <= V["bid"])
                ok &= crossed | ((V["bsz"] > 0) & (V["asz"] > 0))
            W("réception antérieure à l'événement, horloge à vérifier", (ok & early).sum())
            if joined:
                b, kb = px(*B["bid"]); a, ka = px(*B["ask"])
                z = [np.maximum(1, np.floor(B[k][0]).astype(np.int64)) if k in B else np.ones(m, np.int64) for k in ("bsz", "asz")]
                clean = kb & ka
                for k in ("bsz", "asz"):
                    clean &= B[k][1] if k in B else True
                Jq, jok = {"bid": b, "bsz": z[0], "ask": a, "asz": z[1]}, clean & (a > b)
                ok &= clean                                # cotation à relire une à une : la transaction, elle, reste valable
            tid = B.get("tid")
            fix, num = {}, {}                              # lignes reprises une à une : position -> valeurs
            for i in np.flatnonzero(~ok).tolist():
                try:
                    try:
                        v = check(B["row"](i), W)
                    finally:
                        if check.num:
                            num[i] = check.num
                    if v is not None:
                        fix[i] = v
                except (ValueError, TypeError, KeyError) as e:
                    nerr += 1
                    if len(errs) < FL.MAX_ERR:
                        errs.append({"line": start + i, "message": str(e) or "valeur illisible"})
            if crossed is not None:
                W("cotation verrouillée ou croisée ignorée", crossed.sum())
                ok &= ~crossed
            T = np.full(m, "", object) if tid is not None and fix else None
            for i, v in fix.items():
                c = code(v["contract"]); con_[i] = c
                for a in V:
                    V[a][i] = v[a]
                late[i] = v["late"]; ok[i] = True
                if joined:
                    x = v["quote"]; jok[i] = x is not None
                    for a, y in zip(("bid", "bsz", "ask", "asz"), x or ()):
                        Jq[a][i] = y
                if T is not None:
                    T[i] = v["tid"]
            if kind == "trades" and "seq" in B:            # numérotation de tous les messages lus, doublons et rejets compris
                w = np.flatnonzero(seq >= 0)
                w = w[ok[w]] if len(w) else w
                for c in np.unique(con_[w]):
                    j = w[con_[w] == c]; raw.setdefault(int(c), []).append((t[j] if not fix else V["t"][j], V["seq"][j]))
                for i, (r, s, tt, sq) in num.items():
                    if not ok[i]:
                        raw.setdefault(code(s), []).append((np.array([tt]), np.array([sq])))
            if since is not None:
                old = ok & (V["t"] < since); skipped += int(old.sum()); ok &= ~old
            w = np.flatnonzero(ok)
            if kind == "trades" and tid is not None and len(w):
                tid = pa.array(np.where(T != "", T, _np(tid)), pa.string()) if T is not None else tid
                x = pa.table({"a": pa.array(con_[w]), "b": tid.take(pa.array(w))})      # doublons : même contrat et même identifiant que toute ligne déjà lue
                h = con.sql("SELECT hash(a, b) AS h FROM x").to_arrow_table()["h"].to_numpy()
                some = _np(pc.not_equal(x["b"].combine_chunks(), "")).astype(bool)
                _, i0 = np.unique(h, return_index=True)
                new = np.zeros(len(h), bool); new[i0] = True
                if len(seen):
                    p = np.minimum(np.searchsorted(seen, h), len(seen) - 1); new &= seen[p] != h
                new |= ~some
                W("doublon écarté (trade_id)", (~new).sum())
                w = w[new]
                seen = np.concatenate([seen, np.sort(h[new & some])]); seen.sort(kind="stable")      # deux suites déjà triées : fusion en un passage
            if not len(w):
                continue
            tt, cc = V["t"][w], con_[w]
            for c in np.unique(cc).tolist():
                x = tt[cc == c]; top = np.maximum.accumulate(np.r_[prev.get(c, 0), x])
                W("ligne hors ordre chronologique, triée à la lecture", (top[:-1] > x).sum()); prev[c] = int(top[-1])
                y = by.setdefault(c, [0, 0, 0]); y[0] += len(x)
                if kind == "trades":
                    q, s = V["qty"][w][cc == c], V["side"][w][cc == c]; y[1] += int(q.sum()); y[2] += int(q[s != 0].sum())
            W(FL.SANS_RECV, late[w].sum())
            if joined:
                lost += int((~jok[w]).sum())
                for c in np.unique(cc).tolist():
                    j = w[(cc == c) & jok[w]]
                    if not len(j):
                        continue
                    K = np.stack([Jq["bid"][j], Jq["ask"][j], V["t"][j] // FL.PAS], 1)
                    j = j[(K != np.concatenate([last.get(c, np.full((1, 3), -1)), K[:-1]])).any(1)]
                    last[c] = K[-1:]; kept[c] = kept.get(c, 0) + len(j)
                    q = {"root": pa.repeat(roots[c], len(j)), "contract": pa.repeat(names[c], len(j)), "t": V["t"][j], "recv": V["recv"][j], "seq": np.full(len(j), -1), **{k: Jq[k][j] for k in Jq}}
                    side.write_table(pa.table([q[k] for k in FL.QUO], schema=JOINT), row_group_size=1 << 18)
            clock.add(tt, V["qty"][w] if kind == "trades" else np.ones(len(w), np.int64))
            lo, hi, valid = min(lo or int(tt.min()), int(tt.min())), max(hi or 0, int(tt.max())), valid + len(w)
            col = {**{a: pa.array(V[a][w]) for a in V}, "root": pa.DictionaryArray.from_arrays(pa.array(cc.astype(np.int32)), pa.array(roots)).cast(pa.string()), "contract": pa.DictionaryArray.from_arrays(pa.array(cc.astype(np.int32)), pa.array(names)).cast(pa.string())}
            if kind == "trades":
                x = tid.take(pa.array(w)) if tid is not None else None
                col |= {"view": pa.array(np.zeros(len(w), np.int64)), "tid": _only(x, _np(pc.not_equal(x, "")).astype(bool)) if x is not None else pa.nulls(len(w), pa.string())}
            out.write_table(pa.table([col[c] for c in COLS[kind]], schema=schema), row_group_size=1 << 18)
    con.close()
    if side:
        side.close()
    for r in bad:
        nerr += 1; n += 1
        if len(errs) < FL.MAX_ERR:
            errs.append({"line": r or 0, "message": "nombre de colonnes différent de celui de l'en-tête"})
    rep = {"kind": kind, "rows": n, "valid": valid, "errors": nerr, "error_lines": sorted(errs, key=lambda e: e["line"]), "warnings": warn}
    if skipped:
        rep["skipped"] = skipped
    if valid:
        tmp.replace(dest)
        R = {}
        for c, y in by.items():
            z = R.setdefault(roots[c], [0, 0, 0]); z[:] = [a + b for a, b in zip(z, y)]
        rep |= FL.summary(kind, lo, hi, [names[c] for c in by], {r: R[r] for r in sorted(R)}, clock)
        if kind == "trades":
            j = {(roots[c], names[c]): tuple(np.concatenate(x) for x in zip(*L)) for c, L in raw.items()}
            rep |= FL.numbering(j)
            if not kept:
                dest.with_suffix(".cotations").unlink(missing_ok=True)
            if kept or lost:
                q = {r: sum(n for c, n in kept.items() if roots[c] == r) for r in ROOTS}
                rep["joined"] = {"cols": dest.with_suffix(".cotations"), **FL.joined_info({r: n for r, n in q.items() if n}, lost, mapping)}
    else:
        tmp.unlink()
    return rep
