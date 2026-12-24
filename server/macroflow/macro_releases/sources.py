"""Sources publiques gratuites, sans clé : BLS (API v1, RSS, ICS), Réserve fédérale (RSS), Fed de New York (JSON), Trésor (XML), Census (ventes au détail), BEA (lien, import).
En option, désactivées au départ : BCE (RSS, CSV), Banque d'Angleterre et Banque du Japon (RSS).

Toujours hors de la boucle de décision. Liste blanche de domaines, quota local, cache conditionnel,
attente progressive, arrêt net sur 429 ou changement de conditions. Jamais de repli payant.
"""
from __future__ import annotations
import json, re, time
from datetime import date, datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlparse
from defusedxml import ElementTree as ET
from ..timeutil import to_us, NY
from ..macro_calendar.ics import decode_ics, classify
from ..economic_series.series import SERIES, TREASURY, NYFED, ECB, CENSUS, decode_bls, decode_treasury, decode_nyfed, decode_ecb, decode_census, transform, curve_metrics
from .errors import SourceError, QuotaExceeded, TermsChanged

ALLOWED = {"api.bls.gov", "www.bls.gov", "www.federalreserve.gov", "home.treasury.gov", "markets.newyorkfed.org", "www.ecb.europa.eu", "data-api.ecb.europa.eu", "www.bankofengland.co.uk", "www.boj.or.jp", "www.census.gov"}
# Dernière lecture des conditions par l'éditeur du logiciel. None : page officielle non relue, à vérifier par l'utilisateur.
BLS_CHECK = dict(verified=None, check="Limites annoncées par le BLS (25 requêtes, 25 séries, 10 ans) retrouvées par recherche le 23/12/2026. Page officielle non relue directement : consultez-la avant un usage régulier.")
BLS_FILE = dict(verified=None, check="Essai réel du 24/12/2026 : le site du BLS a refusé la requête (HTTP 403) et rappelle que les programmes doivent respecter ses règles, dont un moyen de joindre leur propriétaire. Contact facultatif à saisir ci-dessous, ou import du fichier à la main.")
FED_CHECK = dict(verified="2026-12-23", check="Page de la Réserve fédérale relue : contenu du domaine public, citation du Board demandée, logos et sceaux exclus.")
UST_CHECK = dict(verified="2026-12-23", check="Documentation du flux XML du Trésor relue : adresse et paramètres conformes.")
NYF_CHECK = dict(verified="2026-12-24", check="Conditions de la Fed de New York relues : accès automatisé, téléchargement, conservation et usage permis. La mention qu'elle impose est affichée sous la courbe, mot pour mot.")
CEN_CHECK = dict(verified="2026-12-24", check="Pages du Census relues : données ouvertes, librement utilisables et réutilisables ; citation demandée. Fichier proposé en téléchargement direct, sans clé.")
BOJ_CHECK = dict(verified="2026-12-24", check="Page de la Banque du Japon relue : reproduction permise hors usage commercial, en la citant.")
ECB_CHECK = dict(verified="2026-12-24", check="Page de la BCE relue : informations du site utilisables librement si elles restent exactes et si la BCE est citée.")
BOE_CHECK = dict(verified="2026-12-24", check="Page de la Banque d'Angleterre relue : téléchargement et affichage permis pour un usage personnel ou interne, non commercial.")
NYFED_NOTICE = "The Effective Federal Funds Rate and target range data is subject to the Terms of Use posted at newyorkfed.org. The New York Fed is not responsible for publication of the Effective Federal Funds Rate and target range data by MACROFLOW, does not sanction or endorse any particular republication, and has no liability for your use."
FEEDS = {"fed": "Réserve fédérale", "bls": "BLS", "ecb": "BCE", "boe": "Banque d'Angleterre", "boj": "Banque du Japon"}


def feed_name(feed: str) -> str:
    return FEEDS.get(feed.split("_")[0], feed)


