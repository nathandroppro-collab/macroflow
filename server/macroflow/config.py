"""Registre unique des paramètres : libellé, aide, formule, bornes, valeur par actif, validation, versions.

Le navigateur lit ce registre par l'API et ne contient aucun seuil.
"""
from __future__ import annotations
import hashlib, json, copy, re
from dataclasses import dataclass, asdict, replace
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
        if self.key.startswith("anchor_"):
            return "anchor"
        if self.key in ("macro_add", "macro_skip"):
            return "list"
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
    P("anchor_1", "vwap", "Ancrage 1", "", unit="heure, annonce ou pivot", help="Heure New York, dernière annonce reçue, ou dernier pivot confirmé par deux barres. Un pivot ne sert qu'à partir de sa confirmation. Affichage seulement."),
    P("anchor_2", "vwap", "Ancrage 2", "", unit="heure, annonce ou pivot", help="Second ancrage indépendant. Choisi après coup, il reste hors des règles d'entrée et des tests hors échantillon."),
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
    P("exhaust_pct", "footprint", "Épuisement : volume restant à l'extrême", 25.0, 1.0, 90.0, "% de la moyenne voisine", formula="achats de la rangée haute <= seuil x moyenne des 3 rangées dessous"),
    P("absorption_delta", "footprint", "Delta relatif d'absorption", 0.25, 0.05, 0.9, "ratio", formula="D <= -seuil et clôture dans le tiers supérieur (achat)"),
    P("absorption_pctile", "footprint", "Percentile de volume d'absorption", 80.0, 50.0, 99.0, "percentile", "Comparé aux 30 barres closes précédentes.", warmup="30 barres closes"),
    # RVOL ---------------------------------------------------------------------------------------
    P("rvol_sessions", "rvol", "Séances de référence", 20, 10, 60, "séances", "Séances comparables précédant le jour courant (minimum 10).", "volume du créneau / moyenne du même créneau", "10 séances"),
    P("rvol_min", "rvol", "RVOL minimum de la barre d'entrée", T3(1.10, 1.20, 1.15), 0.1, 10.0, "x"),
    P("rvol_cum_min", "rvol", "RVOL cumulé minimum de continuation", T3(1.05, 1.10, 1.05), 0.1, 10.0, "x"),
    # ATR ----------------------------------------------------------------------------------------
    P("atr_period", "atr", "Période ATR (Wilder)", 14, 5, 50, "barres", "Mesure l'amplitude, jamais le sens.", "ATR[t] = ((n-1)·ATR[t-1] + TR[t]) / n", "n barres"),
    # Stratégie ----------------------------------------------------------------------------------
    P("enabled", "strategie", "Négocier cet actif", True, help="Non : l'actif reste analysé et affiché, mais le bot n'y place aucun ordre simulé."),
    P("strategy_a", "strategie", "Stratégie A : retour au VWAP en tendance", True),
    P("strategy_b", "strategie", "Stratégie B : cassure et nouveau test", False),
    P("strategy_a_intra", "strategie", "Variante A intrabougie", False, help="Expérience distincte : les confirmations de A sont évaluées à chaque transaction, sans attendre la clôture. Réservée aux historiques tick par tick signés. À comparer au laboratoire, jamais à mélanger avec A."),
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
    P("costs_confirmed", "execution", "Frais et marge vérifiés chez votre courtier", False),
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
    P("macro_approx", "macro", "Horaire approximatif : marge ajoutée", 15, 0, 120, "minutes"),
    P("macro_add", "macro", "Annonces ajoutées au filtre", "", unit="familles ou mots du titre, séparés par des virgules"),
    P("macro_skip", "macro", "Annonces retirées du filtre", "", unit="familles ou mots du titre, séparés par des virgules"),
    # Analyse ------------------------------------------------------------------------------------
    P("horizon_scalp", "analyse", "Horizon court : durée projetée", 5, 1, 15, "minutes", scope=G),
    P("horizon_day", "analyse", "Horizon long : durée projetée", 30, 16, 120, "minutes", scope=G),
    P("w5_v", "analyse", "5 min : poids VWAP", 0.30, 0.0, 1.0), P("w5_p", "analyse", "5 min : poids Volume Profile", 0.20, 0.0, 1.0),
    P("w5_f", "analyse", "5 min : poids Flux (CVD + Footprint)", 0.50, 0.0, 1.0),
    P("w30_v", "analyse", "30 min : poids VWAP", 0.45, 0.0, 1.0), P("w30_p", "analyse", "30 min : poids Volume Profile", 0.30, 0.0, 1.0),
    P("w30_f", "analyse", "30 min : poids Flux (CVD + Footprint)", 0.25, 0.0, 1.0),
    P("range_flow", "analyse", "Range : flux maximal", 0.25, 0.0, 1.0, "sans unité", formula="R3 = 1 si |C| et |F| <= seuil"),
    P("undecided_gap", "analyse", "Écart d'indécision", 0.10, 0.0, 1.0, "part", "Écart minimal entre les deux meilleurs scénarios."),
    P("band5_atr", "analyse", "5 min : demi-bande de range", 0.50, 0.05, 5.0, "ATR 5 min", formula="b5 = max(2 ticks, k·ATR5)"),
    P("band30_atr", "analyse", "30 min : demi-bande de range", 0.75, 0.05, 5.0, "ATR 15 min", formula="b30 = max(2 ticks, k·ATR15)"),
    P("model_validity", "analyse", "Validité d'un modèle calibré", 30, 1, 250, "séances", scope=G),
    P("model_min_sessions", "analyse", "Modèles : séances de test exigées", 60, 20, 500, "séances", scope=G),
    P("model_min_obs", "analyse", "Modèles : observations de test exigées", 300, 100, 20000, "observations", scope=G),
    P("model_min_class", "analyse", "Modèles : cas exigés pour chaque scénario", 30, 10, 2000, "cas", scope=G),
    P("model_max_ece", "analyse", "Modèles : écart de calibration admis", 0.08, 0.01, 0.2, "écart moyen", scope=G),
    P("model_min_bin", "analyse", "Modèles : cas exigés dans la tranche affichée", 30, 10, 2000, "cas", scope=G),
    # GEX ----------------------------------------------------------------------------------------
    P("gex_strike_s", "gex", "Recalcul des expositions", 5, 1, 300, "secondes", scope=G), P("gex_level_s", "gex", "Recalcul des niveaux", 10, 1, 600, "secondes", scope=G),
    P("gex_flip_range", "gex", "Plage de recherche du Gamma Flip", 5.0, 0.5, 20.0, "% autour du prix", scope=G),
    P("gex_age_under", "gex", "Âge maximal du sous-jacent", 2.0, 0.1, 600.0, "secondes", scope=G), P("gex_age_vol", "gex", "Âge maximal des volatilités ou gammas", 30.0, 1.0, 3600.0, "secondes", scope=G),
    P("gex_age_net", "gex", "Âge maximal des positions nettes", 60.0, 1.0, 86400.0, "secondes", scope=G), P("gex_coverage", "gex", "Couverture minimale de l'open interest", 95.0, 10.0, 100.0, "%", scope=G),
]
_HELP = {
    "trail_atr5": "Écart entre le sommet (ou le creux) atteint et le stop suiveur. Le stop ne recule jamais.",
    "first_entry": 'Aucun ordre simulé avant cette heure, le temps que le VWAP et sa pente se forment.',
    "last_entry": 'À partir de cette heure exacte, plus aucune nouvelle entrée.',
    "force_flat": 'Toute position simulée encore ouverte reçoit une demande de clôture à cette heure.',
    "band_1": 'Première bande autour du VWAP. Elle mesure la dispersion des prix, pas une probabilité de retournement.',
    "band_2": 'Deuxième bande, doit rester plus large que la première.',
    "band_3": 'Troisième bande, doit rester plus large que la deuxième.',
    "composite_sessions": 'Nombre de séances closes réunies dans le profil composite, affiché pour le contexte.',
    "divergence_window": 'Écart maximal entre les deux pivots comparés.',
    "fp_row_ticks": 'Regroupe les prix du Footprint. Une rangée plus large lisse les déséquilibres.',
    "fp_min_dominant": "Volume agressif minimal du côté dominant pour qu'un déséquilibre soit retenu.",
    "exhaust_pct": "Au sommet d'une barre close sous sa rangée haute, les achats agressifs se tarissent ; au creux, ce sont les ventes. Information facultative, sans effet sur le score ni sur les entrées.",
    "macro_approx": "Ajoutée avant et après une annonce dont la source ne garantit pas l'heure. Quand seule la date est connue, les entrées restent suspendues jusqu'à la réception ou une levée manuelle.",
    "macro_add": "Une annonce secondaire citée ici suspend les entrées de cet actif comme une annonce élevée. Exemple : STOCKS, pétrole. Vide par défaut.",
    "macro_skip": "Une annonce citée ici ne suspend plus les entrées de cet actif, même majeure. À réserver aux comparaisons. Vide par défaut.",
    "costs_confirmed": "À cocher après avoir saisi vos frais complets et votre marge réels. Sinon, tout test sur données importées est étiqueté « coûts supposés », donc non représentatif d'un compte.",
    "model_min_sessions": "À fixer avant d'examiner un test final, jamais après. Toute modification invalide les modèles déjà validés.",
    "model_min_obs": "Fenêtres de prévision sans chevauchement, par actif et horizon. À fixer avant d'examiner un test final.",
    "model_min_class": "Nombre minimal de hausses, de baisses et de ranges observés dans le test final. À fixer avant de l'examiner.",
    "model_max_ece": "Écart moyen toléré entre probabilité prévue et fréquence observée, sur cinq tranches. À fixer avant d'examiner un test final.",
    "model_min_bin": "En dessous, la probabilité du scénario dominant n'est pas affichée pour cette analyse.",
    "horizon_scalp": "Période que l'analyse cherche à prévoir en scalping. Les barres lues ne changent pas. Toute modification impose de revalider les probabilités.",
    "horizon_day": "Période que l'analyse cherche à prévoir en day trading. Les barres lues ne changent pas. Toute modification impose de revalider les probabilités.",
    "fp_stack": 'Nombre de rangées voisines déséquilibrées dans le même sens.',
    "absorption_delta": "Delta relatif contraire à partir duquel une absorption est possible près d'un niveau connu.",
    "rvol_min": 'La minute de confirmation doit dépasser ce multiple du volume habituel du créneau. Le volume ne donne jamais le sens.',
    "rvol_cum_min": 'Activité cumulée exigée pour laisser courir une position hybride après TP1.',
    "strategy_a": "Tendance du VWAP, retour du prix sur le VWAP près d'un niveau de la veille, puis pression confirmée.",
    "strategy_b": 'Sortie de la plage initiale avec volume, puis retour testé sur cette plage. Un seul essai par niveau et par séance.',
    "allow_long": 'Autorise les signaux acheteurs.',
    "allow_short": 'Autorise les signaux vendeurs, miroir exact des achats.',
    "zone_tol_atr": 'Demi-largeur de la zone de contact autour du VWAP, figée au premier contact.',
    "zone_tol_min": 'Plancher de la demi-largeur de zone.',
    "confirm_bars": 'Nombre de minutes closes accordées après la barre de contact.',
    "entry_valid_min": "Durée de vie de l'ordre stop d'entrée. Expiré, il ne revient jamais.",
    "stop_margin": 'Distance ajoutée au-delà du creux ou du sommet de la séquence.',
    "stop_min_atr1": "Évite un stop plus serré que le bruit d'une minute. Appliqué avant le calcul de la quantité.",
    "space_min_r": "Distance minimale jusqu'au prochain niveau connu, en multiples du risque de prix.",
    "space_unknown_reject": "Variante à tester : refuse l'entrée quand aucun niveau connu ne se trouve devant.",
    "b_range_min": 'Durée de la plage initiale dont le haut et le bas sont figés.',
    "b_rvol5": 'Activité exigée sur la barre 5 min de cassure.',
    "b_retest_min": 'Temps accordé au prix pour revenir tester le niveau cassé.',
    "exit_mode": 'Scalping : sortie courte. Day trading : objectif lointain et stop suiveur. Hybride : allègements puis reliquat.',
    "scalp_tp_r": 'Objectif unique, en multiples du risque de prix initial.',
    "scalp_time_min": "Sortie au bout de ce délai après la première exécution. Vaut aussi pour l'hybride avant TP1.",
    "day_tp_r": 'Objectif final de la gestion day trading.',
    "trail_start_r": 'Gain observé à partir duquel le stop suit le prix.',
    "hyb_tp1_r": 'Premier allègement, environ 50 % de la quantité.',
    "hyb_tp2_r": 'Deuxième allègement, environ 25 % de la quantité.',
    "hyb_tp3_r": 'Objectif du reliquat, avec stop suiveur.',
    "spread_max": "Au-delà, l'entrée est refusée. Les sorties ne dépendent jamais de ce filtre.",
    "quote_max_age": "Une cotation plus ancienne n'autorise ni entrée ni exécution simulée.",
    "feed_alert": 'Silence du flux à partir duquel la donnée est dite périmée.',
    "slippage": 'Dégradation ajoutée au prix de chaque ordre agressif, en plus du spread déjà payé.',
    "latency_ms": "Temps entre la décision et la prise en compte de l'ordre simulé.",
    "risk_trade_pct": 'Perte maximale visée par trade. Fixe le nombre de contrats.',
    "risk_open_pct": 'Plafond du risque cumulé des positions et des ordres en attente.',
    "daily_loss_pct": "Réalisé net et latent compris. Au seuil : entrées bloquées et clôture demandée jusqu'au lendemain.",
    "max_entries_day": "Nombre maximal d'entrées exécutées par journée de risque, tous actifs réunis.",
    "max_entries_inst": "Nombre maximal d'entrées exécutées par journée sur cet actif.",
    "max_positions": 'Positions et intentions simultanées, tous actifs réunis.',
    "max_contracts": "Plafond de contrats sur l'actif, même si le budget en permet plus.",
    "loss_pause_min": "Aucune entrée sur l'actif pendant ce délai après un trade perdant.",
    "max_consec_losses": "Série de pertes du portefeuille qui bloque les entrées jusqu'à la séance suivante.",
    "macro_major_before": "Suspend les nouvelles entrées avant un CPI, un Core PCE ou un rapport sur l'emploi.",
    "macro_major_after": 'Délai de prudence après la réception effective.',
    "macro_fomc_before": 'Suspend les nouvelles entrées avant une décision du FOMC.',
    "macro_fomc_after": "Délai après le communiqué quand aucune conférence n'est prévue.",
    "macro_fomc_conf_after": 'Délai après la fin confirmée de la conférence de presse.',
    "macro_high_before": "Suspend les nouvelles entrées avant les autres annonces d'importance élevée.",
    "macro_high_after": 'Délai de prudence après ces annonces.',
    "macro_spread_ok_s": 'Durée pendant laquelle le spread doit rester conforme après une suspension.',
    "w5_v": 'Part de la composante VWAP. Les trois poids 5 min totalisent 1.',
    "w5_p": 'Part de la composante Volume Profile.',
    "w5_f": 'Part du flux : CVD et Footprint réunis, car ils lisent les mêmes transactions.',
    "w30_v": 'Part de la composante VWAP. Les trois poids 30 min totalisent 1.',
    "w30_p": 'Part de la composante Volume Profile.',
    "w30_f": 'Part du flux : CVD et Footprint réunis.',
    "range_flow": 'En dessous de cette pression, le flux compte comme équilibré.',
    "band5_atr": 'Largeur de la zone neutre autour du prix de départ, à 5 minutes.',
    "band30_atr": 'Largeur de la zone neutre autour du prix de départ, à 30 minutes.',
    "model_validity": "Au-delà, les probabilités disparaissent jusqu'à une nouvelle validation.",
    "gex_strike_s": "Fréquence de calcul des expositions. Elle ne rajeunit pas les données d'entrée.",
    "gex_level_s": 'Fréquence de calcul des murs et du Gamma Flip.',
    "gex_flip_range": "Plage de prix explorée de part et d'autre du sous-jacent.",
    "gex_age_under": 'Au-delà, le GEX reste informatif.',
    "gex_age_vol": 'Au-delà, le GEX reste informatif.',
    "gex_age_net": 'Au-delà, le GEX reste informatif.',
    "gex_coverage": "Part de l'open interest de l'univers dont le gamma est exploitable.",
}
PARAMS = [replace(p, help=p.help or _HELP.get(p.key, "")) for p in PARAMS]
BY_KEY = {p.key: p for p in PARAMS}
FAMILIES = {"seance": "Séance", "vwap": "VWAP", "profile": "Volume Profile", "cvd": "CVD", "footprint": "Footprint", "rvol": "RVOL", "atr": "ATR",
            "strategie": "Stratégie", "sorties": "Sorties", "qualite": "Qualité des données", "execution": "Exécution", "risque": "Risque",
            "macro": "Filtre macro", "analyse": "Analyse", "gex": "GEX"}
