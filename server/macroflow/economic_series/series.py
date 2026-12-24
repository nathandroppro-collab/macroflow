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


def transform(rows: list[dict], how: str) -> list[dict]:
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
            out.append({"period": r["period"], "value": round(r["value"] - p, 4) if how == "variation" else round(100 * (r["value"] / p - 1), 3)})
    return out


def curve_metrics(store) -> dict:
    """Écart 10-2 ans en points de base et compensation d'inflation approchée, à dates communes seulement."""
    g = lambda k: {r["period"]: r["value"] for r in store.series_get(k)}
    a, b, r = g("UST10Y"), g("UST2Y"), g("TIPS10Y")
    return {"spread_10_2_bp": [{"period": d, "value": round(100 * (a[d] - b[d]), 1)} for d in sorted(a.keys() & b.keys())], "breakeven_10": [{"period": d, "value": round(a[d] - r[d], 2)} for d in sorted(a.keys() & r.keys())]}


# --- Import local ------------------------------------------------------------------------------
MONTHS = {m: i for i, m in enumerate(("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"), 1)}
THEMES = ("inflation", "emploi", "activité", "Fed", "taux nominaux", "taux réels", "dollar", "import")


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


def parse_bea(text: str) -> dict:
    """Tableau CSV téléchargé depuis les tables interactives du BEA : titre, unité, colonnes de périodes, une ligne par agrégat."""
    import csv, io
    L = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    h = next((i for i, r in enumerate(L) if r and r[0].strip().lower() == "line"), None)
    if h is None:
        raise ValueError("tableau BEA non reconnu : ligne d'en-tête « Line » absente")
    title = next((r[0].strip() for r in L[:h] if r and r[0].strip()), "Tableau BEA")
    unit = next((m[1] for r in L[:h] for m in [re.search(r"\[([^\]]+)\]", ",".join(r))] if m), "unité du tableau")
    head, sub = L[h][2:], []
    body = h + 1
    if body < len(L) and L[body] and not L[body][0].strip() and any(c.strip().upper()[:3] in MONTHS or re.fullmatch(r"Q[1-4]", c.strip().upper()) for c in L[body][2:]):
        sub, body = L[body][2:], body + 1
    per = []
    for i, y in enumerate(head):
        y, s = y.strip(), (sub[i].strip().upper() if i < len(sub) else "")
        try:
            per.append(_period(f"{y}M{MONTHS[s[:3]]}" if s[:3] in MONTHS else f"{y}{s}" if s else y if not re.fullmatch(r"\d{4}", y) else f"{y}-12"))
        except ValueError:
            per.append(None)
    out = []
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
            out.append({"line": int(r[0]), "label": re.sub(r"\s+", " ", r[1]).strip(), "rows": vals})
    if not out:
        raise ValueError("aucune valeur lisible dans ce tableau")
    return {"title": title, "unit": unit, "lines": out}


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
