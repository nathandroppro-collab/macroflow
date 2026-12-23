"""Sources publiques gratuites, sans clé : BLS (API v1, RSS, ICS), Réserve fédérale (RSS), Trésor (XML), BEA (lien, import).

Toujours hors de la boucle de décision. Liste blanche de domaines, quota local, cache conditionnel,
attente progressive, arrêt net sur 429 ou changement de conditions. Jamais de repli payant.
"""
from __future__ import annotations
import json, re, time
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlparse
from defusedxml import ElementTree as ET
from ..timeutil import to_us, from_us, iso, NY, SEC

ALLOWED = {"api.bls.gov", "www.bls.gov", "www.federalreserve.gov", "home.treasury.gov"}
VERIFIED = "2026-12-23"

# id, libellé, thème, unité, fréquence, transformation brute, série corrigée des variations saisonnières
SERIES = {
    "CUSR0000SA0": ("CPI, indice global CVS", "inflation", "indice 1982-84=100", "mensuel", True), "CUSR0000SA0L1E": ("CPI sous-jacent, indice CVS", "inflation", "indice 1982-84=100", "mensuel", True),
    "CUUR0000SA0": ("CPI, indice global non CVS", "inflation", "indice 1982-84=100", "mensuel", False), "CUUR0000SA0L1E": ("CPI sous-jacent, indice non CVS", "inflation", "indice 1982-84=100", "mensuel", False),
    "WPSFD4": ("PPI demande finale, indice CVS", "inflation", "indice nov. 2009=100", "mensuel", True),
    "CES0000000001": ("Emploi non agricole, niveau", "emploi", "milliers d'emplois", "mensuel", True), "LNS14000000": ("Taux de chômage", "emploi", "%", "mensuel", True),
    "CES0500000003": ("Salaire horaire moyen", "emploi", "USD", "mensuel", True), "JTS000000000000000JOL": ("Offres d'emploi JOLTS", "emploi", "milliers", "mensuel", True)}
TREASURY = {"UST2Y": ("Rendement US 2 ans", "taux nominaux", "BC_2YEAR", "nominal"), "UST10Y": ("Rendement US 10 ans", "taux nominaux", "BC_10YEAR", "nominal"), "UST30Y": ("Rendement US 30 ans", "taux nominaux", "BC_30YEAR", "nominal"),
            "TIPS10Y": ("Rendement réel US 10 ans", "taux réels", "TC_10YEAR", "real")}
UNAVAILABLE = [("PCE et Core PCE", "inflation", "Import des tableaux gratuits du BEA", "https://www.bea.gov/data/personal-consumption-expenditures-price-index"), ("PIB réel annualisé", "activité", "Import des tableaux gratuits du BEA", "https://www.bea.gov/data/gdp/gross-domestic-product"),
               ("Ventes au détail", "activité", "Import d'un fichier autorisé", "https://www.census.gov/retail/index.html"), ("Production industrielle", "activité", "Import d'un fichier autorisé", "https://www.federalreserve.gov/releases/g17/"),
               ("Demandes d'allocations chômage", "emploi", "Import d'un fichier autorisé", "https://www.dol.gov/ui/data.pdf"), ("ISM et PMI", "activité", "Données sous licence : aucun accès gratuit automatisé", ""), ("Consensus des analystes", "calendrier", "Aucune source gratuite vérifiée ; saisie « estimation personnelle » possible", "")]

