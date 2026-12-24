# Dictionnaire des paramètres

> Page écrite par `python scripts/generer_docs.py` à partir du code. Ne la modifiez pas à la main.

118 paramètres. Chacun se règle dans l'**Atelier de stratégie**, globalement ou par actif. Le profil de premier démarrage est dans `config/global.json`, `config/MES.json`, `config/MNQ.json` et `config/MGC.json`.

**Quand un changement prend effet**

- Un nouveau réglage s'applique au prochain cycle. Un trade ouvert garde les règles de sortie de la version qui l'a créé.
- Un durcissement du risque s'applique tout de suite.
- Les réglages de structure recalculent les séances depuis les mêmes événements : `session_start`, `session_end`, `first_entry`, `last_entry`, `force_flat`, `profile_row_ticks`, `value_area_pct`, `composite_sessions`, `nodes_enabled`, `fp_row_ticks`, `fp_ratio`, `fp_min_dominant`, `fp_stack`, `exhaust_pct`, `absorption_delta`, `absorption_pctile`, `rvol_sessions`, `rvol_min`, `rvol_cum_min`, `atr_period`, `coverage_min`, `zone_tol_atr`, `zone_tol_min`, `allow_estimated`.
- Figés dans chaque trade à l'ouverture : `scalp_tp_r`, `scalp_time_min`, `day_tp_r`, `trail_start_r`, `trail_atr5`, `hyb_tp1_r`, `hyb_tp2_r`, `hyb_tp3_r`, `hyb_single`, `d3_min`, `rvol_cum_min`.
- Un changement dans les familles séance, vwap, volume profile, cvd, footprint, rvol, atr, analyse invalide les modèles de probabilités déjà validés.

Les valeurs initiales sont des hypothèses de recherche, ni optimales ni promesses de gain.

## Séance

| Paramètre | Libellé | MES | MNQ | MGC | Bornes | Unité | Aide |
|---|---|---|---|---|---|---|---|
| `session_start` | Début du calcul de séance | 09:30 | 09:30 | 08:20 | — | HH:MM New York | Remise à zéro du VWAP, du CVD et du profil en formation. Changer cette heure impose une nouvelle référence RVOL. |
| `session_end` | Fin de référence | 16:00 | 16:00 | 13:30 | — | HH:MM New York | Fin de la fenêtre d'étude (et non fermeture de la bourse). |
| `first_entry` | Première entrée possible | 09:50 | 09:50 | 08:40 | — | HH:MM New York | Aucun ordre simulé avant cette heure, le temps que le VWAP et sa pente se forment. |
| `last_entry` | Dernière entrée, borne exclue | 15:40 | 15:40 | 13:10 | — | HH:MM New York | À partir de cette heure exacte, plus aucune nouvelle entrée. |
| `force_flat` | Clôture forcée des positions | 15:55 | 15:55 | 13:25 | — | HH:MM New York | Toute position simulée encore ouverte reçoit une demande de clôture à cette heure. |

## VWAP

| Paramètre | Libellé | MES | MNQ | MGC | Bornes | Unité | Aide |
|---|---|---|---|---|---|---|---|
| `slope_min` | Seuil de pente S | 0,1 | 0,1 | 0,1 | 0,01 à 1 | ATR 5 min | Pente minimale du VWAP pour parler de tendance. Formule : `S = (VWAP5[t] - VWAP5[t-3]) / ATR5[t]`. Préchauffage : 4 barres 5 min de séance. |
| `slope_flat` | Pente plate | 0,05 | 0,05 | 0,05 | 0 à 0,5 | ATR 5 min | En dessous, le VWAP est considéré plat. Entre les deux seuils : zone indécise. Formule : `\|S\| <= seuil`. |
| `band_1` | Bande 1 | 1 | 1 | 1 | 0,25 à 5 | écarts-types | Première bande autour du VWAP. Elle mesure la dispersion des prix, pas une probabilité de retournement. Formule : `VWAP ± k·sigma`. |
| `band_2` | Bande 2 | 2 | 2 | 2 | 0,25 à 6 | écarts-types | Deuxième bande, doit rester plus large que la première. |
| `band_3` | Bande 3 | 3 | 3 | 3 | 0,25 à 8 | écarts-types | Troisième bande, doit rester plus large que la deuxième. |
| `anchor_1` | Ancrage 1 | aucun | aucun | aucun | — | heure, annonce ou pivot | Heure New York, dernière annonce reçue, ou dernier pivot confirmé par deux barres. Un pivot ne sert qu'à partir de sa confirmation. Affichage seulement. |
| `anchor_2` | Ancrage 2 | aucun | aucun | aucun | — | heure, annonce ou pivot | Second ancrage indépendant. Choisi après coup, il reste hors des règles d'entrée et des tests hors échantillon. |