# Un changement parmi ces réglages impose de recalculer les agrégats de marché.
STRUCT = tuple(p.key for p in PARAMS if p.family in ("seance", "profile", "footprint", "rvol", "atr")) + ("coverage_min", "zone_tol_atr", "zone_tol_min", "allow_estimated")
# Règles de sortie copiées dans chaque trade à son ouverture : une nouvelle version ne les modifie jamais.
EXIT_RULES = ("scalp_tp_r", "scalp_time_min", "day_tp_r", "trail_start_r", "trail_atr5", "hyb_tp1_r", "hyb_tp2_r", "hyb_tp3_r", "hyb_single", "d3_min", "rvol_cum_min")
# Un changement dans ces familles invalide les calibrations statistiques.
MODEL_FAMILIES = ("seance", "vwap", "profile", "cvd", "footprint", "rvol", "atr", "analyse")


class ConfigError(ValueError):
    def __init__(self, errors):
        super().__init__("; ".join(e["message"] for e in errors))
        self.errors = errors


class Eff(dict):
    """Valeurs effectives d'un actif, accès par attribut."""
    __getattr__ = dict.__getitem__


OWN = ("seance", "execution")                # propres à chaque actif, même dans une configuration commune


def common_doc(doc: dict) -> dict:
    """Réglages étudiés, mais seuils du MES pour les trois actifs. À coûts et séances identiques, l'écart mesure la seule personnalisation."""
    d = copy.deepcopy(doc)
    for k in {k for r in ROOTS for k in doc["overrides"][r] if BY_KEY[k].family not in OWN}:
        d["global"][k] = doc["overrides"]["MES"].get(k, doc["global"][k])
        for r in ROOTS:
            d["overrides"][r].pop(k, None)
    return d


