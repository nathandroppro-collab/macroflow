"""Séries économiques : identifiants vérifiés, décodage BLS et Trésor, transformations nommées."""
from __future__ import annotations
import json, re
from defusedxml import ElementTree as ET
from ..timeutil import number
from ..macro_releases.errors import SourceError, QuotaExceeded

# id, libellé, thème, unité, fréquence, transformation brute, série corrigée des variations saisonnières
SERIES = {
    "CUSR0000SA0": ("CPI, indice global CVS", "inflation", "indice 1982-84=100", "mensuel", True), "CUSR0000SA0L1E": ("CPI sous-jacent, indice CVS", "inflation", "indice 1982-84=100", "mensuel", True),
    "CUUR0000SA0": ("CPI, indice global non CVS", "inflation", "indice 1982-84=100", "mensuel", False), "CUUR0000SA0L1E": ("CPI sous-jacent, indice non CVS", "inflation", "indice 1982-84=100", "mensuel", False),
    "WPSFD4": ("PPI demande finale, indice CVS", "inflation", "indice nov. 2009=100", "mensuel", True),
    "CES0000000001": ("Emploi non agricole, niveau", "emploi", "milliers d'emplois", "mensuel", True), "LNS14000000": ("Taux de chômage", "emploi", "%", "mensuel", True),
    "CES0500000003": ("Salaire horaire moyen", "emploi", "USD", "mensuel", True), "JTS000000000000000JOL": ("Offres d'emploi JOLTS", "emploi", "milliers", "mensuel", True)}
TREASURY = {"UST2Y": ("Rendement US 2 ans", "taux nominaux", "BC_2YEAR", "nominal"), "UST10Y": ("Rendement US 10 ans", "taux nominaux", "BC_10YEAR", "nominal"), "UST30Y": ("Rendement US 30 ans", "taux nominaux", "BC_30YEAR", "nominal"),
            "TIPS10Y": ("Rendement réel US 10 ans", "taux réels", "TC_10YEAR", "real")}


# Fed de New York : une même réponse donne, jour par jour, le taux effectif et la fourchette cible en vigueur.
NYFED = {"NYF_TARGET_LOW": ("Fourchette cible des Fed Funds, borne basse", "targetRateFrom"), "NYF_TARGET_HIGH": ("Fourchette cible des Fed Funds, borne haute", "targetRateTo"), "NYF_EFFR": ("Taux effectif des Fed Funds", "percentRate")}
ECB = {"ECB_DFR": "BCE, taux de la facilité de dépôt"}
# Census, estimation avancée des ventes au détail : (libellé, catégorie du fichier, corrigé des variations saisonnières).
CENSUS = {"CEN_RS": ("Ventes au détail et restauration CVS", "44X72", True), "CEN_RSXA": ("Ventes au détail hors automobile CVS", "44Y72", True), "CEN_RSXAG": ("Ventes au détail hors automobile et carburants CVS", "44W72", True), "CEN_RSN": ("Ventes au détail et restauration, non CVS", "44X72", False)}


def decode_nyfed(raw: bytes | str) -> dict[str, list[dict]]:
    """Une borne absente reste absente ; une fourchette inversée fait refuser la réponse entière."""
    out = {k: [] for k in NYFED}
    for x in json.loads(raw)["refRates"]:
        d, lo, hi = x.get("effectiveDate") or "", x.get("targetRateFrom"), x.get("targetRateTo")
        if x.get("type") != "EFFR" or not re.fullmatch(r"\d{4}-\d\d-\d\d", d):
            continue
        if lo is not None and hi is not None and not 0 <= hi - lo <= 1:
            raise SourceError(f"Fed de New York : fourchette incohérente le {d}")
        for k, (_, f) in NYFED.items():
            if isinstance(x.get(f), (int, float)):
                out[k].append({"period": d, "value": float(x[f])})
    return {k: sorted(v, key=lambda r: r["period"]) for k, v in out.items()}