## Volume Profile

| Paramètre | Libellé | MES | MNQ | MGC | Bornes | Unité | Aide |
|---|---|---|---|---|---|---|---|
| `profile_row_ticks` | Ticks par rangée de profil | 4 | 8 | 5 | 1 à 100 | ticks | Largeur d'une rangée du profil de volume, alignée sur le prix zéro. |
| `value_area_pct` | Zone de valeur | 70 | 70 | 70 | 50 à 95 | % du volume | Part du volume contenue entre VAL et VAH. Formule : `Extension depuis le POC vers la rangée voisine la plus échangée`. |
| `composite_sessions` | Séances du composite | 5 | 5 | 5 | 2 à 20 | séances | Nombre de séances closes réunies dans le profil composite, affiché pour le contexte. |
| `nodes_enabled` | Afficher HVN et LVN | non | non | non | — | — | Maxima locaux au-dessus du 80e percentile, minima sous le 20e, après lissage sur 3 rangées. Sans poids dans le score. |

## CVD

| Paramètre | Libellé | MES | MNQ | MGC | Bornes | Unité | Aide |
|---|---|---|---|---|---|---|---|
| `d3_min` | Seuil D3 | 0,1 | 0,12 | 0,1 | 0,01 à 0,9 | ratio | Pression nette des trois dernières minutes closes. Formule : `D3 = somme(deltas 3 min) / somme(volumes classés 3 min)`. Préchauffage : 3 minutes closes. |
| `coverage_min` | Couverture minimale du delta | 90 | 90 | 90 | 50 à 100 | % du volume | Part du volume dont l'agresseur est connu, exigée sur chaque barre utilisée. |
| `divergence_enabled` | Annoter les divergences | oui | oui | oui | — | — | Annotation seulement : sans effet sur le score ni sur les entrées. |
| `divergence_window` | Fenêtre des divergences | 30 | 30 | 30 | 6 à 120 | barres 1 min | Écart maximal entre les deux pivots comparés. |

## Footprint

| Paramètre | Libellé | MES | MNQ | MGC | Bornes | Unité | Aide |
|---|---|---|---|---|---|---|---|
| `fp_row_ticks` | Ticks par rangée Footprint | 1 | 4 | 2 | 1 à 50 | ticks | Regroupe les prix du Footprint. Une rangée plus large lisse les déséquilibres. |
| `fp_ratio` | Ratio de déséquilibre diagonal | 3 | 3 | 3 | 1,5 à 6 | x | Achats en p contre ventes juste en dessous ; ventes en p contre achats juste au-dessus. Formule : `achats[p] / ventes[p-1] >= seuil`. |
| `fp_min_dominant` | Volume dominant minimal par rangée | 10 | 8 | 3 | 1 à 10000 | contrats | Volume agressif minimal du côté dominant pour qu'un déséquilibre soit retenu. |
| `fp_stack` | Rangées consécutives pour un empilement | 3 | 3 | 3 | 2 à 5 | rangées | Nombre de rangées voisines déséquilibrées dans le même sens. |
| `exhaust_pct` | Épuisement : volume restant à l'extrême | 25 | 25 | 25 | 1 à 90 | % de la moyenne voisine | Au sommet d'une barre close sous sa rangée haute, les achats agressifs se tarissent ; au creux, ce sont les ventes. Information facultative, sans effet sur le score ni sur les entrées. Formule : `achats de la rangée haute <= seuil x moyenne des 3 rangées dessous`. |
| `absorption_delta` | Delta relatif d'absorption | 0,25 | 0,25 | 0,25 | 0,05 à 0,9 | ratio | Delta relatif contraire à partir duquel une absorption est possible près d'un niveau connu. Formule : `D <= -seuil et clôture dans le tiers supérieur (achat)`. |
| `absorption_pctile` | Percentile de volume d'absorption | 80 | 80 | 80 | 50 à 99 | percentile | Comparé aux 30 barres closes précédentes. Préchauffage : 30 barres closes. |

