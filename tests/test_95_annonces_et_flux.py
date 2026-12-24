"""Annonces à l'heure imprécise, actif calme ou flux muet, rejet d'une borne : la prudence demandée par le cahier des charges."""
import io
import pytest
from helpers import *
from macroflow.macro_calendar.model import MacroBook
from macroflow.timeutil import hm, ny_date

T = lambda h: at(DEMO_DAY, h)
CF = lambda **k: effective(with_values(default_doc(), **k), "MES")


def book(prec, *more, sched="10:30", **kw):
    m = [(T("08:00"), "X", "schedule", dict(family="CPI", title="CPI", kind="major", unit="%", scheduled=T(sched) if prec != "jour" else T("00:00"), precision=prec, **kw)), *more]
    b = MacroBook(sorted(m, key=lambda x: x[0])); b.advance(T("16:00")); return b


def test_horaire_approximatif_marge_ajoutee():
    """Horaire approximatif : la marge s'ajoute avant et après. Reçu plus tôt que prévu, la reprise part de la réception."""
    b, c = book("approximatif"), CF(macro_filter="calendar"); s = lambda h: b.status("MES", T(h), c)
    assert not s("10:04")["blocked"] and s("10:06")["blocked"] and "horaire approximatif" in s("10:06")["reason"] and s("10:54")["blocked"] and not s("10:55")["blocked"]
    assert [book("minute").status("MES", T(h), c)["blocked"] for h in ("10:19", "10:21", "10:39", "10:41")] == [False, True, True, False]
    r = (T("10:18"), "X", "release", {"value": .4}); e = book("approximatif", r).events["X"]
    w = e.window(CF()); assert (hm(w[0]), hm(w[1])) == ("10:05", "10:28")


def test_heure_inconnue_suspend_jusqu_a_verification():
    """Seule la date est connue : suspension du jour entier, avec ou sans heures de réception, levée par la réception ou à la main."""
    for mode in ("calendar", "strict"):
        b, c = book("jour"), CF(macro_filter=mode); s = b.status("MES", T("09:55"), c)
        assert s["blocked"] and s["open_ended"] and "heure de publication inconnue" in s["reason"] and not b.status("MES", T("09:55") + 24 * 60 * MIN, c)["blocked"]
        r = book("jour", (T("11:00"), "X", "release", {"value": .4})); assert r.status("MES", T("11:05"), c)["blocked"] and not r.status("MES", T("11:11"), c)["blocked"]
        l = book("jour", (T("09:40"), "X", "manual_clear", {"note": "vérifié sur le site officiel"})); assert not l.status("MES", T("09:45"), c)["blocked"]
    assert not book("jour").status("MES", T("09:55"), CF(macro_filter="off"))["blocked"]


def test_alerte_sans_compte_a_rebours_invente():
    e = engine(start=T("07:50")); e.macro = book("jour"); e.advance(T("10:31"))
    A = [j["msg"] for j in e.journal if j["type"] == "ALERTE"]; assert A == ["CPI attendu aujourd'hui, heure inconnue"]


def test_consensus_incertain_signale():
    """Sans heure officielle, l'attendu figé est celui d'avant l'horaire prévu, et l'incertitude est marquée."""
    C = (T("10:29"), "X", "consensus", {"value": .3, "label": "consensus"}), (T("10:31"), "X", "consensus", {"value": .4, "label": "consensus"})
    a = book("minute", *C, (T("10:32"), "X", "release", {"value": .4})).events["X"].as_dict(); b = book("minute", *C, (T("10:32"), "X", "release", {"value": .4, "official_at": T("10:30")})).events["X"].as_dict()
    assert a["consensus"] == b["consensus"] == .3 and a["consensus_uncertain"] and not b["consensus_uncertain"] and a["surprise"] == pytest.approx(.1)


