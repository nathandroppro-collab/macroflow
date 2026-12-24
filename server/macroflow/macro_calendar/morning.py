"""Résumé du matin, calculé à la demande par des règles locales. Il ne lit que des données reçues et nomme ce qui manque."""
from __future__ import annotations
from datetime import timedelta
from ..economic_series.series import SERIES, curve_metrics, transform
from ..timeutil import MIN, NY, PARIS, at, from_us, hm, ny_date
from ..macro_releases.sources import feed_name
from .model import MacroEvent

MONTH = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")
# Indicateurs résumés : série, transformation, unité affichée. Un indice n'est jamais montré comme un taux.
HEAD = (("CUSR0000SA0", "mensuel", "% sur un mois", "CPI global CVS"), ("CUUR0000SA0", "annuel", "% sur un an", "CPI global non CVS"), ("CUSR0000SA0L1E", "mensuel", "% sur un mois", "CPI sous-jacent CVS"), ("CUUR0000SA0L1E", "annuel", "% sur un an", "CPI sous-jacent non CVS"),
        ("BEA_DPCERG", "annuel", "% sur un an", "PCE"), ("BEA_DPCCRG", "mensuel", "% sur un mois", "PCE sous-jacent"), ("BEA_DPCCRG", "annuel", "% sur un an", "PCE sous-jacent"),
        ("WPSFD4", "mensuel", "% sur un mois", "PPI, demande finale CVS"), ("CES0000000001", "variation", "milliers sur un mois", "Créations d'emplois non agricoles"), ("LNS14000000", "niveau", "%", "Taux de chômage"), ("CES0500000003", "mensuel", "% sur un mois", "Salaire horaire moyen"),
        ("JTS000000000000000JOL", "niveau", "milliers", "Offres d'emploi JOLTS"), ("FED_IP.B50001.S", "mensuel", "% sur un mois", "Production industrielle CVS"), ("CEN_RS", "mensuel", "% sur un mois", "Ventes au détail CVS"), ("CEN_RSXA", "mensuel", "% sur un mois", "Ventes au détail hors automobile CVS"), ("BEA_A191RL", "trimestre", "% en rythme annuel", "PIB réel"))
DAILY = (("UST2Y", "Rendement US 2 ans"), ("UST10Y", "Rendement US 10 ans"), ("TIPS10Y", "Rendement réel US 10 ans"))


def fr(x: float, n: int = 1, sign: bool = False) -> str:
    s = f"{abs(x):,.{n}f}".replace(",", " ").replace(".", ",")
    zero = not s.strip("0, ")
    return ("−" if x < 0 and not zero else "+" if sign and not zero else "") + s


def period(p: str) -> str:
    return f"{MONTH[int(p[5:7]) - 1]} {p[:4]}" if len(p) == 7 else f"{p[8:10]}/{p[5:7]}/{p[:4]}"


def slots(e: dict, cfgs: dict) -> list[str]:
    """Créneaux de suspension prévus pour une annonce publique, actif par actif, selon les réglages actifs."""
    if e.get("status") in ("annulé", "CANCELLED"):
        return []
    x = MacroEvent(e["uid"], e.get("family", "AUTRE"), e["title"], kind=e.get("kind", "low"), scheduled=e["scheduled"], precision=e.get("precision", "minute"))
    d, out = ny_date(e["scheduled"]), {}
    for r, c in cfgs.items():
        w = x.window(c)
        if not w:
            continue
        a, b = at(d, c.first_entry), at(d, c.last_entry)
        after = {"major": c.macro_major_after, "fomc": c.macro_fomc_after, "high": c.macro_high_after}[x.level(c)]
        end, strict = e["scheduled"] + (after + (c.macro_approx if x.precision == "approximatif" else 0)) * MIN, c.macro_filter == "strict"
        if x.precision == "jour":
            k = "entrées suspendues toute la séance : heure inconnue, levée à la réception ou à la main"
        elif w[0] >= b:
            k = "après la dernière entrée, sans effet"
        elif end <= a:
            k = f"sans effet si le chiffre est reçu avant {hm(a)}, sinon suspension jusqu'à sa réception ou une levée manuelle" if strict else "avant la première entrée, sans effet"
        else:
            k = f"entrées suspendues dès {hm(w[0])}, jusqu'à la réception du chiffre puis {after} min" if strict else f"entrées suspendues de {hm(w[0])} à {hm(end)}"
        out.setdefault(k, []).append(r)
    return [f"{', '.join(v)} : {k}" for k, v in out.items()]