def decode_census(raw: bytes) -> dict[str, list[dict]]:
    """Fichier MARTS du Census (ZIP) : tables d'index puis valeurs. La variation mensuelle recalculée doit retrouver celle que le Census publie dans le même fichier."""
    import csv, io, zipfile
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            i = next((i for i in z.infolist() if i.filename.lower().endswith("-mf.csv")), None)
            if i is None or i.file_size > 60 << 20:
                raise SourceError("Census : fichier inattendu dans l'archive")
            text = z.read(i).decode("utf-8", "replace")
    except zipfile.BadZipFile:
        raise SourceError("Census : archive illisible") from None
    T, name, want = {}, None, ("CATEGORIES", "DATA TYPES", "TIME PERIODS", "DATA")
    for r in csv.reader(io.StringIO(text)):
        if len(r) == 1:
            name = r[0].strip()
        elif r and name in want:
            T.setdefault(name, []).append([c.strip() for c in r])
    if any(len(T.get(k, [])) < 2 for k in want):
        raise SourceError("Census : structure du fichier modifiée, rien n'est importé")
    ix = lambda k, col: {r[0]: r[col] for r in T[k][1:]}
    cat, typ, per = ix("CATEGORIES", 1), ix("DATA TYPES", 1), {k: _month(v) for k, v in ix("TIME PERIODS", 1).items()}
    h = {c: n for n, c in enumerate(T["DATA"][0])}; lv: dict = {}; pc: dict = {}
    for r in T["DATA"][1:]:
        if r[h["et_idx"]] != "0" or r[h["geo_idx"]] != "1" or not re.fullmatch(r"-?\d+(\.\d+)?", r[h["val"]]):          # NA et Z : absent ou arrondi à zéro, jamais remplacé
            continue
        d = {"SM": lv, "MPCSM": pc}.get(typ.get(r[h["dt_idx"]]))
        if d is not None:
            d.setdefault((cat.get(r[h["cat_idx"]]), r[h["is_adj"]] == "1"), {})[per[r[h["per_idx"]]]] = float(r[h["val"]])
    out = {}
    for sid, (_, c, sa) in CENSUS.items():
        v, p = lv.get((c, sa), {}), sorted(lv.get((c, sa), {})); q = pc.get((c, sa), {})
        if any(abs(100 * (v[b] / v[a] - 1) - q[b]) > .11 for a, b in list(zip(p, p[1:]))[-24:] if b in q):
            raise SourceError("Census : variations incohérentes avec les niveaux, rien n'est importé")
        out[sid] = [{"period": x, "value": v[x]} for x in p]
    return out


def _month(s: str) -> str:
    """« Nov-2026 » -> « 2026-11 »."""
    m = re.fullmatch(r"([A-Za-z]{3})-(\d{4})", s)
    if not m or m[1].upper() not in MONTHS:
        raise SourceError(f"Census : période « {s} » illisible")
    return f"{m[2]}-{MONTHS[m[1].upper()]:02d}"


def decode_ecb(raw: bytes) -> list[dict]:
    """Portail de données de la BCE, réponse CSV : une ligne par jour."""
    import csv, io
    return sorted(({"period": r["TIME_PERIOD"], "value": float(r["OBS_VALUE"])} for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))) if r.get("OBS_VALUE")), key=lambda r: r["period"])


def decode_bls(raw: bytes | str) -> dict[str, list[dict]]:
    d = json.loads(raw)
    if d.get("status") != "REQUEST_SUCCEEDED":
        msg = " ".join(d.get("message") or []) or "réponse BLS refusée"
        if "threshold" in msg.lower() or "daily" in msg.lower():
            raise QuotaExceeded("Quota quotidien du BLS atteint")
        raise SourceError("BLS : " + msg[:200])
    out = {}
    for s in d["Results"]["series"]:
        rows = []
        for x in s["data"]:
            m = re.fullmatch(r"M(0[1-9]|1[0-2])", x["period"])
            if not m:
                continue                                 # M13 = moyenne annuelle
            try:
                v = float(x["value"].replace(",", ""))
            except ValueError:
                continue                                 # « - » : observation absente, jamais remplacée
            rows.append({"period": f"{x['year']}-{m.group(1)}", "value": v, "preliminary": any((f or {}).get("code") == "P" for f in x.get("footnotes", []))})
        out[s["seriesID"]] = sorted(rows, key=lambda r: r["period"])
    return out