def test_csv_precision_fuseau_et_fournisseur(client):
    """Le modèle CSV transporte la précision, le fuseau de la source, son identifiant et son estimation ; une date seule vaut « jour »."""
    from datetime import date
    head = "event_id;title;kind;scheduled;timezone;precision;provider_id;provider_estimate;link;source\n"
    rows = "a;Core PCE;major;2026-03-17T09:30;America/Chicago;approximatif;BEA-77;0.2;https://www.bea.gov/x;BEA\nb;PIB;high;2026-03-18;Europe/Paris;;;;;BEA\nc;Erreur;high;2026-03-18T08:30;;bientôt;;;;BEA\n"
    t = client.post("/imports/validate", files={"file": ("macro.csv", (head + rows).encode())}).json()["token"]; r = client.post(f"/macro/import?token={t}").json()
    assert r["count"] == 2 and "bientôt" in r["errors"][0]["message"]
    E = {e["uid"]: e for e in client.get("/macro/calendar").json()["public"]}
    a, b = E["a"], E["b"]; assert (a["precision"], a["tz"], a["provider_id"], a["provider_estimate"], a["link"]) == ("approximatif", "America/Chicago", "BEA-77", .2, "https://www.bea.gov/x") and hm(a["scheduled"]) == "10:30"
    assert b["precision"] == "jour" and ny_date(b["scheduled"]) == date(2026, 3, 18)                       # un fuseau européen ne décale pas la date
    assert "precision" in client.get("/imports/template/macro").text


def test_calendrier_public_complet_en_simulation_continue(client):
    """Heure inconnue et annonce secondaire atteignent le moteur : la liste personnelle et la prudence s'appliquent aussi au calendrier public."""
    import time
    hub = client.app.state.hub; now = int(time.time() * 1e6); D = 86400 * SEC
    ev = lambda u, k, dt, p="minute": {"uid": u, "title": u, "family": u, "kind": k, "scheduled": now + dt, "precision": p, "tz": "America/New_York"}
    hub.common.calendar_put("test", [ev("VIEUX", "high", -9 * D), ev("PETROLE", "low", D), ev("PIB", "high", 2 * D, "jour")])
    M = {m[1]: m[3] for m in hub.rt("paper")._public_messages()}
    assert set(M) == {"PETROLE", "PIB"} and M["PIB"]["precision"] == "jour" and M["PETROLE"]["tz"] == "America/New_York"


def test_actif_calme_ou_flux_muet():
    """Un seul actif silencieux est calme ; tous silencieux, c'est la source. Les deux bloquent les entrées, avec un motif différent."""
    e = engine(); t = e.now + 8 * SEC
    for r in ("MNQ", "MGC"):
        quote(e, r, e.states[r].last, t)
    e.advance(t); g = lambda r: next(c for c in e.gates(r) if c["key"] == "silence")
    assert e.quiet("MES") == "calme" and e.quiet("MNQ") is None and not g("MES")["ok"] and "Actif calme" in g("MES")["action"]
    e.advance(t + 20 * SEC); assert {e.quiet(r) for r in ROOTS} == {"muet"} and "connexion" in g("MGC")["action"]


def test_rejet_d_une_borne():
    """Borne franchie pendant la barre puis clôture dans la zone : rejet, en haut comme en bas. Information seule : P reste celui d'une zone non quittée."""
    from macroflow.analysis.scanner import components
    for side, name in ((1, "de la VAH"), (-1, "de la VAL"), (0, "aucun")):
        e = engine(); st = e.states["MES"]; p = st.last
        st.prev_levels = {**st.prev_levels, "vah": p + 3, "val": p - 3, "poc": p, "poc_hi": p, "poc_mid": p}
        for m in range(11):
            for k, x in enumerate((p, p + side * 6 if m == 7 else p, p)):
                trade(e, "MES", x, T0 + m * MIN + (10 + 15 * k) * SEC, 20, 1 if k % 2 else -1)
        e.advance(T0 + 11 * MIN); k = components(st, 30)
        assert (k["reject"], k["hold"]) == (name, "aucun maintien hors zone") and abs(k["P"]) < .5, (side, k["reject"], k["hold"])