## RVOL

| Paramètre | Libellé | MES | MNQ | MGC | Bornes | Unité | Aide |
|---|---|---|---|---|---|---|---|
| `rvol_sessions` | Séances de référence | 20 | 20 | 20 | 10 à 60 | séances | Séances comparables précédant le jour courant (minimum 10). Formule : `volume du créneau / moyenne du même créneau`. Préchauffage : 10 séances. |
| `rvol_min` | RVOL minimum de la barre d'entrée | 1,1 | 1,2 | 1,15 | 0,1 à 10 | x | La minute de confirmation doit dépasser ce multiple du volume habituel du créneau. Le volume ne donne jamais le sens. |
| `rvol_cum_min` | RVOL cumulé minimum de continuation | 1,05 | 1,1 | 1,05 | 0,1 à 10 | x | Activité cumulée exigée pour laisser courir une position hybride après TP1. |

## ATR

| Paramètre | Libellé | MES | MNQ | MGC | Bornes | Unité | Aide |
|---|---|---|---|---|---|---|---|
| `atr_period` | Période ATR (Wilder) | 14 | 14 | 14 | 5 à 50 | barres | Mesure l'amplitude, jamais le sens. Formule : `ATR[t] = ((n-1)·ATR[t-1] + TR[t]) / n`. Préchauffage : n barres. |

## Stratégie

| Paramètre | Libellé | MES | MNQ | MGC | Bornes | Unité | Aide |
|---|---|---|---|---|---|---|---|
| `enabled` | Négocier cet actif | oui | oui | oui | — | — | Non : l'actif reste analysé et affiché, mais le bot n'y place aucun ordre simulé. |
| `strategy_a` | Stratégie A : retour au VWAP en tendance | oui | oui | oui | — | — | Tendance du VWAP, retour du prix sur le VWAP près d'un niveau de la veille, puis pression confirmée. |
| `strategy_b` | Stratégie B : cassure et nouveau test | non | non | non | — | — | Sortie de la plage initiale avec volume, puis retour testé sur cette plage. Un seul essai par niveau et par séance. |
| `strategy_a_intra` | Variante A intrabougie | non | non | non | — | — | Expérience distincte : les confirmations de A sont évaluées à chaque transaction, sans attendre la clôture. Réservée aux historiques tick par tick signés. À comparer au laboratoire, jamais à mélanger avec A. |
| `allow_long` | Autoriser les achats | oui | oui | oui | — | — | Autorise les signaux acheteurs. |
| `allow_short` | Autoriser les ventes à découvert | oui | oui | oui | — | — | Autorise les signaux vendeurs, miroir exact des achats. |
| `zone_tol_atr` | Tolérance de zone | 0,15 | 0,15 | 0,15 | 0,01 à 1 | ATR 5 min | Demi-largeur de la zone de contact autour du VWAP, figée au premier contact. Formule : `T = max(2 ticks, k·ATR5), arrondi au tick supérieur`. |
| `zone_tol_min` | Tolérance minimale | 2 | 2 | 2 | 1 à 50 | ticks | Plancher de la demi-largeur de zone. |
| `level_dist_atr` | Distance maximale au niveau de la veille | 0,5 | 0,5 | 0,5 | 0,05 à 5 | ATR 5 min | POC, VAH ou VAL de la veille doit être proche du VWAP. |
| `confirm_bars` | Minutes de confirmation après contact | 2 | 2 | 2 | 0 à 10 | barres 1 min | Nombre de minutes closes accordées après la barre de contact. |
| `entry_valid_min` | Validité de l'ordre stop d'entrée | 2 | 2 | 2 | 1 à 15 | minutes | Durée de vie de l'ordre stop d'entrée. Expiré, il ne revient jamais. |
| `stop_margin` | Marge du stop | 1 | 2 | 2 | 0 à 50 | ticks | Distance ajoutée au-delà du creux ou du sommet de la séquence. |
| `stop_min_atr1` | Stop minimal | 0,5 | 0,5 | 0,5 | 0 à 5 | ATR 1 min | Évite un stop plus serré que le bruit d'une minute. Appliqué avant le calcul de la quantité. |
| `stop_max_atr5` | Stop maximal | 1,5 | 1,5 | 1,5 | 0,1 à 10 | ATR 5 min | Au-delà, l'entrée est refusée. |
| `space_min_r` | Espace minimal avant le prochain niveau | 1 | 1 | 1 | 0 à 5 | R | Distance minimale jusqu'au prochain niveau connu, en multiples du risque de prix. |
| `space_unknown_reject` | Refuser si l'espace n'est pas mesurable | non | non | non | — | — | Variante à tester : refuse l'entrée quand aucun niveau connu ne se trouve devant. |
| `b_range_min` | B : durée de la plage initiale | 15 | 15 | 15 | 5 à 60 | minutes | Durée de la plage initiale dont le haut et le bas sont figés. |
| `b_rvol5` | B : RVOL minimal du créneau 5 min | 1,5 | 1,5 | 1,5 | 0,1 à 10 | x | Activité exigée sur la barre 5 min de cassure. |
| `b_retest_min` | B : délai du nouveau test | 5 | 5 | 5 | 1 à 30 | minutes | Temps accordé au prix pour revenir tester le niveau cassé. |