# (libellé, thème, moyen gratuit, lien, série qui la rend disponible une fois importée)
UNAVAILABLE = [("PCE et Core PCE", "inflation", "Import gratuit : fichier mensuel complet du BEA, ou son tableau 2.8.4 en CSV", "https://apps.bea.gov/iTable/?reqid=19&step=4&isuri=1&nipa_table_list=1&categories=flatfiles", "BEA_DPCERG"), ("PIB réel annualisé", "activité", "Import gratuit : fichier trimestriel complet du BEA, ou son tableau 1.1.1 en CSV", "https://apps.bea.gov/iTable/?reqid=19&step=4&isuri=1&nipa_table_list=1&categories=flatfiles", "BEA_A191RL"),
               ("Production industrielle", "activité", "Téléchargez le fichier XML de la page G.17, puis importez-le ici", "https://www.federalreserve.gov/releases/g17/", "FED_IP.B50001.S"),
               ("ISM et PMI", "activité", "Données sous licence : aucun accès gratuit automatisé", "", None), ("Demandes d'allocations chômage", "emploi", "Le site du ministère du Travail refuse les programmes. Sur FRED, enregistrez le CSV de la série ICSA, puis importez-le ici", "https://fred.stlouisfed.org/series/ICSA", "ICSA"),
               ("Projections et dot plot du FOMC", "Fed", "Publiés en PDF et HTML : consultation par le lien", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", None), ("Dollar, indice large de la Fed", "dollar", "Téléchargez le fichier XML de la page H.10, puis importez-le ici", "https://www.federalreserve.gov/releases/h10/current/", "FED_JRXWTFB_N.B"),
               ("Taux directeur de la Banque d'Angleterre", "autres banques centrales", "Sa base de données refuse les robots : consultation par le lien, ou import CSV", "https://www.bankofengland.co.uk/monetary-policy/the-interest-rate-bank-rate", None), ("Consensus des analystes", "calendrier", "Aucune source gratuite vérifiée ; saisie « estimation personnelle » possible", "", None)]

REGISTRY = [
    dict(id="bls_api", **BLS_CHECK, name="BLS · API publique v1", url="https://api.bls.gov/publicAPI/v1/timeseries/data/", mode="JSON sans inscription", cost=0, limit="25 requêtes par jour, 25 séries et 10 ans par requête", quota=(20, 86400), min_gap=3600, frequency="mensuelle, à la publication officielle",
         rights="Domaine public américain ; citer le BLS. Calcul, stockage et replay locaux.", docs="https://www.bls.gov/developers/api_faqs.htm", kind="PUBLICATION OFFICIELLE"),
    dict(id="bls_rss", **BLS_FILE, name="BLS · flux RSS des publications", url="https://www.bls.gov/feed/bls_latest.rss", mode="RSS", cost=0, limit="aucune limite chiffrée ; une requête par quart d'heure ici", quota=(48, 86400), min_gap=900, frequency="à la publication", rights="Domaine public américain ; citer le BLS.", docs="https://www.bls.gov/feed/", kind="PUBLICATION OFFICIELLE"),
    dict(id="bls_ics", **BLS_FILE, name="BLS · calendrier des publications (ICS)", url="https://www.bls.gov/schedule/news_release/bls.ics", mode="ICS", cost=0, limit="une requête par 12 heures ici", quota=(4, 86400), min_gap=43200, frequency="annuelle, avec révisions", rights="Domaine public américain ; citer le BLS.", docs="https://www.bls.gov/schedule/news_release/", kind="PUBLICATION OFFICIELLE"),
    dict(id="fed_monetary", **FED_CHECK, name="Réserve fédérale · politique monétaire", url="https://www.federalreserve.gov/feeds/press_monetary.xml", mode="RSS", cost=0, limit="aucune limite chiffrée ; une requête par 5 minutes ici", quota=(200, 86400), min_gap=300, frequency="à la publication", rights="Domaine public ; citer le Board of Governors.", docs="https://www.federalreserve.gov/feeds/feeds.htm", kind="PUBLICATION OFFICIELLE"),
    dict(id="fed_speeches", **FED_CHECK, name="Réserve fédérale · discours", url="https://www.federalreserve.gov/feeds/speeches.xml", mode="RSS", cost=0, limit="une requête par quart d'heure ici", quota=(96, 86400), min_gap=900, frequency="à la publication", rights="Domaine public ; citer le Board of Governors.", docs="https://www.federalreserve.gov/feeds/feeds.htm", kind="PUBLICATION OFFICIELLE"),
    dict(id="ust_nominal", **UST_CHECK, name="Trésor US · courbe nominale", url="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value={year}", mode="XML", cost=0, limit="une requête par heure et par année ici", quota=(40, 86400), min_gap=3600, frequency="quotidienne, après la clôture", rights="Domaine public américain.", docs="https://home.treasury.gov/treasury-daily-interest-rate-xml-feed", kind="QUOTIDIEN"),
    dict(id="ust_real", **UST_CHECK, name="Trésor US · courbe réelle", url="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_real_yield_curve&field_tdr_date_value={year}", mode="XML", cost=0, limit="une requête par heure et par année ici", quota=(40, 86400), min_gap=3600, frequency="quotidienne, après la clôture", rights="Domaine public américain.", docs="https://home.treasury.gov/treasury-daily-interest-rate-xml-feed", kind="QUOTIDIEN"),
    dict(id="nyfed_effr", **NYF_CHECK, name="Fed de New York · fourchette cible et taux effectif", url="https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json?startDate={start}&endDate={end}", mode="JSON sans inscription", cost=0, limit="aucune limite chiffrée ; une requête par heure ici", quota=(24, 86400), min_gap=3600, frequency="chaque jour ouvré, pour la veille", rights="Usage gratuit ; mention de la Fed de New York exigée.", docs="https://www.newyorkfed.org/privacy/termsofuse", kind="QUOTIDIEN"),
    dict(id="ecb_press", optional=True, **ECB_CHECK, name="BCE · communiqués, discours, entretiens", url="https://www.ecb.europa.eu/rss/press.html", mode="RSS", cost=0, limit="une requête par quart d'heure ici", quota=(96, 86400), min_gap=900, frequency="à la publication", rights="Usage libre ; citer la BCE.", docs="https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html", kind="PUBLICATION OFFICIELLE"),
    dict(id="ecb_rates", optional=True, **ECB_CHECK, name="BCE · taux de la facilité de dépôt", url="https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV?startPeriod={start}&format=csvdata&detail=dataonly", mode="CSV sans inscription", cost=0, limit="une requête par heure ici", quota=(24, 86400), min_gap=3600, frequency="quotidienne", rights="Usage libre ; citer la BCE.", docs="https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html", kind="QUOTIDIEN"),
    dict(id="boe_news", optional=True, **BOE_CHECK, name="Banque d'Angleterre · actualités et comptes rendus", url="https://www.bankofengland.co.uk/rss/news", mode="RSS", cost=0, limit="une requête par heure ici, rythme indiqué par le flux", quota=(24, 86400), min_gap=3600, frequency="à la publication", rights="Usage personnel non commercial ; citer la Banque d'Angleterre.", docs="https://www.bankofengland.co.uk/legal", kind="PUBLICATION OFFICIELLE"),
    dict(id="boj_news", optional=True, **BOJ_CHECK, name="Banque du Japon · publications, comptes rendus, discours", url="https://www.boj.or.jp/en/rss/whatsnew.xml", mode="RSS", cost=0, limit="aucune limite chiffrée ; une requête par heure ici", quota=(24, 86400), min_gap=3600, frequency="à la publication", rights="Usage non commercial ; citer la Banque du Japon.", docs="https://www.boj.or.jp/en/about/copyright.htm", kind="PUBLICATION OFFICIELLE"),
    dict(id="census_retail", **CEN_CHECK, name="Census · ventes au détail, estimation avancée", url="https://www.census.gov/econ_getzippedfile/?programCode=MARTS", mode="CSV zippé, sans inscription", cost=0, limit="aucune limite chiffrée ; deux requêtes par jour ici", quota=(4, 86400), min_gap=43200, frequency="mensuelle, vers le milieu du mois suivant", rights="Domaine public américain ; citer le Census.", docs="https://www.census.gov/about/policies/open-gov.html", kind="PUBLICATION OFFICIELLE"),
]
LINKS = [("Calendrier BLS", "https://www.bls.gov/schedule/news_release/"), ("Calendrier BEA", "https://www.bea.gov/news/schedule"), ("Calendrier et communiqués du FOMC", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"), ("Fourchette cible et opérations de la Fed", "https://www.federalreserve.gov/monetarypolicy/openmarket.htm"),
         ("Cotations différées CME, consultation manuelle", "https://www.cmegroup.com/trading/about-all-delayed-quotes.html"), ("Horaires CME", "https://www.cmegroup.com/trading-hours.html")]
BY_ID = {r["id"]: r for r in REGISTRY}


# --- Décodeurs ---------------------------------------------------------------------------------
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
        self.enabled: set[str] = set()          # sources en option choisies par l'utilisateur
        self.contact = ""                       # facultatif, saisi par l'utilisateur, transmis au seul BLS

    def agent(self, host):
        """Nom générique du programme, sans aucune donnée personnelle tant que l'utilisateur n'a pas saisi de contact."""
        return "macroflow-local/2.3" + (f" ({self.contact})" if self.contact and host.endswith(".bls.gov") else "")

    def set_contact(self, x):
        x = str(x or "").strip()
        if x and not re.fullmatch(r"[A-Za-z0-9@._+:/\-]{5,120}", x):
            raise ValueError("Contact : une adresse électronique ou une adresse web, sans espace")
        self.contact = x
        for sid in ("bls_rss", "bls_ics"):      # le refus précédent portait sur l'absence de contact
            if self.st(sid)["stopped"]:
                self.reset(sid)
        return x

    def st(self, sid):
        return self.state.setdefault(sid, {"calls": [], "etag": {}, "last_ok": None, "last_try": None, "next_ok": 0, "fails": 0, "error": None, "stopped": None})

    def _save(self):
        self.f.write_text(json.dumps(self.state), "utf-8")

    def cached(self, sid, key=""):
        p = self.dir / f"{sid}{'-' + key if key else ''}.raw"
        return p.read_bytes() if p.exists() else None

    def get(self, sid, key="", url=None, body=None) -> tuple[bytes, bool]:
        """(contenu, nouveau). Lève SourceError avec un motif lisible ; le cache daté reste disponible."""
        src, s, now = BY_ID[sid], self.st(sid), self.clock()
        if src.get("optional") and sid not in self.enabled:
            raise SourceError("Source en option : activez-la d'abord dans « Sources et latence »")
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
        h = {"User-Agent": self.agent(host), "Accept": "*/*"}
        h.update(s["etag"].get(key, {}))
        s["calls"].append(now)
        s["last_try"] = now
        self.contacted.add(host)
        a = time.perf_counter()
        try:
            code, head, data = self._http(url, h) if body is None else self._http(url, {**h, "Content-Type": "application/json"}, body)
            s["http_ms"] = round((time.perf_counter() - a) * 1000)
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
        if code == 403 and host == "www.bls.gov" and not self.contact:
            s.update(stopped="Le site du BLS refuse les programmes sans contact identifiable (HTTP 403). Ajoutez un contact facultatif dans Sources et latence, ou ouvrez le calendrier dans le navigateur puis importez le fichier ICS.", error="HTTP 403 : contact demandé"); self._save()
            raise TermsChanged(s["stopped"])
        if code in (401, 402, 403, 451):
            s.update(stopped=f"HTTP {code} : l'accès gratuit sans clé n'est plus accordé. Source arrêtée ; utilisez l'import local.", error=f"HTTP {code}"); self._save()
            raise TermsChanged(s["stopped"])
        if code != 200:
            return self._fail(sid, f"HTTP {code}", now)
        (self.dir / f"{sid}{'-' + key if key else ''}.raw").write_bytes(data)
        self._archive(sid, key, data, now)
        c = {}
        if head.get("etag"):
            c["If-None-Match"] = head["etag"]
        if head.get("last-modified"):
            c["If-Modified-Since"] = head["last-modified"]
        s["etag"][key] = c
        s.update(prev_ok=s["last_ok"], last_ok=now, error=None, fails=0)
        self._save()
        return data, True

    def _archive(self, sid, key, body, now, keep=20):
        """Message d'origine conservé, horodaté : toutes ces sources publiques l'autorisent."""
        d = self.dir / "originaux"
        d.mkdir(exist_ok=True)
        nm = f"{sid}{'-' + key if key else ''}"
        (d / f"{nm}.{datetime.fromtimestamp(now, timezone.utc):%Y%m%dT%H%M%S}.raw").write_bytes(body)
        for old in sorted(d.glob(f"{nm}.*.raw"))[:-keep]:
            old.unlink(missing_ok=True)

    def _fail(self, sid, why, now):
        s = self.st(sid)
        s["fails"] += 1
        s.update(next_ok=now + min(3600 * 6, 30 * 2 ** s["fails"]), error=why)
        self._save()
        raise SourceError(f"{BY_ID[sid]['name']} : {why}")

    def _http(self, url, headers, body=None):
        if self.transport:
            return self.transport(url, headers) if body is None else self.transport(url, headers, body)
        import httpx
        with httpx.Client(timeout=30, follow_redirects=False) as c:
            r = c.get(url, headers=headers) if body is None else c.post(url, headers=headers, content=json.dumps(body))
            return r.status_code, {k.lower(): v for k, v in r.headers.items()}, r.content

    def quota_hit(self, sid, why):
        """Refus de quota signalé dans le corps de la réponse (cas du BLS)."""
        s, now = self.st(sid), self.clock()
        d = datetime.fromtimestamp(now, NY)
        s.update(next_ok=(d.replace(hour=0, minute=5, second=0, microsecond=0) + timedelta(1)).timestamp(), error=why, last_ok=s.get("prev_ok"))      # aucune donnée reçue : pas une réussite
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
            out.append({"optional": False, **{k: v for k, v in r.items() if k != "quota"}, "enabled": not r.get("optional") or r["id"] in self.enabled, "used": used, "quota": n, "last_ok": s["last_ok"], "http_ms": s.get("http_ms"), "last_try": s["last_try"], "next_ok": max(s["next_ok"], (s["last_ok"] or 0) + r["min_gap"]) or None, "error": s["error"],
                        "stopped": s["stopped"], "stale": old, "status": "HORS LIGNE" if s["stopped"] or (s["error"] and not s["last_ok"]) else "NON VÉRIFIÉ" if not s["last_ok"] else r["kind"]})
        return out


def sync(fetcher: Fetcher, store, years=6, only=None) -> list[dict]:
    """Synchronise les sources gratuites une à une ; l'échec de l'une n'arrête pas les autres."""
    rep = []
    now = time.time()

    def step(sid, fn):
        if only and sid not in only or BY_ID[sid].get("optional") and sid not in fetcher.enabled:
            return
        s = fetcher.st(sid)
        if s["last_ok"] and now - s["last_ok"] < BY_ID[sid]["min_gap"]:
            rep.append({"id": sid, "name": BY_ID[sid]["name"], "ok": True, "message": "à jour, rythme autorisé respecté"}); return
        try:
            rep.append({"id": sid, "name": BY_ID[sid]["name"], "ok": True, "message": fn()})
        except SourceError as e:
            rep.append({"id": sid, "name": BY_ID[sid]["name"], "ok": False, "message": str(e)})
        except Exception as e:
            rep.append({"id": sid, "name": BY_ID[sid]["name"], "ok": False, "message": f"réponse illisible ({type(e).__name__}) : dernières données conservées"})

    def bls():
        """Une seule requête pour toutes les séries (25 séries et 10 ans admis par requête) : le quota quotidien est épargné."""
        y = datetime.now(NY).year
        raw, _ = fetcher.get("bls_api", "series", body={"seriesid": list(SERIES), "startyear": str(y - years), "endyear": str(y)})          # une année de plus : la variation annuelle couvre toute la période
        try:
            d = decode_bls(raw)
        except QuotaExceeded as e:
            fetcher.quota_hit("bls_api", str(e)); raise
        odd = set(d) - set(SERIES)
        if odd:
            raise SourceError(f"série inattendue {sorted(odd)[0]}")
        n = sum(store.series_put(k, rows, SERIES[k][0], "BLS") for k, rows in d.items() if rows)
        void = [SERIES[k][0] for k in SERIES if not d.get(k)]
        return f"{n} valeurs nouvelles ou révisées" + (f". Sans donnée : {', '.join(void)}" if void else "")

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

    def nyfed():
        """Une requête. Les quinze derniers jours sont relus à chaque fois : la Fed de New York peut corriger un taux publié."""
        d = series_since("nyfed_effr", "NYF_EFFR", decode_nyfed)
        return f"{sum(store.series_put(k, rows, NYFED[k][0], 'Fed de New York') for k, rows in d.items() if rows)} valeurs nouvelles ou révisées"

    def census():
        return f"{sum(store.series_put(k, [r for r in rows if int(r['period'][:4]) > datetime.now(NY).year - years - 1], CENSUS[k][0], 'Census') for k, rows in decode_census(fetcher.get('census_retail')[0]).items())} valeurs nouvelles ou révisées"

    def ecb():
        return f"{store.series_put('ECB_DFR', series_since('ecb_rates', 'ECB_DFR', decode_ecb), ECB['ECB_DFR'], 'BCE')} valeurs nouvelles ou révisées"

    def series_since(sid, series, decode):
        have, today = store.series_get(series), datetime.now(NY).date()
        d = decode(fetcher.get(sid, url=BY_ID[sid]["url"].format(start=date.fromisoformat(have[-1]["period"]) - timedelta(15) if have else date(today.year - years + 1, 1, 1), end=today))[0])
        if not any(d.values() if isinstance(d, dict) else [d]):
            raise SourceError("réponse sans aucune valeur : dernières données conservées")
        return d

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
    step("nyfed_effr", nyfed); step("census_retail", census)
    step("ecb_press", rss("ecb_press")); step("boe_news", rss("boe_news")); step("boj_news", rss("boj_news")); step("ecb_rates", ecb)      # la plus lente en dernier : elle ne retarde personne
    return rep


def probe(fetcher: Fetcher, sid: str) -> int:
    """« Tester la connexion » : une requête, dans le quota de la source. Renvoie le nombre d'éléments réellement décodés."""
    y, today = str(datetime.now(NY).year), datetime.now(NY).date()
    key, url, decode = {"bls_api": ("CUSR0000SA0", BY_ID["bls_api"]["url"] + "CUSR0000SA0", decode_bls), "bls_ics": ("", None, decode_ics), "ust_nominal": (y, None, decode_treasury), "ust_real": (y, None, decode_treasury),
                        "nyfed_effr": ("test", BY_ID["nyfed_effr"]["url"].format(start=today - timedelta(15), end=today), lambda b: decode_nyfed(b)["NYF_EFFR"]),
                        "census_retail": ("", None, lambda b: decode_census(b)["CEN_RS"]), "ecb_rates": ("test", BY_ID["ecb_rates"]["url"].format(start=today - timedelta(15)), decode_ecb)}.get(sid, ("", None, decode_rss))
    return len(decode(fetcher.get(sid, key, url=url)[0]))