# --- Fenêtres par type d'annonce, reprise, réactions ---------------------------------------------------------------
@pytest.mark.parametrize("fam, kind, before, after", [("CPI", "major", 10, 10), ("CORE_PCE", "major", 10, 10), ("NFP", "major", 10, 10), ("FOMC", "fomc", 15, 20), ("ISM", "high", 5, 5), ("DISCOURS", "low", None, None)])
def test_fenetre_de_chaque_type_d_annonce(fam, kind, before, after):
    """Début avant l'heure prévue, fin comptée depuis la plus tardive des heures prévue et reçue. Une annonce secondaire ne suspend rien."""
    for lateness in (-1, 0, 7):                                  # reçu en avance, à l'heure, en retard
        b = MacroBook([(T("08:00"), "X", "schedule", dict(family=fam, title=fam, kind=kind, unit="%", scheduled=T("11:00"))), (T("11:00") + lateness * MIN, "X", "release", {"value": 1.0})]); b.advance(T("12:00"))
        w = b.events["X"].window(CF()); assert w is None if before is None else w[:2] == (T("11:00") - before * MIN, T("11:00") + (max(0, lateness) + after) * MIN)


def test_annonces_reconnues_par_leur_titre():
    """Titres officiels reconnus. Décision, conférence et compte rendu du FOMC restent trois annonces distinctes : seule la décision suspend dès T-15."""
    from macroflow.macro_releases.sources import classify
    W = {"Consumer Price Index for March 2026": ("CPI", "major"), "Employment Situation for March 2026": ("NFP", "major"), "Personal Income and Outlays, February 2026": ("CORE_PCE", "major"), "FOMC statement": ("FOMC", "fomc"), "Federal Open Market Committee meeting": ("FOMC", "fomc"),
         "Minutes of the Federal Open Market Committee, January 27-28": ("FOMC_MIN", "high"), "FOMC Minutes": ("FOMC_MIN", "high"), "FOMC Press Conference": ("FOMC_CONF", "high"), "Gross Domestic Product, 1st Quarter 2026": ("GDP", "high"), "ISM Manufacturing PMI": ("ISM", "high"),
         "ECB monetary policy decision": ("BCE", "high"), "Bank of England rate decision": ("BOE", "high"), "Bank of Japan policy meeting": ("BOJ", "high"), "Speech by Governor X": ("DISCOURS", "low"), "Regional note": ("AUTRE", "low")}
    assert {t: classify(t) for t in W} == W


def test_minuterie_sans_aucun_tick():
    """Aucune donnée de marché n'arrive : la suspension commence et finit quand même à la seconde prévue."""
    m = MacroBook([(T("08:00"), "X", "schedule", dict(family="CPI", title="CPI", kind="major", unit="%", scheduled=T("10:30"))), (T("10:31"), "X", "release", {"value": .4, "official_at": T("10:30")})])
    e = engine(("MES",), start=T("10:05"), macro=m); e.advance(T("10:45")); J = {j["msg"].split(" ")[0]: j["t"] for j in e.journal if j["type"] == "MACRO" and j["inst"] == "MES"}
    assert 0 <= J["Suspension"] - T("10:20") <= SEC // 10 and J["Fin"] == T("10:41")


def test_annonce_inattendue_et_marges_par_actif():
    """Reçue sans avoir été programmée : effet dès la réception, jamais avant. Les marges se règlent actif par actif."""
    b = MacroBook([(T("10:20"), "Z", "schedule", dict(family="CPI", title="Imprévu", kind="major", unit="%", scheduled=T("10:15")))]); b.advance(T("11:00"))
    assert not b.status("MES", T("10:19"), CF())["blocked"] and b.status("MES", T("10:20"), CF())["blocked"]
    doc = default_doc(); doc["overrides"]["MGC"]["macro_major_before"] = 25; b = book("minute")
    assert b.status("MGC", T("10:06"), effective(doc, "MGC"))["blocked"] and not b.status("MES", T("10:06"), effective(doc, "MES"))["blocked"]