## Sorties

| Paramètre | Libellé | MES | MNQ | MGC | Bornes | Unité | Aide |
|---|---|---|---|---|---|---|---|
| `exit_mode` | Gestion de sortie | hybrid | hybrid | hybrid | scalping / day / hybrid | — | Scalping : sortie courte. Day trading : objectif lointain et stop suiveur. Hybride : allègements puis reliquat. |
| `scalp_tp_r` | Scalping : objectif | 1 | 1 | 1 | 0,2 à 10 | R | Objectif unique, en multiples du risque de prix initial. |
| `scalp_time_min` | Scalping : durée maximale | 8 | 8 | 8 | 1 à 120 | minutes | Sortie au bout de ce délai après la première exécution. Vaut aussi pour l'hybride avant TP1. |
| `day_tp_r` | Day trading : objectif | 3 | 3 | 3 | 0,5 à 20 | R | Objectif final de la gestion day trading. |
| `trail_start_r` | Activation du stop suiveur | 1,5 | 1,5 | 1,5 | 0,1 à 10 | R | Gain observé à partir duquel le stop suit le prix. |
| `trail_atr5` | Distance du stop suiveur | 1,5 | 1,5 | 1,5 | 0,1 à 10 | ATR 5 min | Écart entre le sommet (ou le creux) atteint et le stop suiveur. Le stop ne recule jamais. Formule : `achat : max(stop, sommet - k·ATR5) ; jamais de recul`. |
| `hyb_tp1_r` | Hybride : TP1 | 1 | 1 | 1 | 0,2 à 10 | R | Premier allègement, environ 50 % de la quantité. |
| `hyb_tp2_r` | Hybride : TP2 | 2 | 2 | 2 | 0,3 à 15 | R | Deuxième allègement, environ 25 % de la quantité. |
| `hyb_tp3_r` | Hybride : TP3 | 5 | 5 | 5 | 0,5 à 30 | R | Objectif du reliquat, avec stop suiveur. |
| `hyb_single` | Hybride avec 1 contrat | scalp | scalp | scalp | scalp / conditional | — | scalp : sortie intégrale à TP1 (hybride réduit à un scalp). conditional : à TP1, tout sort ou tout continue selon les conditions, sans fractionnement. |

## Qualité des données

| Paramètre | Libellé | MES | MNQ | MGC | Bornes | Unité | Aide |
|---|---|---|---|---|---|---|---|
| `spread_max` | Spread maximal | 1 | 2 | 3 | 1 à 100 | ticks | Au-delà, l'entrée est refusée. Les sorties ne dépendent jamais de ce filtre. |
| `quote_max_age` | Âge maximal des cotations | 2 | 2 | 2 | 0,1 à 60 | secondes | Une cotation plus ancienne n'autorise ni entrée ni exécution simulée. |
| `feed_alert` | Alerte de connexion | 5 | 5 | 5 | 1 à 120 | secondes | Silence du flux à partir duquel la donnée est dite périmée. |
| `allow_estimated` | Autoriser les agresseurs estimés (expérience) | non | non | non | — | — | Niveau B : transactions non signées classées par la cotation. Toujours étiqueté comme estimation. |