def decode_treasury(raw: bytes) -> list[dict]:
    root = ET.fromstring(raw.strip() if isinstance(raw, bytes) else raw)
    D = "{http://schemas.microsoft.com/ado/2007/08/dataservices}"
    out = []
    for p in root.iter("{http://schemas.microsoft.com/ado/2007/08/dataservices/metadata}properties"):
        d = p.findtext(D + "NEW_DATE")
        if d:
            out.append({"date": d[:10], **{c.tag[len(D):]: float(c.text) for c in p if c.tag.startswith(D + ("BC_")) or c.tag.startswith(D + "TC_") if c.text}})
    return sorted(out, key=lambda r: r["date"])


def applicable(rows: list[dict], unit: str, how: str) -> tuple[str, bool]:
    """(transformation réellement appliquée, résultat en points). Un taux varie en points ; un trimestre n'a pas de variation mensuelle."""
    P = [r["period"] for r in rows[-2:]]
    k = [int(p[:4]) * 12 + int(p[5:7]) for p in P if len(p) == 7]
    step = k[1] - k[0] if len(k) == 2 else 0
    rate = unit.startswith("%")
    if how == "niveau" or step not in (1, 3) or step == 3 and (rate or how != "annuel"):
        return "niveau", False
    return how, rate and how in ("mensuel", "annuel")


def transform(rows: list[dict], how: str, points: bool = False) -> list[dict]:
    """Un indice de niveau n'est jamais présenté comme un taux : la variation est calculée et nommée."""
    ix = {r["period"]: r["value"] for r in rows}

    def back(p, n):
        y, m = map(int, p.split("-"))
        k = y * 12 + m - 1 - n
        return f"{k // 12}-{k % 12 + 1:02d}"
    if how == "niveau":
        return rows
    n = 12 if how == "annuel" else 1
    out = []
    for r in rows:
        p = ix.get(back(r["period"], n))
        if p:
            out.append({"period": r["period"], "value": round(r["value"] - p, 4) if how == "variation" or points else round(100 * (r["value"] / p - 1), 3)})
    return out


def curve_metrics(store) -> dict:
    """Écart 10-2 ans en points de base et compensation d'inflation approchée, à dates communes seulement."""
    g = lambda k: {r["period"]: r["value"] for r in store.series_get(k)}
    a, b, r = g("UST10Y"), g("UST2Y"), g("TIPS10Y")
    return {"spread_10_2_bp": [{"period": d, "value": round(100 * (a[d] - b[d]), 1)} for d in sorted(a.keys() & b.keys())], "breakeven_10": [{"period": d, "value": round(a[d] - r[d], 2)} for d in sorted(a.keys() & r.keys())]}


# --- Import local ------------------------------------------------------------------------------
MONTHS = {m: i for i, m in enumerate(("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"), 1)}
THEMES = ("inflation", "emploi", "activité", "Fed", "taux nominaux", "taux réels", "dollar", "autres banques centrales", "import")


def _period(s: str) -> str:
    """AAAA-MM-JJ, AAAA-MM, AAAAMnn ou AAAAQn -> période normalisée."""
    s = str(s).strip().upper()
    if m := re.fullmatch(r"(\d{4})-(\d{2})(-\d{2})?", s):
        if not 1 <= int(m[2]) <= 12:
            raise ValueError(f"période « {s} » illisible")
        return s
    if m := re.fullmatch(r"(\d{4})[- ]?M(\d{1,2})", s):
        return f"{m[1]}-{int(m[2]):02d}"
    if m := re.fullmatch(r"(\d{4})[- ]?[QT]([1-4])", s):
        return f"{m[1]}-{int(m[2]) * 3 - 2:02d}"           # trimestre daté de son premier mois
    raise ValueError(f"période « {s} » illisible (AAAA-MM, AAAA-MM-JJ, AAAAMnn ou AAAAQn)")


def parse_series_csv(rows) -> tuple[dict, list]:
    """Modèle simple : series_id, label, theme, unit, period, value, source. Renvoie (séries, erreurs par ligne)."""
    out, err = {}, []
    for n, r in enumerate(rows, 2):
        try:
            sid = re.sub(r"[^A-Za-z0-9_\-]", "", str(r.get("series_id") or ""))[:40]
            if not sid:
                raise ValueError("series_id manquant")
            if not (r.get("unit") or "").strip():
                raise ValueError("unité manquante : un niveau ne doit pas être pris pour un taux")
            v = number(r["value"], "value")
            th = (r.get("theme") or "import").strip().lower()
            s = out.setdefault("IMP_" + sid, {"label": (r.get("label") or sid).strip()[:120], "theme": th if th in THEMES else "import", "unit": r["unit"].strip()[:40], "source": (r.get("source") or "Import local").strip()[:200], "rows": []})
            s["rows"].append({"period": _period(r["period"]), "value": v})
        except (KeyError, ValueError, TypeError) as e:
            err.append({"line": n, "message": f"colonne absente : {e}" if isinstance(e, KeyError) else str(e)})
    return out, err