def test_reprise_apres_suspension():
    """À la fin de la suspension : cotation fraîche, spread conforme pendant trente secondes de suite et barre entièrement postérieure. Un signal d'avant ne revient pas."""
    m = MacroBook([(T("08:00"), "X", "schedule", dict(family="CPI", title="CPI", kind="major", unit="%", scheduled=T("10:10"))), (T("10:10") + SEC, "X", "release", {"value": .4, "official_at": T("10:10")})])
    e = engine(("MES",), start=T("10:10"), macro=m); p = e.states["MES"].last; ok = lambda bar=None: {g["key"]: g["ok"] for g in e.gates("MES", bar)}
    while e.now < T("10:20") + 30 * SEC:                          # spread de trois ticks jusqu'à 10:20:30
        quote(e, "MES", p, e.now + SEC, sp=3)
    assert not e.macro_blocked["MES"] and ok(T("10:21"))["macro"] and not ok(T("10:21"))["resume"]
    while e.now < T("10:20") + 58 * SEC:
        quote(e, "MES", p, e.now + SEC)
    assert not ok(T("10:21"))["resume"]                           # moins de trente secondes conformes
    quote(e, "MES", p, e.now + SEC, sp=3)                         # un seul écart remet le compteur à zéro
    while e.now < T("10:21") + 20 * SEC:
        quote(e, "MES", p, e.now + SEC)
    assert not ok(T("10:21"))["resume"]
    while e.now < T("10:21") + 35 * SEC:
        quote(e, "MES", p, e.now + SEC)
    assert ok(T("10:21"))["resume"] and not ok(T("10:20"))["resume"]                                       # la barre de 10:20 a commencé pendant la suspension


def test_reaction_mesuree_a_la_main():
    """Référence, variations, spread, excursions, volume et delta recalculés à la main sur une poignée de cotations. Cotation trop ancienne : N/D."""
    from macroflow.event_study.reaction import reaction
    st = state(); t = T("10:30"); st.log_ticks = True
    st.qlog = [(t - 1 * SEC, 1000, 1002), (t, 990, 991), (t + SEC // 2, 1003, 1005), (t + 4 * SEC, 1009, 1013), (t + 29 * SEC, 995, 996)]
    st.tlog = [(t - 5, 1001, 99, 1), (t + 1, 1004, 5, 1), (t + 3 * SEC, 1012, 7, 1), (t + 20 * SEC, 994, 4, -1), (t + 40 * SEC, 2000, 1, 1)]
    r = reaction(st, t, t + 45 * SEC); P = {x["s"]: x for x in r["points"]}; assert r["ref_time"] == t - SEC and r["ref"] == 250.25           # dernier milieu strictement avant T, en points
    assert (P[1]["ticks"], P[1]["volume"], P[1]["delta"], P[1]["up"], P[1]["down"], P[1]["max_spread"]) == (3, 5, 5, 3, 0, 2)
    assert (P[5]["ticks"], P[5]["points"], P[5]["max_spread"], P[5]["volume"], P[5]["up"]) == (10, 2.5, 4, 12, 11) and P[5]["pct"] == pytest.approx(100 * 10 / 1001, abs=1e-4)
    assert (P[30]["ticks"], P[30]["delta"], P[30]["up"], abs(P[30]["down"])) == (-5.5, 8, 11, 7) and P[60]["status"] == "en attente"
    assert {x["s"]: x["status"] for x in reaction(st, t, t + 70 * SEC)["points"]}[60] == "N/D"                                               # dernière cotation vieille de 31 s
    assert not reaction(st, t + 20 * SEC, t + 45 * SEC)["available"] and reaction(st, None, t)["reason"] == "heure de publication non vérifiée"