## Exécution

| Paramètre | Libellé | MES | MNQ | MGC | Bornes | Unité | Aide |
|---|---|---|---|---|---|---|---|
| `slippage` | Glissement par ordre agressif | 1 | 2 | 1 | 0 à 50 | ticks | Dégradation ajoutée au prix de chaque ordre agressif, en plus du spread déjà payé. |
| `fee_side_cents` | Frais simulés par côté et contrat | 100 | 100 | 100 | 0 à 5000 | cents USD | Hypothèse de calcul du résultat net. Aucune somme n'est à payer. |
| `latency_ms` | Délai d'exécution simulé | 150 | 150 | 150 | 0 à 5000 | ms | Temps entre la décision et la prise en compte de l'ordre simulé. |
| `costs_confirmed` | Frais et marge vérifiés chez votre courtier | non | non | non | — | — | À cocher après avoir saisi vos frais complets et votre marge réels. Sinon, tout test sur données importées est étiqueté « coûts supposés », donc non représentatif d'un compte. |
| `margin_cents` | Marge fictive par contrat | 300000 | 300000 | 300000 | 0 à 1e+07 | cents USD | Marge de démonstration, sans rapport avec un tarif de courtier. |

## Risque

| Paramètre | Libellé | MES | MNQ | MGC | Bornes | Unité | Aide |
|---|---|---|---|---|---|---|---|
| `start_equity_cents` | Solde virtuel initial | 5e+06 | 5e+06 | 5e+06 | 10000 à 1e+12 | cents USD | Montant fictif. Aucun versement. Commun aux trois actifs. |
| `risk_trade_pct` | Risque par trade | 0,2 | 0,2 | 0,2 | 0,01 à 5 | % des fonds propres de début de séance | Perte maximale visée par trade. Fixe le nombre de contrats. Commun aux trois actifs. |
| `risk_open_pct` | Risque ouvert global | 0,4 | 0,4 | 0,4 | 0,01 à 10 | % | Plafond du risque cumulé des positions et des ordres en attente. Commun aux trois actifs. |
| `daily_loss_pct` | Perte journalière maximale | 0,8 | 0,8 | 0,8 | 0,05 à 20 | % | Réalisé net et latent compris. Au seuil : entrées bloquées et clôture demandée jusqu'au lendemain. Commun aux trois actifs. |
| `max_entries_day` | Entrées par jour, total | 6 | 6 | 6 | 1 à 100 | entrées | Nombre maximal d'entrées exécutées par journée de risque, tous actifs réunis. Commun aux trois actifs. |
| `max_entries_inst` | Entrées par jour et par actif | 3 | 3 | 3 | 1 à 50 | entrées | Nombre maximal d'entrées exécutées par journée sur cet actif. |
| `max_positions` | Positions simultanées | 2 | 2 | 2 | 1 à 3 | positions | Positions et intentions simultanées, tous actifs réunis. Commun aux trois actifs. |
| `max_contracts` | Contrats maximum | 4 | 4 | 4 | 1 à 100 | contrats | Plafond de contrats sur l'actif, même si le budget en permet plus. |
| `loss_pause_min` | Pause après un trade perdant | 10 | 10 | 10 | 0 à 240 | minutes | Aucune entrée sur l'actif pendant ce délai après un trade perdant. |
| `max_consec_losses` | Pertes consécutives avant blocage | 3 | 3 | 3 | 1 à 20 | trades | Série de pertes du portefeuille qui bloque les entrées jusqu'à la séance suivante. Commun aux trois actifs. |
| `group_exclusive` | Une seule exposition MES + MNQ | oui | oui | oui | — | — | Le groupe Indices US partage une limite commune, quel que soit le sens. Commun aux trois actifs. |

## Filtre macro