def default_doc(name="Bac à sable", common=False) -> dict:
    """common=True : seuils communs (valeurs MES partout). Séances et coûts restent propres à chaque actif."""
    g, ov = {}, {r: {} for r in ROOTS}
    for p in PARAMS:
        if isinstance(p.default, dict):
            g[p.key] = p.default["MES"]
            for r in ROOTS:
                if p.default[r] != p.default["MES"] and (not common or p.family in OWN):
                    ov[r][p.key] = p.default[r]
        else:
            g[p.key] = p.default
    return {"name": name, "global": g, "overrides": ov}


def write_files(folder, doc: dict | None = None):
    """Écrit le profil en quatre fichiers lisibles : global.json, MES.json, MNQ.json, MGC.json."""
    from pathlib import Path
    doc, folder = doc or default_doc(), Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    w = lambda n, d: (folder / f"{n}.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", "utf-8")
    w("global", {"name": doc["name"], "parametres": doc["global"]})
    for r in ROOTS:
        w(r, {"actif": r, "exceptions": doc["overrides"][r]})


def read_files(folder) -> dict:
    """Profil de premier démarrage. Un fichier absent ou invalide est signalé, jamais corrigé en silence."""
    from pathlib import Path
    folder = Path(folder)
    g = json.loads((folder / "global.json").read_text("utf-8"))
    return validate({"name": g["name"], "global": g["parametres"], "overrides": {r: json.loads((folder / f"{r}.json").read_text("utf-8"))["exceptions"] for r in ROOTS}})


def words(v: str) -> list[str]:
    """Liste saisie par l'utilisateur : mots séparés par des virgules, sans doublon, en majuscules."""
    return list(dict.fromkeys(x.strip().upper() for x in re.split(r"[,;]", v or "") if x.strip()))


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
    if p.kind == "anchor" and v in ("", "event", "pivot_high", "pivot_low"):
        return v
    if p.kind == "list":
        L = words(v) if isinstance(v, str) else None
        return ", ".join(L) if L is not None and len(L) <= 20 and all(re.fullmatch(r"[\w .'/&-]{2,40}", x) for x in L) else err("mots séparés par des virgules attendus, 20 au plus")
    if p.kind in ("time", "anchor"):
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
            need(":" not in e[k] or e.session_start <= e[k] < e.session_end, k, "ancrage hors séance")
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
