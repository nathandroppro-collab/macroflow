"""Registre unique des paramètres : libellé, aide, formule, bornes, valeur par actif, validation, versions.

Le navigateur lit ce registre par l'API et ne contient aucun seuil.
"""
from __future__ import annotations
import hashlib, json, copy
from dataclasses import dataclass, asdict
from .instruments import ROOTS

T3 = lambda a, b, c: {"MES": a, "MNQ": b, "MGC": c}


@dataclass(frozen=True)
class P:
    key: str
    family: str
    label: str
    default: object
    lo: float | None = None
    hi: float | None = None
    unit: str = ""
    help: str = ""
    formula: str = ""
    warmup: str = ""
    choices: tuple | None = None
    scope: str = "instrument"      # instrument (surchargeable) | global

    @property
    def kind(self):
        v = self.default["MES"] if isinstance(self.default, dict) else self.default
        return "bool" if isinstance(v, bool) else "choice" if self.choices else "time" if isinstance(v, str) else "int" if isinstance(v, int) else "float"


G = "global"
PARAMS: list[P] = [
    # Séance -------------------------------------------------------------------------------------
    P("session_start", "seance", "Début du calcul de séance", T3("09:30", "09:30", "08:20"), unit="HH:MM New York", help="Remise à zéro du VWAP, du CVD et du profil en formation. Changer cette heure impose une nouvelle référence RVOL."),
    P("session_end", "seance", "Fin de référence", T3("16:00", "16:00", "13:30"), unit="HH:MM New York", help="Fin de la fenêtre d'étude (et non fermeture de la bourse)."),
    P("first_entry", "seance", "Première entrée possible", T3("09:50", "09:50", "08:40"), unit="HH:MM New York"),
    P("last_entry", "seance", "Dernière entrée, borne exclue", T3("15:40", "15:40", "13:10"), unit="HH:MM New York"),
    P("force_flat", "seance", "Clôture forcée des positions", T3("15:55", "15:55", "13:25"), unit="HH:MM New York"),
    # VWAP ---------------------------------------------------------------------------------------
    P("slope_min", "vwap", "Seuil de pente S", 0.10, 0.01, 1.0, "ATR 5 min", "Pente minimale du VWAP pour parler de tendance.", "S = (VWAP5[t] - VWAP5[t-3]) / ATR5[t]", "4 barres 5 min de séance"),
    P("slope_flat", "vwap", "Pente plate", 0.05, 0.0, 0.5, "ATR 5 min", "En dessous, le VWAP est considéré plat. Entre les deux seuils : zone indécise.", "|S| <= seuil"),
    P("band_1", "vwap", "Bande 1", 1.0, 0.25, 5.0, "écarts-types", formula="VWAP ± k·sigma"),
    P("band_2", "vwap", "Bande 2", 2.0, 0.25, 6.0, "écarts-types"),
    P("band_3", "vwap", "Bande 3", 3.0, 0.25, 8.0, "écarts-types"),
    P("anchor_1", "vwap", "Ancrage 1", "", unit="HH:MM New York (vide = désactivé)", help="Ancrage du VWAP sur une heure de la séance courante."),
    P("anchor_2", "vwap", "Ancrage 2", "", unit="HH:MM New York (vide = désactivé)", help="Second ancrage. Un ancrage choisi après coup est exclu des tests hors échantillon."),
    # Profil -------------------------------------------------------------------------------------
    P("profile_row_ticks", "profile", "Ticks par rangée de profil", T3(4, 8, 5), 1, 100, "ticks", "Largeur d'une rangée du profil de volume, alignée sur le prix zéro."),
    P("value_area_pct", "profile", "Zone de valeur", 70.0, 50.0, 95.0, "% du volume", "Part du volume contenue entre VAL et VAH.", "Extension depuis le POC vers la rangée voisine la plus échangée"),
    P("composite_sessions", "profile", "Séances du composite", 5, 2, 20, "séances"),
    P("nodes_enabled", "profile", "Afficher HVN et LVN", False, help="Maxima locaux au-dessus du 80e percentile, minima sous le 20e, après lissage sur 3 rangées. Sans poids dans le score."),
    # CVD ----------------------------------------------------------------------------------------
    P("d3_min", "cvd", "Seuil D3", T3(0.10, 0.12, 0.10), 0.01, 0.9, "ratio", "Pression nette des trois dernières minutes closes.", "D3 = somme(deltas 3 min) / somme(volumes classés 3 min)", "3 minutes closes"),
    P("coverage_min", "cvd", "Couverture minimale du delta", 90.0, 50.0, 100.0, "% du volume", "Part du volume dont l'agresseur est connu, exigée sur chaque barre utilisée."),
    P("divergence_enabled", "cvd", "Annoter les divergences", True, help="Annotation seulement : sans effet sur le score ni sur les entrées."),
    P("divergence_window", "cvd", "Fenêtre des divergences", 30, 6, 120, "barres 1 min"),
    # Footprint ----------------------------------------------------------------------------------
    P("fp_row_ticks", "footprint", "Ticks par rangée Footprint", T3(1, 4, 2), 1, 50, "ticks"),
    P("fp_ratio", "footprint", "Ratio de déséquilibre diagonal", 3.0, 1.5, 6.0, "x", "Achats en p contre ventes juste en dessous ; ventes en p contre achats juste au-dessus.", "achats[p] / ventes[p-1] >= seuil"),
    P("fp_min_dominant", "footprint", "Volume dominant minimal par rangée", T3(10, 8, 3), 1, 10000, "contrats"),
    P("fp_stack", "footprint", "Rangées consécutives pour un empilement", 3, 2, 5, "rangées"),
    P("absorption_delta", "footprint", "Delta relatif d'absorption", 0.25, 0.05, 0.9, "ratio", formula="D <= -seuil et clôture dans le tiers supérieur (achat)"),
    P("absorption_pctile", "footprint", "Percentile de volume d'absorption", 80.0, 50.0, 99.0, "percentile", "Comparé aux 30 barres closes précédentes.", warmup="30 barres closes"),
    # RVOL ---------------------------------------------------------------------------------------
    P("rvol_sessions", "rvol", "Séances de référence", 20, 10, 60, "séances", "Séances comparables précédant le jour courant (minimum 10).", "volume du créneau / moyenne du même créneau", "10 séances"),
    P("rvol_min", "rvol", "RVOL minimum de la barre d'entrée", T3(1.10, 1.20, 1.15), 0.1, 10.0, "x"),
    P("rvol_cum_min", "rvol", "RVOL cumulé minimum de continuation", T3(1.05, 1.10, 1.05), 0.1, 10.0, "x"),
    # ATR ----------------------------------------------------------------------------------------
    P("atr_period", "atr", "Période ATR (Wilder)", 14, 5, 50, "barres", "Mesure l'amplitude, jamais le sens.", "ATR[t] = ((n-1)·ATR[t-1] + TR[t]) / n", "n barres"),
    # Stratégie ----------------------------------------------------------------------------------
    P("strategy_a", "strategie", "Stratégie A : retour au VWAP en tendance", True),
    P("strategy_b", "strategie", "Stratégie B : cassure et nouveau test", False),
    P("allow_long", "strategie", "Autoriser les achats", True),
    P("allow_short", "strategie", "Autoriser les ventes à découvert", True),
    P("zone_tol_atr", "strategie", "Tolérance de zone", 0.15, 0.01, 1.0, "ATR 5 min", formula="T = max(2 ticks, k·ATR5), arrondi au tick supérieur"),
    P("zone_tol_min", "strategie", "Tolérance minimale", 2, 1, 50, "ticks"),
    P("level_dist_atr", "strategie", "Distance maximale au niveau de la veille", 0.50, 0.05, 5.0, "ATR 5 min", "POC, VAH ou VAL de la veille doit être proche du VWAP."),
    P("confirm_bars", "strategie", "Minutes de confirmation après contact", 2, 0, 10, "barres 1 min"),
    P("entry_valid_min", "strategie", "Validité de l'ordre stop d'entrée", 2, 1, 15, "minutes"),
    P("stop_margin", "strategie", "Marge du stop", T3(1, 2, 2), 0, 50, "ticks"),
    P("stop_min_atr1", "strategie", "Stop minimal", 0.50, 0.0, 5.0, "ATR 1 min"),
    P("stop_max_atr5", "strategie", "Stop maximal", 1.50, 0.1, 10.0, "ATR 5 min", "Au-delà, l'entrée est refusée."),
    P("space_min_r", "strategie", "Espace minimal avant le prochain niveau", 1.0, 0.0, 5.0, "R"),
    P("space_unknown_reject", "strategie", "Refuser si l'espace n'est pas mesurable", False),
    P("b_range_min", "strategie", "B : durée de la plage initiale", 15, 5, 60, "minutes"),
    P("b_rvol5", "strategie", "B : RVOL minimal du créneau 5 min", 1.5, 0.1, 10.0, "x"),
    P("b_retest_min", "strategie", "B : délai du nouveau test", 5, 1, 30, "minutes"),
    # Sorties ------------------------------------------------------------------------------------
    P("exit_mode", "sorties", "Gestion de sortie", "hybrid", choices=("scalping", "day", "hybrid")),
    P("scalp_tp_r", "sorties", "Scalping : objectif", 1.0, 0.2, 10.0, "R"),
    P("scalp_time_min", "sorties", "Scalping : durée maximale", 8, 1, 120, "minutes"),
    P("day_tp_r", "sorties", "Day trading : objectif", 3.0, 0.5, 20.0, "R"),
    P("trail_start_r", "sorties", "Activation du stop suiveur", 1.5, 0.1, 10.0, "R"),
    P("trail_atr5", "sorties", "Distance du stop suiveur", 1.5, 0.1, 10.0, "ATR 5 min", formula="achat : max(stop, sommet - k·ATR5) ; jamais de recul"),
    P("hyb_tp1_r", "sorties", "Hybride : TP1", 1.0, 0.2, 10.0, "R"),
    P("hyb_tp2_r", "sorties", "Hybride : TP2", 2.0, 0.3, 15.0, "R"),
    P("hyb_tp3_r", "sorties", "Hybride : TP3", 5.0, 0.5, 30.0, "R"),
    P("hyb_single", "sorties", "Hybride avec 1 contrat", "scalp", choices=("scalp", "conditional"), help="scalp : sortie intégrale à TP1 (hybride réduit à un scalp). conditional : à TP1, tout sort ou tout continue selon les conditions, sans fractionnement."),
    # Qualité ------------------------------------------------------------------------------------
    P("spread_max", "qualite", "Spread maximal", T3(1, 2, 3), 1, 100, "ticks"),
    P("quote_max_age", "qualite", "Âge maximal des cotations", 2.0, 0.1, 60.0, "secondes"),
    P("feed_alert", "qualite", "Alerte de connexion", 5.0, 1.0, 120.0, "secondes"),
    P("allow_estimated", "qualite", "Autoriser les agresseurs estimés (expérience)", False, help="Niveau B : transactions non signées classées par la cotation. Toujours étiqueté comme estimation."),
    # Exécution ----------------------------------------------------------------------------------
    P("slippage", "execution", "Glissement par ordre agressif", T3(1, 2, 1), 0, 50, "ticks"),
    P("fee_side_cents", "execution", "Frais simulés par côté et contrat", 100, 0, 5000, "cents USD", "Hypothèse de calcul du résultat net. Aucune somme n'est à payer."),
    P("latency_ms", "execution", "Délai d'exécution simulé", 150, 0, 5000, "ms"),
    P("margin_cents", "execution", "Marge fictive par contrat", 300000, 0, 10_000_000, "cents USD", "Marge de démonstration, sans rapport avec un tarif de courtier."),
    # Risque -------------------------------------------------------------------------------------
    P("start_equity_cents", "risque", "Solde virtuel initial", 5_000_000, 10_000, 10**12, "cents USD", "Montant fictif. Aucun versement.", scope=G),
    P("risk_trade_pct", "risque", "Risque par trade", 0.20, 0.01, 5.0, "% des fonds propres de début de séance", scope=G),
    P("risk_open_pct", "risque", "Risque ouvert global", 0.40, 0.01, 10.0, "%", scope=G),
    P("daily_loss_pct", "risque", "Perte journalière maximale", 0.80, 0.05, 20.0, "%", scope=G),
    P("max_entries_day", "risque", "Entrées par jour, total", 6, 1, 100, "entrées", scope=G),
    P("max_entries_inst", "risque", "Entrées par jour et par actif", 3, 1, 50, "entrées"),
    P("max_positions", "risque", "Positions simultanées", 2, 1, 3, "positions", scope=G),
    P("max_contracts", "risque", "Contrats maximum", 4, 1, 100, "contrats"),
    P("loss_pause_min", "risque", "Pause après un trade perdant", 10, 0, 240, "minutes"),
    P("max_consec_losses", "risque", "Pertes consécutives avant blocage", 3, 1, 20, "trades", scope=G),
    P("group_exclusive", "risque", "Une seule exposition MES + MNQ", True, help="Le groupe Indices US partage une limite commune, quel que soit le sens.", scope=G),
    # Macro --------------------------------------------------------------------------------------
    P("macro_filter", "macro", "Filtre macroéconomique", "strict", choices=("off", "calendar", "strict"), help="strict : attend la réception réelle ; calendar : horaires seuls ; off : comparaison."),
    P("macro_major_before", "macro", "CPI / PCE / emploi : suspension avant", 10, 0, 120, "minutes"),
    P("macro_major_after", "macro", "CPI / PCE / emploi : reprise après", 10, 0, 240, "minutes"),
    P("macro_fomc_before", "macro", "FOMC : suspension avant", 15, 0, 120, "minutes"),
    P("macro_fomc_after", "macro", "FOMC sans conférence : reprise après", 20, 0, 240, "minutes"),
    P("macro_fomc_conf_after", "macro", "FOMC : après la fin de la conférence", 15, 0, 240, "minutes"),
    P("macro_high_before", "macro", "Autres annonces élevées : avant", 5, 0, 120, "minutes"),
    P("macro_high_after", "macro", "Autres annonces élevées : après", 5, 0, 240, "minutes"),
    P("macro_flat_before", "macro", "Variante : clôture préventive", False, help="Ferme les positions au début d'une suspension. À comparer en laboratoire."),
    P("macro_spread_ok_s", "macro", "Spread conforme avant reprise", 30, 0, 600, "secondes"),
    # Analyse ------------------------------------------------------------------------------------
    P("w5_v", "analyse", "5 min : poids VWAP", 0.30, 0.0, 1.0), P("w5_p", "analyse", "5 min : poids Volume Profile", 0.20, 0.0, 1.0),
    P("w5_f", "analyse", "5 min : poids Flux (CVD + Footprint)", 0.50, 0.0, 1.0),
    P("w30_v", "analyse", "30 min : poids VWAP", 0.45, 0.0, 1.0), P("w30_p", "analyse", "30 min : poids Volume Profile", 0.30, 0.0, 1.0),
    P("w30_f", "analyse", "30 min : poids Flux (CVD + Footprint)", 0.25, 0.0, 1.0),
    P("range_flow", "analyse", "Range : flux maximal", 0.25, 0.0, 1.0, "sans unité", formula="R3 = 1 si |C| et |F| <= seuil"),
    P("undecided_gap", "analyse", "Écart d'indécision", 0.10, 0.0, 1.0, "part", "Écart minimal entre les deux meilleurs scénarios."),
    P("band5_atr", "analyse", "5 min : demi-bande de range", 0.50, 0.05, 5.0, "ATR 5 min", formula="b5 = max(2 ticks, k·ATR5)"),
    P("band30_atr", "analyse", "30 min : demi-bande de range", 0.75, 0.05, 5.0, "ATR 15 min", formula="b30 = max(2 ticks, k·ATR15)"),
    P("model_validity", "analyse", "Validité d'un modèle calibré", 30, 1, 250, "séances", scope=G),
    # GEX ----------------------------------------------------------------------------------------
    P("gex_strike_s", "gex", "Recalcul des expositions", 5, 1, 300, "secondes", scope=G), P("gex_level_s", "gex", "Recalcul des niveaux", 10, 1, 600, "secondes", scope=G),
    P("gex_flip_range", "gex", "Plage de recherche du Gamma Flip", 5.0, 0.5, 20.0, "% autour du prix", scope=G),
    P("gex_age_under", "gex", "Âge maximal du sous-jacent", 2.0, 0.1, 600.0, "secondes", scope=G), P("gex_age_vol", "gex", "Âge maximal des volatilités ou gammas", 30.0, 1.0, 3600.0, "secondes", scope=G),
    P("gex_age_net", "gex", "Âge maximal des positions nettes", 60.0, 1.0, 86400.0, "secondes", scope=G), P("gex_coverage", "gex", "Couverture minimale de l'open interest", 95.0, 10.0, 100.0, "%", scope=G),
]
BY_KEY = {p.key: p for p in PARAMS}
FAMILIES = {"seance": "Séance", "vwap": "VWAP", "profile": "Volume Profile", "cvd": "CVD", "footprint": "Footprint", "rvol": "RVOL", "atr": "ATR",
            "strategie": "Stratégie", "sorties": "Sorties", "qualite": "Qualité des données", "execution": "Exécution", "risque": "Risque",
            "macro": "Filtre macro", "analyse": "Analyse", "gex": "GEX"}