# Fichiers « une date, puis une colonne par série », tels que FRED les donne à télécharger à la main.
DATES = ("observation_date", "date", "period", "periode", "période")
COLONNES = {"ICSA": ("Demandes initiales d'allocations chômage CVS", "emploi", "demandes par semaine"), "CCSA": ("Demandes continues d'allocations chômage CVS", "emploi", "allocataires")}


def parse_columns(cols: list[str], rows) -> dict:
    """{title, unit, lines} : chaque colonne est une série. Une case vide ou un point signifie « absent » et n'est jamais remplacé."""
    D = {c: [] for c in cols[1:] if c and c.strip()}
    for n, r in enumerate(rows, 2):
        try:
            p = _period(r[cols[0]])
            for c, L in D.items():
                if str(r.get(c) or "").strip() not in ("", ".", "NA", "N/A"):
                    L.append({"period": p, "value": number(r[c], c)})
        except (ValueError, KeyError, TypeError) as e:
            raise ValueError(f"ligne {n} : {e}") from None
    lines = []
    for i, (c, L) in enumerate(D.items(), 1):
        k = COLONNES.get(c.strip())
        if L:
            lines.append({"line": i, "id": c.strip() if k else "IMP_" + re.sub(r"[^A-Za-z0-9_\-]", "", c)[:40], "label": k[0] if k else c.strip()[:120], "theme": k[1] if k else "import", "unit": k[2] if k else "unité non indiquée", "rows": sorted(L, key=lambda x: x["period"])})
    if not lines:
        raise ValueError("aucune valeur lue dans ce fichier")
    return {"title": "Séries en colonnes", "unit": "", "lines": lines}


# Séries du BEA reconnues dans leurs fichiers complets et dans leurs tableaux interactifs : (libellé, thème, unité, rythme).
BEA = {"DPCERG": ("PCE, indice des prix CVS", "inflation", "indice 2017=100", "mensuel"), "DPCCRG": ("PCE sous-jacent, indice des prix CVS", "inflation", "indice 2017=100", "mensuel"),
       "A191RL": ("PIB réel, variation trimestrielle annualisée", "activité", "% en rythme annuel", "trimestriel"), "DPCERL": ("Consommation réelle, variation trimestrielle annualisée", "activité", "% en rythme annuel", "trimestriel"),
       "DPCERC": ("Consommation des ménages, valeur CVS", "activité", "millions USD, rythme annuel", "mensuel"), "A191RX": ("PIB réel, niveau CVS", "activité", "millions USD chaînés 2017, rythme annuel", "trimestriel")}
# Mêmes séries dans les tableaux interactifs, reconnues par le numéro du tableau, le libellé officiel et l'unité.
BEA_TABLES = {("2.8.4", "Personal consumption expenditures (PCE)", "indice 2017=100"): "DPCERG", ("2.8.4", "PCE excluding food and energy", "indice 2017=100"): "DPCCRG",
              ("1.1.1", "Gross domestic product", "%"): "A191RL", ("1.1.1", "Personal consumption expenditures", "%"): "DPCERL"}


def _bea_unit(s: str) -> tuple[str, str]:
    """« [Index numbers, 2017=100; seasonally adjusted] » -> (unité, précision)."""
    m = re.search(r"\[([^\]]+)\](.*)", s)
    if not m:
        return "", ""
    raw, _, tail = m[1].partition(";")
    raw, tail = raw.strip(), (tail + m[2]).lower()
    u = "%" if raw == "Percent" else raw.replace("Index numbers, ", "indice ").replace("Billions of chained (", "milliards USD chaînés (").replace(") dollars", ")").replace("Billions of dollars", "milliards USD").replace("Millions of dollars", "millions USD")
    return u, "rythme annuel, CVS" if "annual rates" in tail else "CVS" if "seasonally adjusted" in tail and "not seasonally" not in tail else ""