REGISTRY = [
    dict(id="bls_api", name="BLS · API publique v1", url="https://api.bls.gov/publicAPI/v1/timeseries/data/", mode="JSON sans inscription", cost=0, limit="25 requêtes par jour, 25 séries et 10 ans par requête", quota=(20, 86400), min_gap=3600, frequency="mensuelle, à la publication officielle",
         rights="Domaine public américain ; citer le BLS. Calcul, stockage et replay locaux.", docs="https://www.bls.gov/developers/api_faqs.htm", kind="PUBLICATION OFFICIELLE"),
    dict(id="bls_rss", name="BLS · flux RSS des publications", url="https://www.bls.gov/feed/bls_latest.rss", mode="RSS", cost=0, limit="aucune limite chiffrée ; une requête par quart d'heure ici", quota=(48, 86400), min_gap=900, frequency="à la publication", rights="Domaine public américain ; citer le BLS.", docs="https://www.bls.gov/feed/", kind="PUBLICATION OFFICIELLE"),
    dict(id="bls_ics", name="BLS · calendrier des publications (ICS)", url="https://www.bls.gov/schedule/news_release/bls.ics", mode="ICS", cost=0, limit="une requête par 12 heures ici", quota=(4, 86400), min_gap=43200, frequency="annuelle, avec révisions", rights="Domaine public américain ; citer le BLS.", docs="https://www.bls.gov/schedule/news_release/", kind="PUBLICATION OFFICIELLE"),
    dict(id="fed_monetary", name="Réserve fédérale · politique monétaire", url="https://www.federalreserve.gov/feeds/press_monetary.xml", mode="RSS", cost=0, limit="aucune limite chiffrée ; une requête par 5 minutes ici", quota=(200, 86400), min_gap=300, frequency="à la publication", rights="Informations publiques ; citer la source.", docs="https://www.federalreserve.gov/feeds/feeds.htm", kind="PUBLICATION OFFICIELLE"),
    dict(id="fed_speeches", name="Réserve fédérale · discours", url="https://www.federalreserve.gov/feeds/speeches.xml", mode="RSS", cost=0, limit="une requête par quart d'heure ici", quota=(96, 86400), min_gap=900, frequency="à la publication", rights="Informations publiques ; citer la source.", docs="https://www.federalreserve.gov/feeds/feeds.htm", kind="PUBLICATION OFFICIELLE"),
    dict(id="ust_nominal", name="Trésor US · courbe nominale", url="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value={year}", mode="XML", cost=0, limit="une requête par heure et par année ici", quota=(40, 86400), min_gap=3600, frequency="quotidienne, après la clôture", rights="Domaine public américain.", docs="https://home.treasury.gov/treasury-daily-interest-rate-xml-feed", kind="QUOTIDIEN"),
    dict(id="ust_real", name="Trésor US · courbe réelle", url="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_real_yield_curve&field_tdr_date_value={year}", mode="XML", cost=0, limit="une requête par heure et par année ici", quota=(40, 86400), min_gap=3600, frequency="quotidienne, après la clôture", rights="Domaine public américain.", docs="https://home.treasury.gov/treasury-daily-interest-rate-xml-feed", kind="QUOTIDIEN"),
]
LINKS = [("Calendrier BLS", "https://www.bls.gov/schedule/news_release/"), ("Calendrier BEA", "https://www.bea.gov/news/schedule"), ("Calendrier du FOMC", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"),
         ("Cotations différées CME, consultation manuelle", "https://www.cmegroup.com/trading/about-all-delayed-quotes.html"), ("Horaires CME", "https://www.cmegroup.com/trading-hours.html")]
BY_ID = {r["id"]: r for r in REGISTRY}


class SourceError(Exception):
    pass


class QuotaExceeded(SourceError):
    pass


class TermsChanged(SourceError):
    pass


# --- Décodeurs ---------------------------------------------------------------------------------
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


def decode_rss(raw: bytes) -> list[dict]:
    root = ET.fromstring(raw.lstrip(b"\xef\xbb\xbf").strip() if isinstance(raw, bytes) else raw)
    out = []
    for it in root.iter("item"):
        g = lambda k: (it.findtext(k) or "").strip()
        try:
            t = to_us(parsedate_to_datetime(g("pubDate")))
        except Exception:
            t = None
        out.append({"id": g("guid") or g("link"), "title": re.sub(r"\s+", " ", g("title")), "link": g("link"), "published": t, "category": g("category"), "summary": re.sub(r"<[^>]+>|\s+", " ", g("description")).strip()[:400]})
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


def decode_ics(raw: bytes | str) -> list[dict]:
    from zoneinfo import ZoneInfo
    s = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    s = re.sub(r"\r?\n[ \t]", "", s)
    out = []
    for blk in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", s, re.S):
        f = {}
        for ln in blk.strip().splitlines():
            k, _, v = ln.partition(":")
            f[k.split(";")[0].upper()] = (k, v.strip())
        if "DTSTART" not in f:
            continue
        k, v = f["DTSTART"]
        tz = re.search(r"TZID=([^;:]+)", k)
        zone = NY
        if tz:
            try:
                zone = {"US-Eastern": NY, "US/Eastern": NY}.get(tz.group(1)) or ZoneInfo(tz.group(1).strip('"'))
            except Exception:
                zone = NY
        exact = "T" in v
        dt = datetime.strptime(v.rstrip("Z"), "%Y%m%dT%H%M%S" if exact else "%Y%m%d").replace(tzinfo=timezone.utc if v.endswith("Z") else zone)
        un = lambda x: x.replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").replace("\\", "")
        out.append({"uid": f.get("UID", ("", ""))[1] or f"{v}-{f.get('SUMMARY', ('', ''))[1]}", "title": un(f.get("SUMMARY", ("", "Événement"))[1]), "scheduled": to_us(dt), "precision": "minute" if exact else "jour", "status": f.get("STATUS", ("", ""))[1], "link": f.get("URL", ("", ""))[1]})
    return sorted(out, key=lambda e: e["scheduled"])


def classify(title: str) -> tuple[str, str]:
    """(famille, importance) d'après l'intitulé officiel."""
    t = title.lower()
    for pat, fam, kind in ((r"consumer price|\bcpi\b", "CPI", "major"), (r"employment situation|nonfarm", "NFP", "major"), (r"personal income|\bpce\b", "CORE_PCE", "major"), (r"fomc|federal open market", "FOMC", "fomc"),
                           (r"producer price", "PPI", "high"), (r"gross domestic|\bgdp\b", "GDP", "high"), (r"retail sales", "RETAIL", "high"), (r"job openings|jolts", "JOLTS", "high"), (r"jobless claims|unemployment insurance", "CLAIMS", "high")):
        if re.search(pat, t):
            return fam, kind
    return "AUTRE", "low"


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


# --- Collecte ----------------------------------------------------------------------------------
class Fetcher:
    """Transport : liste blanche, quota persistant, requêtes conditionnelles, attente progressive."""

    def __init__(self, cache_dir: Path, transport=None, clock=time.time):
        self.dir = Path(cache_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.clock, self.transport = clock, transport
        self.f = self.dir / "sources.json"
        self.state = json.loads(self.f.read_text("utf-8")) if self.f.exists() else {}
        self.contacted: set[str] = set()

    def st(self, sid):
        return self.state.setdefault(sid, {"calls": [], "etag": {}, "last_ok": None, "last_try": None, "next_ok": 0, "fails": 0, "error": None, "stopped": None})

    def _save(self):
        self.f.write_text(json.dumps(self.state), "utf-8")

    def cached(self, sid, key=""):
        p = self.dir / f"{sid}{'-' + key if key else ''}.raw"
        return p.read_bytes() if p.exists() else None

    def get(self, sid, key="", url=None, force=False) -> tuple[bytes, bool]:
        """(contenu, nouveau). Lève SourceError avec un motif lisible ; le cache daté reste disponible."""
        src, s, now = BY_ID[sid], self.st(sid), self.clock()
        url = url or src["url"].format(year=key)
        host = urlparse(url).hostname
        if host not in ALLOWED or not url.startswith("https://"):
            raise SourceError(f"Domaine non autorisé : {host}")
        if src["cost"] != 0:
            raise TermsChanged("Source non gratuite : refusée")
        if s["stopped"]:
            raise TermsChanged(s["stopped"])
        if now < s["next_ok"]:
            raise QuotaExceeded(f"Prochain essai autorisé le {datetime.fromtimestamp(s['next_ok'], timezone.utc):%d/%m/%Y à %H:%M} UTC")
        n, per = src["quota"]
        s["calls"] = [t for t in s["calls"] if t > now - per]
        if len(s["calls"]) >= n:
            s["next_ok"] = s["calls"][0] + per
            self._save()
            raise QuotaExceeded(f"Quota local de {n} requêtes atteint ; prochain essai le {datetime.fromtimestamp(s['next_ok'], timezone.utc):%d/%m/%Y à %H:%M} UTC")
        h = {"User-Agent": "macroflow-local/2.3", "Accept": "*/*"}
        h.update(s["etag"].get(key, {}))
        s["calls"].append(now)
        s["last_try"] = now
        self.contacted.add(host)
        try:
            code, head, body = self._http(url, h)
        except SourceError:
            raise
        except Exception as e:
            return self._fail(sid, f"réseau indisponible ({type(e).__name__})", now)
        if code == 304:
            s.update(last_ok=now, error=None, fails=0); self._save()
            return self.cached(sid, key), False
        if code == 429:
            try:
                w = float(head.get("retry-after", ""))
            except ValueError:
                w = 3600.0
            s.update(next_ok=now + max(w, 60), error="HTTP 429 : quota de la source atteint"); self._save()
            raise QuotaExceeded(f"HTTP 429 ; prochain essai le {datetime.fromtimestamp(s['next_ok'], timezone.utc):%d/%m/%Y à %H:%M} UTC")
        if code in (401, 402, 403, 451):
            s.update(stopped=f"HTTP {code} : l'accès gratuit sans clé n'est plus accordé. Source arrêtée ; utilisez l'import local.", error=f"HTTP {code}"); self._save()
            raise TermsChanged(s["stopped"])
        if code != 200:
            return self._fail(sid, f"HTTP {code}", now)
        (self.dir / f"{sid}{'-' + key if key else ''}.raw").write_bytes(body)
        c = {}
        if head.get("etag"):
            c["If-None-Match"] = head["etag"]
        if head.get("last-modified"):
            c["If-Modified-Since"] = head["last-modified"]
        s["etag"][key] = c
        s.update(last_ok=now, error=None, fails=0)
        self._save()
        return body, True

    def _fail(self, sid, why, now):
        s = self.st(sid)
        s["fails"] += 1
        s.update(next_ok=now + min(3600 * 6, 30 * 2 ** s["fails"]), error=why)
        self._save()
        raise SourceError(f"{BY_ID[sid]['name']} : {why}")

    def _http(self, url, headers):
        if self.transport:
            return self.transport(url, headers)
        import httpx
        with httpx.Client(timeout=20, follow_redirects=False) as c:
            r = c.get(url, headers=headers)
            return r.status_code, {k.lower(): v for k, v in r.headers.items()}, r.content

    def quota_hit(self, sid, why):
        """Refus de quota signalé dans le corps de la réponse (cas du BLS)."""
        s, now = self.st(sid), self.clock()
        d = datetime.fromtimestamp(now, NY)
        s.update(next_ok=(d.replace(hour=0, minute=5, second=0, microsecond=0) + timedelta(1)).timestamp(), error=why)
        self._save()

    def reset(self, sid):
        """Réactivation manuelle après vérification des conditions par l'utilisateur."""
        s = self.st(sid)
        s.update(stopped=None, next_ok=0, fails=0, error=None)
        self._save()

    def status(self):
        now = self.clock()
        out = []
        for r in REGISTRY:
            s = self.st(r["id"])
            n, per = r["quota"]
            used = len([t for t in s["calls"] if t > now - per])
            old = s["last_ok"] is not None and now - s["last_ok"] > max(86400, r["min_gap"] * 3)
            out.append({**{k: v for k, v in r.items() if k != "quota"}, "verified": VERIFIED, "used": used, "quota": n, "last_ok": s["last_ok"], "last_try": s["last_try"], "next_ok": max(s["next_ok"], (s["last_ok"] or 0) + r["min_gap"]) or None, "error": s["error"],
                        "stopped": s["stopped"], "stale": old, "status": "HORS LIGNE" if s["stopped"] or (s["error"] and not s["last_ok"]) else "NON VÉRIFIÉ" if not s["last_ok"] else r["kind"]})
        return out


def sync(fetcher: Fetcher, store, years=2, only=None) -> list[dict]:
    """Synchronise les sources gratuites une à une ; l'échec de l'une n'arrête pas les autres."""
    rep = []
    now = time.time()

    def step(sid, fn):
        if only and sid not in only:
            return
        s = fetcher.st(sid)
        if s["last_ok"] and now - s["last_ok"] < BY_ID[sid]["min_gap"]:
            rep.append({"id": sid, "ok": True, "message": "à jour, rythme autorisé respecté"}); return
        try:
            rep.append({"id": sid, "ok": True, "message": fn()})
        except SourceError as e:
            rep.append({"id": sid, "ok": False, "message": str(e)})
        except Exception as e:
            rep.append({"id": sid, "ok": False, "message": f"réponse illisible ({type(e).__name__}) : dernières données conservées"})

    def bls():
        n, y = 0, datetime.now(NY).year
        done = fetcher.st("bls_api").setdefault("series_ok", {})
        for k in SERIES:
            if now - done.get(k, 0) < 20 * 3600:          # une synchronisation interrompue reprend où elle s'est arrêtée
                continue
            raw, _ = fetcher.get("bls_api", k, url=BY_ID["bls_api"]["url"] + k)
            try:
                d = decode_bls(raw)
            except QuotaExceeded as e:
                fetcher.quota_hit("bls_api", str(e)); raise
            for sid, rows in d.items():
                if sid != k:
                    raise SourceError(f"série inattendue {sid}")
                n += store.series_put(sid, rows, SERIES[sid][0], "BLS")
            done[k] = now
            fetcher._save()
        return f"{n} valeurs nouvelles ou révisées"

    def ust(kind, sid):
        def go():
            n, y = 0, datetime.now(NY).year
            for yr in range(y - years + 1, y + 1):
                if yr < y and store.series_has(next(k for k, v in TREASURY.items() if v[3] == kind), str(yr)):
                    continue
                raw, _ = fetcher.get(sid, str(yr))
                rows = decode_treasury(raw)
                for k, (lab, _, col, kd) in TREASURY.items():
                    if kd == kind:
                        n += store.series_put(k, [{"period": r["date"], "value": r[col]} for r in rows if col in r], lab, "Trésor US")
            return f"{n} valeurs quotidiennes nouvelles"
        return go

    def rss(sid):
        def go():
            raw, new = fetcher.get(sid)
            return f"{store.news_put(sid, decode_rss(raw))} message(s) nouveau(x)"
        return go

    def ics():
        raw, _ = fetcher.get("bls_ics")
        return f"{store.calendar_put('BLS', decode_ics(raw))} événement(s) ajoutés ou modifiés"
    step("ust_nominal", ust("nominal", "ust_nominal")); step("ust_real", ust("real", "ust_real"))
    step("fed_monetary", rss("fed_monetary")); step("fed_speeches", rss("fed_speeches"))
    step("bls_api", bls); step("bls_ics", ics); step("bls_rss", rss("bls_rss"))
    return rep


def curve_metrics(store) -> dict:
    """Écart 10-2 ans en points de base et compensation d'inflation approchée, à dates communes seulement."""
    g = lambda k: {r["period"]: r["value"] for r in store.series_get(k)}
    a, b, r = g("UST10Y"), g("UST2Y"), g("TIPS10Y")
    return {"spread_10_2_bp": [{"period": d, "value": round(100 * (a[d] - b[d]), 1)} for d in sorted(a.keys() & b.keys())], "breakeven_10": [{"period": d, "value": round(a[d] - r[d], 2)} for d in sorted(a.keys() & r.keys())]}