# Un changement dans ces familles invalide les calibrations statistiques.
MODEL_FAMILIES = ("seance", "vwap", "profile", "cvd", "footprint", "rvol", "atr", "analyse")


class ConfigError(ValueError):
    def __init__(self, errors):
        super().__init__("; ".join(e["message"] for e in errors))
        self.errors = errors


class Eff(dict):
    """Valeurs effectives d'un actif, accès par attribut."""
    __getattr__ = dict.__getitem__


def default_doc(name="Profil initial", common=False) -> dict:
    """common=True : configuration commune (valeurs MES partout), pour mesurer l'intérêt de la personnalisation."""
    g, ov = {}, {r: {} for r in ROOTS}
    for p in PARAMS:
        if isinstance(p.default, dict):
            g[p.key] = p.default["MES"]
            for r in ROOTS:
                if p.default[r] != p.default["MES"] and (not common or p.family == "seance"):
                    ov[r][p.key] = p.default[r]
        else:
            g[p.key] = p.default
    return {"name": name, "global": g, "overrides": ov}


def effective(doc: dict, root: str) -> Eff:
    e = Eff()
    for p in PARAMS:
        v = doc["global"].get(p.key, p.default["MES"] if isinstance(p.default, dict) else p.default)
        if p.scope == "instrument" and p.key in doc["overrides"].get(root, {}):
            v = doc["overrides"][root][p.key]
        e[p.key] = v
    return e