def parse_bea(text: str) -> dict:
    """Tableau CSV des pages interactives du BEA : titre, unité, colonnes de périodes, une ligne par agrégat. Vérifié sur les tableaux 1.1.1 et 2.8.4 réels."""
    import csv, io
    L = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    h = next((i for i, r in enumerate(L) if r and r[0].strip().lower() == "line"), None)
    if h is None:
        raise ValueError("tableau BEA non reconnu : ligne d'en-tête « Line » absente")
    title = next((r[0].strip() for r in L[:h] if r and r[0].strip()), "Tableau BEA")
    unit, note = next((x for r in L[:h] for x in [_bea_unit(",".join(r))] if x[0]), ("unité du tableau", ""))
    head, sub = L[h][2:], []
    body = h + 1
    if body < len(L) and L[body] and L[body][0].strip().lower() in ("", "line") and any(c.strip().upper()[:3] in MONTHS or re.fullmatch(r"Q[1-4]", c.strip().upper()) for c in L[body][2:]):
        sub, body = L[body][2:], body + 1
    per = []
    for i, y in enumerate(head):
        y, s = y.strip(), (sub[i].strip().upper() if i < len(sub) else "")
        try:
            per.append(_period(f"{y}M{MONTHS[s[:3]]}" if s[:3] in MONTHS else f"{y}{s}" if s else y if not re.fullmatch(r"\d{4}", y) else f"{y}-12"))
        except ValueError:
            per.append(None)
    known = [p for p in per if p]
    if not known or len(set(known)) != len(known):                # mieux vaut refuser que mal dater
        raise ValueError("périodes du tableau non reconnues : en-tête des mois ou des trimestres illisible")
    out, tab = [], (re.match(r"Table (\d+(?:\.\d+)+)", title) or [None, ""])[1]
    for r in L[body:]:
        if len(r) < 3 or not r[0].strip().isdigit():
            continue
        vals = []
        for p, v in zip(per, r[2:]):
            try:
                if p:
                    vals.append({"period": p, "value": float(v.replace(",", ""))})
            except ValueError:
                pass                                          # « --- » : valeur non publiée, jamais remplacée
        if vals:
            lab = re.sub(r"(?<=[A-Za-z)])\d{1,2}$", "", re.sub(r"\s+", " ", r[1]).strip())      # appel de note collé au libellé
            c = BEA_TABLES.get((tab, lab, unit))
            out.append({"line": int(r[0]), "label": lab, "rows": vals, **({"id": "BEA_" + c, "label": BEA[c][0], "theme": BEA[c][1], "unit": BEA[c][2]} if c else {})})
    if not out:
        raise ValueError("aucune valeur lisible dans ce tableau")
    return {"title": title, "unit": f"{unit} ({note})" if note else unit, "lines": out}


FLAT = b"%SeriesCode,Period,Value"


def parse_bea_flat(path, years: int = 10) -> dict:
    """Fichiers complets du BEA (« Flat Files », NipaDataM.txt et NipaDataQ.txt) : seules les séries connues sont retenues."""
    b = open(path, "rb").read(200 << 20)
    if not b.startswith(FLAT):
        raise ValueError("fichier du BEA non reconnu : attendu NipaDataM.txt ou NipaDataQ.txt")
    m = re.search(rb",\d{4}([MQ])\d{1,2},", b[:4000])
    file = {b"M": "mensuel", b"Q": "trimestriel"}.get(m[1] if m else b"")
    if file is None:
        raise ValueError("fichier annuel du BEA : choisissez le fichier mensuel (PCE) ou trimestriel (PIB)")
    R: dict = {}
    for c, p, v in re.findall(rb'^(' + b"|".join(k.encode() for k in BEA) + rb'),(\d{4}[MQ]\d{1,2}),"?(-?[\d,]+(?:\.\d+)?)"?\r?$', b, re.M):
        R.setdefault(c.decode(), []).append({"period": _period(p.decode()), "value": float(v.replace(b",", b""))})
    out = []
    for c, (lab, theme, unit, freq) in BEA.items():
        rows = sorted(R.get(c, []), key=lambda r: r["period"])
        if not rows or freq != file:                              # une moyenne trimestrielle ne remplace jamais une valeur mensuelle
            continue
        base = [r["value"] for r in rows if r["period"].startswith("2017")]
        if "2017=100" in unit and (len(base) != 12 or abs(sum(base) / 12 - 100) > .05):
            continue                                              # base changée par le BEA : ne jamais raccorder deux bases
        first = int(rows[-1]["period"][:4]) - years
        out.append({"id": "BEA_" + c, "label": lab, "theme": theme, "unit": unit, "rows": [r for r in rows if int(r["period"][:4]) > first]})
    if not out:
        raise ValueError("aucune série connue de MACROFLOW dans ce fichier")
    return {"title": "fichier complet des comptes nationaux", "unit": "données mensuelles, dix dernières années" if file == "mensuel" else "données trimestrielles, dix dernières années", "lines": [{"line": n, **x} for n, x in enumerate(out, 1)]}


