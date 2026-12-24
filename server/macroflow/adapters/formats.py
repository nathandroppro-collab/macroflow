"""Exports de plateformes reconnus d'après leur contenu et ramenés aux colonnes de MACROFLOW.

Rien n'est deviné en silence : le format reconnu et chaque hypothèse sont écrits dans l'aperçu, avant l'import.
"""
from __future__ import annotations
import csv, re, struct
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

NOM = re.compile(r"(?<![A-Z])(M(?:ES|NQ|GC)(?: ?\d\d-\d\d(?!\d)|[FGHJKMNQUVXZ]\d{1,2}(?!\d)|\d!)?)(?![A-Z])")
SANS_ENTETE = re.compile(r"^\d{8} \d{6}(?: \d{7})?;")
SCID, EPOQUE, TICK = b"SCID", 2_209_161_600_000_000, struct.Struct("<q4f4I")        # microsecondes entre le 30/12/1899 et 1970
OUVERT_SPECIAL = -1e36                                             # valeurs négatives immenses : première ou dernière partie d'une transaction groupée


@dataclass
class Format:
    id: str
    name: str
    kind: str
    cols: list[str]
    signed: bool | None = None                 # agresseur fourni par la source (vrai), déduit (faux), absent (None)
    notes: list[str] = field(default_factory=list)
    first: int = 2                             # numéro de la première ligne de données
    scale: float = 1.0                         # facteur appliqué aux prix du fichier


def contract_of(path: Path) -> str:
    """Contrat lu dans le nom du fichier, sinon chaîne vide."""
    m = NOM.search(re.sub(r"^[0-9a-f]{32}-", "", path.stem).upper())
    return m[1] if m else ""


def recognise(path: Path) -> Format | None:
    """Format connu, ou None pour un tableau ordinaire avec en-tête."""
    with path.open("rb") as f:
        head = f.read(8192)
    con = contract_of(path)
    miss = [] if con else ["Le nom du fichier ne donne pas le contrat : indiquez-le ci-dessous."]
    if head[:4] == SCID:
        return _scid(path, miss)
    text = head.decode("utf-8-sig", "replace")
    first = text.split("\n", 1)[0].strip()
    if SANS_ENTETE.match(first):
        n = first.count(";")
        if n == 2:
            return Format("nt-ticks", "NinjaTrader, transactions sans cotation", "trades", ["event_time_utc", "price", "quantity"], None, miss + ["Ce fichier ne dit pas qui a pris l'initiative : CVD et footprint resteront indisponibles.", FUSEAU], 1)
        if n == 4:
            return Format("nt-replay", "NinjaTrader, transactions avec bid et ask", "trades", ["event_time_utc", "price", "bid", "ask", "quantity", "aggressor_side"], False, miss + ["Agresseur déduit : achat à l'ask ou au-dessus, vente au bid ou en dessous.", JOINTES, FUSEAU], 1)
        if n == 5:
            return Format("nt-bars", "NinjaTrader, bougies d'une minute", "bars", ["start_utc", "open", "high", "low", "close", "volume"], None, miss + ["L'heure du fichier est celle de la fin de la bougie : elle est reculée d'une minute.", FUSEAU], 1)
        return None
    try:
        cols = next(csv.reader([first], csv.Sniffer().sniff(text, ",;\t|")))
    except (csv.Error, StopIteration):
        return None
    cols = [c.strip() for c in cols]
    low = [c.lower() for c in cols]
    if {"ts_event", "price", "size", "side", "publisher_id"} <= set(low):
        return Format("ts-event", "Transactions normalisées (ts_event, side A ou B)", "trades", cols, True, (["Une seule famille de contrats par fichier sans colonne « symbol » : le contrat vient du nom du fichier."] + miss if "symbol" not in low else []) + ["Codes traduits : A, vendeur à l'initiative ; B, acheteur à l'initiative ; N, inconnu."])
    if low[:2] == ["date", "time"] and {"open", "high", "low", "last", "volume"} <= set(low):
        return Format("sierra-texte", "Sierra Chart, export en texte", "bars", ["start_utc", *cols], None, miss + ["Bougies d'une minute attendues, datées de leur début. Pour les transactions, importez plutôt le fichier .scid.", FUSEAU])
    if {"time", "open", "high", "low", "close"} <= set(low) and not {"symbol", "instrument_id", "instrument", "contract", "ticker"} & set(low):
        return Format("bougies-sans-contrat", "Bougies sans colonne de contrat", "bars", cols, None, miss + ["Bougies d'une minute attendues, datées de leur début."])
    return None


JOINTES = "Le bid et l'ask notés à chaque transaction servent de cotations. Leur taille est inconnue : un contrat est supposé disponible."
FUSEAU = "Le fichier n'indique pas son fuseau : choisissez-le, le contrôle de la pause de 17 h à 18 h New York le vérifiera."


def _scid(path, miss):
    hs, rs, L = scid_head(path)
    if not L:
        raise ValueError("Fichier .scid vide")
    tick = sum(r[5] <= 1 for r in L) >= .98 * len(L)
    k = 1.0
    if all(float(r[4]).is_integer() for r in L):                # aucun prix à décimales : la source les enregistre en centièmes ou en dixièmes
        k = .1 if contract_of(path).startswith("MGC") else .01
    notes = miss + ([f"Prix enregistrés sans décimales : multipliés par {k:g}.".replace(".", ",", 1)] if k != 1 else [])
    if tick:
        return Format("scid", "Sierra Chart, transactions (.scid)", "trades", ["event_time_utc", "price", "bid", "ask", "quantity", "aggressor_side"], False, notes + ["Agresseur lu dans les volumes au bid et à l'ask de chaque transaction. Cochez la case ci-dessous si votre source les fournit elle-même.", JOINTES, "Heures en UTC, comme l'écrit Sierra Chart."], 1, k)
    return Format("scid-bars", "Sierra Chart, bougies (.scid)", "bars", ["start_utc", "open", "high", "low", "close", "volume"], None, notes + ["Enregistrements groupés, pas transaction par transaction : réglez Sierra Chart sur « 1 Tick » pour obtenir le CVD et le footprint."], 1, k)