| Paramètre | Libellé | MES | MNQ | MGC | Bornes | Unité | Aide |
|---|---|---|---|---|---|---|---|
| `macro_filter` | Filtre macroéconomique | strict | strict | strict | off / calendar / strict | — | strict : attend la réception réelle ; calendar : horaires seuls ; off : comparaison. |
| `macro_major_before` | CPI / PCE / emploi : suspension avant | 10 | 10 | 10 | 0 à 120 | minutes | Suspend les nouvelles entrées avant un CPI, un Core PCE ou un rapport sur l'emploi. |
| `macro_major_after` | CPI / PCE / emploi : reprise après | 10 | 10 | 10 | 0 à 240 | minutes | Délai de prudence après la réception effective. |
| `macro_fomc_before` | FOMC : suspension avant | 15 | 15 | 15 | 0 à 120 | minutes | Suspend les nouvelles entrées avant une décision du FOMC. |
| `macro_fomc_after` | FOMC sans conférence : reprise après | 20 | 20 | 20 | 0 à 240 | minutes | Délai après le communiqué quand aucune conférence n'est prévue. |
| `macro_fomc_conf_after` | FOMC : après la fin de la conférence | 15 | 15 | 15 | 0 à 240 | minutes | Délai après la fin confirmée de la conférence de presse. |
| `macro_high_before` | Autres annonces élevées : avant | 5 | 5 | 5 | 0 à 120 | minutes | Suspend les nouvelles entrées avant les autres annonces d'importance élevée. |
| `macro_high_after` | Autres annonces élevées : après | 5 | 5 | 5 | 0 à 240 | minutes | Délai de prudence après ces annonces. |
| `macro_flat_before` | Variante : clôture préventive | non | non | non | — | — | Ferme les positions au début d'une suspension. À comparer en laboratoire. |
| `macro_spread_ok_s` | Spread conforme avant reprise | 30 | 30 | 30 | 0 à 600 | secondes | Durée pendant laquelle le spread doit rester conforme après une suspension. |
| `macro_approx` | Horaire approximatif : marge ajoutée | 15 | 15 | 15 | 0 à 120 | minutes | Ajoutée avant et après une annonce dont la source ne garantit pas l'heure. Quand seule la date est connue, les entrées restent suspendues jusqu'à la réception ou une levée manuelle. |
| `macro_add` | Annonces ajoutées au filtre | aucun | aucun | aucun | — | familles ou mots du titre, séparés par des virgules | Une annonce secondaire citée ici suspend les entrées de cet actif comme une annonce élevée. Exemple : STOCKS, pétrole. Vide par défaut. |
| `macro_skip` | Annonces retirées du filtre | aucun | aucun | aucun | — | familles ou mots du titre, séparés par des virgules | Une annonce citée ici ne suspend plus les entrées de cet actif, même majeure. À réserver aux comparaisons. Vide par défaut. |

## Analyse