def morning(common, cfgs: dict, now: int) -> dict:
    """Annonces du jour et créneaux, dernières valeurs, révisions récentes, messages officiels, manques. `now` en microsecondes UTC."""
    day, S = ny_date(now), []
    cal = sorted((e for e in common.calendar() if e.get("scheduled")), key=lambda e: e["scheduled"])
    live = [e for e in cal if e.get("status") not in ("annulé", "CANCELLED")]
    today = [e for e in live if ny_date(e["scheduled"]) == day]

    def line(e, long=False):
        when = "heure inconnue" if e.get("precision") == "jour" else ("vers " if e.get("precision") == "approximatif" else "") + f"{hm(e['scheduled'])} New York, {hm(e['scheduled'], PARIS)} Paris"
        d = ny_date(e["scheduled"])
        return {"text": (f"{d:%d/%m}, " if long else "") + f"{when} : {e['title']}", "detail": slots(e, cfgs), "source": e["source"], "at": e.get("received")}
    L = [line(e) for e in today]
    soon = [e for e in live if now < e["scheduled"] and ny_date(e["scheduled"]) > day and ny_date(e["scheduled"]) <= day + timedelta(7) and e.get("kind") != "low"]
    if not today and cal:
        L.append({"text": "Aucune annonce datée d'aujourd'hui dans le calendrier reçu.", "detail": [], "source": "", "at": None})
    S.append({"title": "Annonces du jour", "lines": L + [line(e, True) for e in soon[:4]]})
    V = []
    for k, how, unit, lab in HEAD:
        rows = transform(common.series_get(k), "niveau" if how == "trimestre" else how)
        raw = {r["period"]: r for r in common.series_get(k)}
        if rows:
            x = rows[-1]
            V.append({"text": f"{lab} : {fr(x['value'], 0 if unit.startswith('milliers') else 1, how != 'niveau')} {unit} " + (f"au {(int(x['period'][5:7]) + 2) // 3}e trimestre {x['period'][:4]}".replace("1e ", "1er ") if how == "trimestre" else f"en {period(x['period'])}"), "detail": [], "source": "BLS" if k in SERIES else "Census" if k.startswith("CEN_") else "BEA, fichier importé" if k.startswith("BEA_") else "Réserve fédérale, fichier importé", "at": raw[x["period"]]["received"]})
    lo, hi, ef = (common.series_get(k) for k in ("NYF_TARGET_LOW", "NYF_TARGET_HIGH", "NYF_EFFR"))
    if lo and hi and ef and lo[-1]["period"] == hi[-1]["period"]:
        a, b, since = lo[-1]["value"], hi[-1]["value"], hi[-1]["period"]
        for x, y in zip(reversed(lo), reversed(hi)):
            if (x["period"], x["value"], y["value"]) != (y["period"], a, b):
                break
            since = x["period"]
        V.append({"text": f"Fourchette cible des Fed Funds : {fr(a, 2)} à {fr(b, 2)} % au {period(hi[-1]['period'])}" + (f", en vigueur depuis le {period(since)}" if since != lo[0]["period"] else "") + f" ; taux effectif {fr(ef[-1]['value'], 2)} % au {period(ef[-1]['period'])}", "detail": [], "source": "Fed de New York", "at": max(hi[-1]["received"], ef[-1]["received"])})
    elif r := common.series_get("FED_RIFSPFF_N.B"):
        V.append({"text": f"Taux effectif des Fed Funds : {fr(r[-1]['value'], 2)} % au {period(r[-1]['period'])}", "detail": [], "source": "Réserve fédérale, fichier importé", "at": r[-1]["received"]})
    for k, lab in DAILY:
        r = common.series_get(k)
        if len(r) > 1:
            V.append({"text": f"{lab} : {fr(r[-1]['value'], 2)} % au {period(r[-1]['period'])}, {fr(100 * (r[-1]['value'] - r[-2]['value']), 0, True)} pb depuis le {period(r[-2]['period'])}", "detail": [], "source": "Réserve fédérale, fichier importé" if k.startswith("FED_") else "Trésor US, donnée quotidienne", "at": r[-1]["received"]})
    c = curve_metrics(common)["spread_10_2_bp"]
    if c:
        V.append({"text": f"Écart 10 ans moins 2 ans : {fr(c[-1]['value'], 0, True)} pb au {period(c[-1]['period'])}", "detail": [], "source": "Calcul local, Trésor US", "at": None})
    S.append({"title": "Dernières valeurs reçues", "lines": V})
    S.append({"title": "Révisions reçues depuis 35 jours", "lines": [{"text": f"{x['label']}, {period(x['period'])} : {fr(x['old'], 1)} puis {fr(x['value'], 1)}, soit {fr(x['value'] - x['old'], 1, True)}", "detail": [], "source": x["source"], "at": x["received"]} for x in common.series_revisions(now / 1e6 - 35 * 86400)[:8]]})
    N = common.news_recent(now - 3 * 86400 * 1_000_000)
    us = [n for n in N if n["feed"].startswith(("fed", "bls"))]
    N = us[:5] + [n for n in N if n not in us][:3]            # les banques en option ne masquent jamais un message américain
    S.append({"title": "Messages officiels des trois derniers jours", "lines": [{"text": n["title"], "detail": [], "source": feed_name(n["feed"]), "at": n["published"] / 1e6, "link": n["link"]} for n in N]})
    miss = ([] if cal else ["calendrier public"]) + ([] if any(common.series_get(k) for k in SERIES) else ["séries du BLS"]) + ([] if common.series_get("UST10Y") else ["taux du Trésor"]) + ([] if hi else ["fourchette cible de la Fed"]) + ([] if N else ["message officiel récent"])
    return {"generated": now, "day": str(day), "weekday": from_us(now, NY).weekday(), "sections": [s for s in S if s["lines"]], "missing": miss, "filter": next(iter(cfgs.values())).macro_filter}