def _check(p: P, v, where):
    err = lambda m: {"key": p.key, "scope": where, "label": p.label, "message": f"{p.label} ({where}) : {m}"}
    if p.kind == "bool":
        return v if isinstance(v, bool) else err("valeur oui/non attendue")
    if p.kind == "choice":
        return v if v in p.choices else err(f"choix possibles : {', '.join(p.choices)}")
    if p.kind == "time":
        if v == "" and p.default == "":
            return v
        try:
            h, m = str(v).split(":")
            assert 0 <= int(h) < 24 and 0 <= int(m) < 60 and len(m) == 2
            return f"{int(h):02d}:{m}"
        except Exception:
            return err("heure HH:MM attendue")
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        return err("nombre attendu")
    if p.kind == "int":
        if int(v) != v:
            return err("nombre entier attendu")
        v = int(v)
    else:
        v = float(v)
    if (p.lo is not None and v < p.lo) or (p.hi is not None and v > p.hi):
        return err(f"{v} hors bornes [{p.lo} ; {p.hi}] {p.unit}")
    return v


def validate(doc: dict) -> dict:
    """Renvoie un document normalisé ou lève ConfigError avec la liste des erreurs."""
    errs, out = [], default_doc(str(doc.get("name") or "Sans nom")[:80])
    out["overrides"] = {r: {} for r in ROOTS}
    for scope, src, dst in [("global", doc.get("global", {}), out["global"])] + [(r, doc.get("overrides", {}).get(r, {}), out["overrides"][r]) for r in ROOTS]:
        for k, v in src.items():
            p = BY_KEY.get(k)
            if not p:
                errs.append({"key": k, "scope": scope, "message": f"Paramètre inconnu : {k}"}); continue
            if scope != "global" and p.scope == "global":
                errs.append({"key": k, "scope": scope, "message": f"{p.label} est global et ne se règle pas par actif"}); continue
            r = _check(p, v, scope)
            errs.append(r) if isinstance(r, dict) else dst.__setitem__(k, r)
    if errs:
        raise ConfigError(errs)
    for r in ROOTS:
        e = effective(out, r)
        def need(ok, key, msg):
            if not ok:
                errs.append({"key": key, "scope": r, "message": f"{r} : {msg}"})
        need(e.session_start < e.first_entry <= e.last_entry <= e.force_flat <= e.session_end, "session_start", "ordre des horaires attendu : début < première entrée <= dernière entrée <= clôture forcée <= fin")
        need(e.slope_flat <= e.slope_min, "slope_flat", "la pente plate doit rester inférieure ou égale au seuil de pente")
        need(e.band_1 < e.band_2 < e.band_3, "band_1", "bandes attendues dans l'ordre croissant")
        need(e.hyb_tp1_r < e.hyb_tp2_r < e.hyb_tp3_r, "hyb_tp1_r", "objectifs hybrides attendus dans l'ordre croissant")
        need(e.risk_trade_pct <= e.risk_open_pct, "risk_trade_pct", "le risque par trade dépasse le risque ouvert global")
        for h in ("5", "30"):
            need(abs(e[f"w{h}_v"] + e[f"w{h}_p"] + e[f"w{h}_f"] - 1) < 1e-9, f"w{h}_v", f"les poids {h} min doivent totaliser 1")
        need(e.allow_long or e.allow_short, "allow_long", "autoriser au moins un sens")
        for k in ("anchor_1", "anchor_2"):
            need(not e[k] or e.session_start <= e[k] < e.session_end, k, "ancrage hors séance")
    if errs:
        raise ConfigError(errs)
    return out


def digest(doc: dict, families=None) -> str:
    d = {"g": doc["global"], "o": doc["overrides"]}
    if families:
        keep = {p.key for p in PARAMS if p.family in families}
        d = {"g": {k: v for k, v in d["g"].items() if k in keep}, "o": {r: {k: v for k, v in o.items() if k in keep} for r, o in d["o"].items()}}
    return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:12]


def with_values(doc: dict, root: str | None = None, **kv) -> dict:
    """Copie validée avec des valeurs modifiées (globalement et sans surcharge si root est None)."""
    d = copy.deepcopy(doc)
    for k, v in kv.items():
        if root:
            d["overrides"][root][k] = v
        else:
            d["global"][k] = v
            for r in ROOTS:
                d["overrides"][r].pop(k, None)
    return validate(d)


def schema() -> list[dict]:
    out = []
    for p in PARAMS:
        d = asdict(p)
        d["kind"], d["family_label"] = p.kind, FAMILIES[p.family]
        out.append(d)
    return out