| Paramètre | Libellé | MES | MNQ | MGC | Bornes | Unité | Aide |
|---|---|---|---|---|---|---|---|
| `horizon_scalp` | Horizon court : durée projetée | 5 | 5 | 5 | 1 à 15 | minutes | Période que l'analyse cherche à prévoir en scalping. Les barres lues ne changent pas. Toute modification impose de revalider les probabilités. Commun aux trois actifs. |
| `horizon_day` | Horizon long : durée projetée | 30 | 30 | 30 | 16 à 120 | minutes | Période que l'analyse cherche à prévoir en day trading. Les barres lues ne changent pas. Toute modification impose de revalider les probabilités. Commun aux trois actifs. |
| `w5_v` | 5 min : poids VWAP | 0,3 | 0,3 | 0,3 | 0 à 1 | — | Part de la composante VWAP. Les trois poids 5 min totalisent 1. |
| `w5_p` | 5 min : poids Volume Profile | 0,2 | 0,2 | 0,2 | 0 à 1 | — | Part de la composante Volume Profile. |
| `w5_f` | 5 min : poids Flux (CVD + Footprint) | 0,5 | 0,5 | 0,5 | 0 à 1 | — | Part du flux : CVD et Footprint réunis, car ils lisent les mêmes transactions. |
| `w30_v` | 30 min : poids VWAP | 0,45 | 0,45 | 0,45 | 0 à 1 | — | Part de la composante VWAP. Les trois poids 30 min totalisent 1. |
| `w30_p` | 30 min : poids Volume Profile | 0,3 | 0,3 | 0,3 | 0 à 1 | — | Part de la composante Volume Profile. |
| `w30_f` | 30 min : poids Flux (CVD + Footprint) | 0,25 | 0,25 | 0,25 | 0 à 1 | — | Part du flux : CVD et Footprint réunis. |
| `range_flow` | Range : flux maximal | 0,25 | 0,25 | 0,25 | 0 à 1 | sans unité | En dessous de cette pression, le flux compte comme équilibré. Formule : `R3 = 1 si \|C\| et \|F\| <= seuil`. |
| `undecided_gap` | Écart d'indécision | 0,1 | 0,1 | 0,1 | 0 à 1 | part | Écart minimal entre les deux meilleurs scénarios. |
| `band5_atr` | 5 min : demi-bande de range | 0,5 | 0,5 | 0,5 | 0,05 à 5 | ATR 5 min | Largeur de la zone neutre autour du prix de départ, à 5 minutes. Formule : `b5 = max(2 ticks, k·ATR5)`. |
| `band30_atr` | 30 min : demi-bande de range | 0,75 | 0,75 | 0,75 | 0,05 à 5 | ATR 15 min | Largeur de la zone neutre autour du prix de départ, à 30 minutes. Formule : `b30 = max(2 ticks, k·ATR15)`. |
| `model_validity` | Validité d'un modèle calibré | 30 | 30 | 30 | 1 à 250 | séances | Au-delà, les probabilités disparaissent jusqu'à une nouvelle validation. Commun aux trois actifs. |
| `model_min_sessions` | Modèles : séances de test exigées | 60 | 60 | 60 | 20 à 500 | séances | À fixer avant d'examiner un test final, jamais après. Toute modification invalide les modèles déjà validés. Commun aux trois actifs. |
| `model_min_obs` | Modèles : observations de test exigées | 300 | 300 | 300 | 100 à 20000 | observations | Fenêtres de prévision sans chevauchement, par actif et horizon. À fixer avant d'examiner un test final. Commun aux trois actifs. |
| `model_min_class` | Modèles : cas exigés pour chaque scénario | 30 | 30 | 30 | 10 à 2000 | cas | Nombre minimal de hausses, de baisses et de ranges observés dans le test final. À fixer avant de l'examiner. Commun aux trois actifs. |
| `model_max_ece` | Modèles : écart de calibration admis | 0,08 | 0,08 | 0,08 | 0,01 à 0,2 | écart moyen | Écart moyen toléré entre probabilité prévue et fréquence observée, sur cinq tranches. À fixer avant d'examiner un test final. Commun aux trois actifs. |
| `model_min_bin` | Modèles : cas exigés dans la tranche affichée | 30 | 30 | 30 | 10 à 2000 | cas | En dessous, la probabilité du scénario dominant n'est pas affichée pour cette analyse. Commun aux trois actifs. |

## GEX

| Paramètre | Libellé | MES | MNQ | MGC | Bornes | Unité | Aide |
|---|---|---|---|---|---|---|---|
| `gex_strike_s` | Recalcul des expositions | 5 | 5 | 5 | 1 à 300 | secondes | Fréquence de calcul des expositions. Elle ne rajeunit pas les données d'entrée. Commun aux trois actifs. |
| `gex_level_s` | Recalcul des niveaux | 10 | 10 | 10 | 1 à 600 | secondes | Fréquence de calcul des murs et du Gamma Flip. Commun aux trois actifs. |
| `gex_flip_range` | Plage de recherche du Gamma Flip | 5 | 5 | 5 | 0,5 à 20 | % autour du prix | Plage de prix explorée de part et d'autre du sous-jacent. Commun aux trois actifs. |
| `gex_age_under` | Âge maximal du sous-jacent | 2 | 2 | 2 | 0,1 à 600 | secondes | Au-delà, le GEX reste informatif. Commun aux trois actifs. |
| `gex_age_vol` | Âge maximal des volatilités ou gammas | 30 | 30 | 30 | 1 à 3600 | secondes | Au-delà, le GEX reste informatif. Commun aux trois actifs. |
| `gex_age_net` | Âge maximal des positions nettes | 60 | 60 | 60 | 1 à 86400 | secondes | Au-delà, le GEX reste informatif. Commun aux trois actifs. |
| `gex_coverage` | Couverture minimale de l'open interest | 95 | 95 | 95 | 10 à 100 | % | Part de l'open interest de l'univers dont le gamma est exploitable. Commun aux trois actifs. |