def scid_head(path, n=4000):
    """(taille de l'en-tête, taille d'un enregistrement, premiers enregistrements)."""
    with path.open("rb") as f:
        h = f.read(56)
        hs, rs = struct.unpack_from("<II", h, 4)
        if rs != TICK.size or not 16 <= hs <= 4096:
            raise ValueError("Version de fichier .scid inconnue")
        f.seek(hs)
        b = f.read(rs * n)
    return hs, rs, list(TICK.iter_unpack(b[:len(b) // rs * rs]))


def rows(path: Path, f: Format, delimiter=","):
    """Lignes d'un format reconnu, sous forme de dictionnaires aux colonnes de `f.cols`."""
    if f.id.startswith("scid"):
        hs, rs, _ = scid_head(path, 1)
        with path.open("rb") as h:
            h.seek(hs)
            while b := h.read(rs * 65536):
                for r in TICK.iter_unpack(b[:len(b) // rs * rs]):
                    yield scid_row(r, f)
        return
    with path.open("r", encoding="utf-8-sig", newline="") as h:
        if f.id.startswith("nt-"):
            for x in h:
                yield nt_row(x.strip().split(";"), f)
        else:
            for r in csv.DictReader(h, delimiter=delimiter):
                yield table_row(r, f)


def scid_row(r, f):
    t, o, h, l, c, n, v, bv, av = r
    k = f.scale
    p = lambda x: round(x * k, 6 if k == 1 else 4) if k != 1 else round(x, 4)      # nombres à simple précision : 4290,1 est lu 4290,10009765625
    if f.kind == "bars":
        return {"start_utc": t - EPOQUE, "open": p(o), "high": p(h), "low": p(l), "close": p(c), "volume": v}
    return {"event_time_utc": t - EPOQUE, "price": p(c), "bid": p(l), "ask": p(h), "quantity": v, "aggressor_side": "BUY" if av and not bv else "SELL" if bv and not av else "UNKNOWN"}


def nt_row(x, f):
    """Heure du fichier laissée sans fuseau : celui choisi à l'import s'applique ensuite."""
    try:
        d = datetime.strptime(x[0][:15], "%Y%m%d %H%M%S") + timedelta(microseconds=int(x[0][16:22] or 0))
    except (ValueError, IndexError):
        d = x[0]
    if f.kind == "bars":
        return dict(zip(f.cols, [d - timedelta(minutes=1) if isinstance(d, datetime) else d, *x[1:]]))
    if f.id == "nt-ticks":
        return dict(zip(f.cols, [d, *x[1:]]))
    r = dict(zip(f.cols, [d, *x[1:]]))
    try:
        p, b, a = (float(y.replace(",", ".")) for y in x[1:4])
        r["aggressor_side"] = "BUY" if p >= a > 0 else "SELL" if 0 < p <= b else "UNKNOWN"
    except (ValueError, IndexError):
        r["aggressor_side"] = "UNKNOWN"
    return r


AB = {"A": "SELL", "B": "BUY", "N": "UNKNOWN"}


def table_row(r, f):
    r = {(k or "").strip(): v for k, v in r.items()}
    if f.id == "ts-event":
        k = {c.lower(): c for c in r}
        r[k["side"]] = AB.get((r[k["side"]] or "").strip(), r[k["side"]])
        if re.fullmatch(r"\d{10,}", r[k["price"]] or ""):            # prix en milliardièmes, sans point décimal
            r[k["price"]] = int(r[k["price"]]) / 1e9
    elif f.id == "sierra-texte":
        d = re.split(r"[/-]", (r["Date"] or "").strip())
        r["start_utc"] = f"{d[0]:0>4}-{d[1]:0>2}-{d[2]:0>2} {(r['Time'] or '').strip()}" if len(d) == 3 else r["Date"]
    return r


def suggested(f: Format, path: Path) -> dict:
    """Association des colonnes d'un format reconnu ; « =MESH26 » fixe une valeur absente du fichier."""
    con = contract_of(path)
    fixe = f"={con}" if con else None
    low = {c.strip().lower(): c.strip() for c in f.cols}
    if f.id == "ts-event":
        return {"event_time_utc": low["ts_event"], "received_at_utc": low.get("ts_recv"), "instrument_id": low.get("symbol") or fixe, "price": low["price"], "quantity": low["size"], "aggressor_side": low["side"]}
    if f.id == "sierra-texte":
        return {"start_utc": "start_utc", "instrument_id": fixe, "open": low["open"], "high": low["high"], "low": low["low"], "close": low["last"], "volume": low["volume"]}
    if f.id == "bougies-sans-contrat":
        return {"start_utc": low["time"], "instrument_id": fixe, **{k: low[k] for k in ("open", "high", "low", "close")}, "volume": low.get("volume")}
    return {{"bid": "best_bid", "ask": "best_ask"}.get(k, k): k for k in f.cols} | {"instrument_id": fixe}