# Fichiers XML (ZIP) que la Réserve fédérale propose en téléchargement manuel sur les pages H.15, G.17 et H.10.
# Série du fichier : (libellé, thème, unité, fréquence, corrigée des variations saisonnières, page).
FED = {
    "RIFSPFF_N.B": ("Taux effectif des Fed Funds", "Fed", "%", "quotidien", None, "h15"), "RIFSRP_F02_N.B": ("Taux d'escompte, crédit primaire", "Fed", "%", "quotidien", None, "h15"),
    "IP.B50001.S": ("Production industrielle, indice total CVS", "activité", "indice 2022=100", "mensuel", True, "g17"), "IP.GMF.S": ("Production manufacturière, indice CVS", "activité", "indice 2022=100", "mensuel", True, "g17"),
    "CAPUTL.B50001.S": ("Taux d'utilisation des capacités CVS", "activité", "%", "mensuel", True, "g17"),
    "JRXWTFB_N.B": ("Dollar, indice large nominal", "dollar", "indice janv. 2006=100", "quotidien", None, "h10"), "JRXWTFN_N.B": ("Dollar, indice des économies avancées", "dollar", "indice janv. 2006=100", "quotidien", None, "h10")}


def parse_fed(path, years: int = 10) -> dict:
    """Lit le ZIP officiel sans analyseur XML général : aucune entité n'est développée, la taille décompressée est bornée."""
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            m = [i for i in z.infolist() if re.fullmatch(r"[HG]\d+_data\.xml", i.filename)]
            if len(m) != 1 or m[0].file_size > 400 << 20:
                raise ValueError("fichier ZIP non reconnu : attendu FRB_h15_xml.zip, FRB_g17_xml.zip ou FRB_h10_xml.zip")
            b = z.read(m[0])
    except zipfile.BadZipFile:
        raise ValueError("fichier ZIP illisible")
    name, made = re.search(rb"<message:Name>([^<]{1,120})", b), re.search(rb"<message:Prepared>(\d{4}-\d\d-\d\d)", b)
    if not name or not made:
        raise ValueError("en-tête de la Réserve fédérale absent de ce fichier")
    first, out = int(made[1][:4]) - years, []
    for sid, (lab, theme, unit, freq, sa, page) in FED.items():
        m = re.search(rb'<kf:Series [^>]*SERIES_NAME="' + re.escape(sid.encode()) + rb'"[^>]*>(.*?)</kf:Series>', b, re.S)
        if not m:
            continue
        rows = []
        for x in re.findall(rb"<frb:Obs ([^>]*)/>", m[1]):
            o = {k.decode(): v.decode() for k, v in re.findall(rb'(\w+)="([^"]*)"', x)}
            if o.get("OBS_STATUS") == "A" and int(o["TIME_PERIOD"][:4]) > first:                     # ND = valeur absente, jamais remplacée
                rows.append({"period": o["TIME_PERIOD"][:7] if freq == "mensuel" else o["TIME_PERIOD"], "value": float(o["OBS_VALUE"])})
        if rows:
            out.append({"id": "FED_" + sid, "label": lab, "theme": theme, "unit": unit, "rows": rows})
    if not out:
        raise ValueError("aucune série connue de MACROFLOW dans ce fichier")
    return {"title": name[1].decode("utf-8", "replace"), "unit": f"préparé le {made[1].decode()}", "lines": [{"line": n, **x} for n, x in enumerate(out, 1)]}
