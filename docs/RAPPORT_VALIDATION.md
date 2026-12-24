# Rapport de validation

> Écrit par `python scripts/rapport.py` à partir d'une exécution réelle. Un échec ou un test non exécuté y figure tel quel.

MACROFLOW, 24/12/2026 10:07. 4 cœurs, x86_64, Linux (Ubuntu 24.04), Python 3.12.3. Durée : 138 s.

**98 tests réussis, 0 en échec, 0 non exécutés.**

## Exécutions

| Système | Date | Python | Réussis | Échecs | Non exécutés |
|---|---|---|---|---|---|
| Windows 10 émulé par Wine 9.0 | 24/12/2026 10:04 | 3.12.10 | 95 | 0 | 3 |
| Linux (Ubuntu 24.04) | 24/12/2026 10:07 | 3.12.3 | 98 | 0 | 0 |

Non exécutés, Windows 10 émulé par Wine 9.0 : Node.js et Playwright absents : installez-les pour ce test (npm install playwright).

## Les 40 assertions obligatoires

| N° | Ce qui est vérifié | Test | Durée s | Résultat |
|---|---|---|---|---|
| 01 | VWAP 101,60 et variance 0,44 ; remise à zéro et dénominateur nul | `test_01_10_calculs.py` test_01_vwap_variance_remise_a_zero | 0,0 | réussi |
| 02 | Delta +40, D 0,40, couverture 83,33 % ; blocage strict à 90 % | `test_01_10_calculs.py` test_02_delta_couverture_et_blocage_strict | 0,5 | réussi |
| 03 | RVOL 1,50 ; le volume du lendemain ne change rien | `test_01_10_calculs.py` test_03_rvol_sans_futur | 0,2 | réussi |
| 04 | ATR 29/14 ; gap | `test_01_10_calculs.py` test_04_atr_wilder_et_gap | 0,0 | réussi |
| 05 | POC 102, VAL 101, VAH 103 ; règle d'égalité | `test_01_10_calculs.py` test_05_profil_egalite | 0,0 | réussi |
| 06 | Empilement de trois diagonales ; disparition avec un dénominateur nul | `test_01_10_calculs.py` test_06_footprint_empilement | 0,0 | réussi |
| 07 | 8 ticks : 10, 4 et 8 USD, dans les deux sens | `test_01_10_calculs.py` test_07_valeur_des_ticks | 0,0 | réussi |
| 08 | Risque unitaire 14,50 USD ; 2 contrats pour 40 USD, aucun pour 14 USD | `test_01_10_calculs.py` test_08_risque_unitaire_et_quantite | 0,0 | réussi |
| 09 | Sorties 2/1/1 : 2,25 fois le risque ; aucun reliquat ni fraction | `test_01_10_calculs.py` test_09_repartition_des_lots | 0,3 | réussi |
| 10 | Miroir achat / vente ; barre inachevée ; stop suiveur sans recul | `test_01_10_calculs.py` test_10_miroir_barre_inachevee_et_stop_suiveur | 5,4 | réussi |
| 11 | Aucune fuite du futur ; frontières de barres, jours fériés, changement d'heure, échéance MGC | `test_11_19_moteur.py` test_11_causalite_frontieres_calendrier_echeances | 1,3 | réussi |
| 12 | Doublon sans effet ; reprise après exécution partielle ; double arrêt d'urgence ; rejet d'un ordre invalide | `test_11_19_moteur.py` test_12_doublon_panne_partielle_arret_urgence, `test_11_19_moteur.py` test_12_rejet_d_un_ordre_invalide | 4,8 | réussi |
| 13 | Limite du groupe MES + MNQ ; perte journalière conservée après redémarrage | `test_11_19_moteur.py` test_13_groupe_indices_et_limite_journaliere | 0,4 | réussi |
| 14 | OHLCV seul : pas de Footprint, refus expliqué ; source retardée étiquetée | `test_11_19_moteur.py` test_14_ohlcv_sans_footprint_et_source_retardee | 1,4 | réussi |
| 15 | Même replay à toute vitesse ; journal et portefeuille au centime | `test_11_19_moteur.py` test_15_meme_replay_a_toute_vitesse | 2,1 | réussi |
| 16 | Parcours complet dans un navigateur, vues compactes, persistance, export | `test_16_navigateur.py` test_16_guide_navigateur, `test_16_navigateur.py` test_16_parcours_navigateur, `test_16_navigateur.py` test_16_imports_navigateur | 129,7 | réussi |
| 17 | Transactions comptées une seule fois ; navigateur lent sans effet | `test_11_19_moteur.py` test_17_volumes_comptes_une_fois_et_navigateur_lent | 8,4 | réussi |
| 18 | Coupure, rattrapage, doublons ; protections actives, aucun ordre rétroactif | `test_11_19_moteur.py` test_18_coupure_rattrapage | 4,8 | réussi |
| 19 | Démo complète sans clé ni compte ; rien n'est dit « en direct » | `test_11_19_moteur.py` test_19_demo_sans_cle_ni_direct | 0,9 | réussi |
| 20 | Annonce de 08:30 en semaine de décalage d'heure ; retard de deux minutes ; position MGC protégée | `test_20_27_macro_sources.py` test_20_annonce_semaine_de_decalage | 0,1 | réussi |
| 21 | Surprise +0,1 point figée ; prévision tardive et révision sans effet ; N/D sans consensus | `test_20_27_macro_sources.py` test_21_consensus_surprise_revision | 0,0 | réussi |
| 22 | Annonces simultanées, annulation, report, conférence prolongée | `test_20_27_macro_sources.py` test_22_fusion_annulation_report_conference | 6,9 | réussi |
| 23 | Réaction à 1 s : N/D sur données minute ; heure officielle et réception distinctes | `test_20_27_macro_sources.py` test_23_reaction_resolution_et_futur | 0,4 | réussi |
| 24 | Rapport de charge : p50, p95, p99, pertes, files, dérive d'horloge | `test_20_27_macro_sources.py` test_24_rapport_de_charge | 5,7 | réussi |
| 25 | Réseau coupé : scénarios, macro fictive, comparaison et export | `test_20_27_macro_sources.py` test_25_tout_hors_ligne | 4,6 | réussi |
| 26 | Quota, HTTP 429, conditions changées ; décodage BLS, Fed et Trésor | `test_20_27_macro_sources.py` test_26_quota_429_conditions_et_decodeurs | 0,0 | réussi |
| 27 | Audit des dépendances, des domaines et des coûts | `test_20_27_macro_sources.py` test_27_audit_dependances_domaines_couts | 0,8 | réussi |
| 28 | « Analyser maintenant » : 3 actifs × 2 horizons, six fiches, aucun ordre, double clic | `test_28_34_analyse.py` test_28_un_clic | 0,6 | réussi |
| 29 | Scores 16 / 16 / 68 ; indécision ; symétrie ; total de 100 | `test_28_34_analyse.py` test_29_scores_controles | 0,0 | réussi |
| 30 | Classes hausse, baisse et range ; bornes incluses ; rapport initial figé | `test_28_34_analyse.py` test_30_resultat_et_futur | 0,5 | réussi |
| 31 | Données manquantes : N/D ; aucun pourcentage sans modèle valable | `test_28_34_analyse.py` test_31_donnees_manquantes_et_mode_probabilites | 1,3 | réussi |
| 32 | Délai global de 20 s ; réponse tardive ignorée ; 30 lancements mesurés | `test_28_34_analyse.py` test_32_delai_global_de_vingt_secondes | 23,4 | réussi |
| 33 | Entraînement, calibration et test chronologiques ; refus d'un modèle moins bon | `test_28_34_analyse.py` test_33_entrainement_calibration_selection | 2,3 | réussi |
| 34 | Effet des paramètres de chaque famille ; annonce prioritaire ; horizon hors séance | `test_28_34_analyse.py` test_34_parametres_horizons_et_verrou | 11,9 | réussi |
| 35 | GEX désactivé par défaut ; ON puis OFF sans effet ; aucune lecture en mode OFF | `test_35_40_gex.py` test_35_desactive_par_defaut | 1,1 | réussi |
| 36 | Chaîne absente, ancienne ou incomplète : motif propre à chaque actif | `test_35_40_gex.py` test_36_chaines_absente_ancienne_incomplete | 1,1 | réussi |
| 37 | GEX brut 1 000 USD et net −200 USD ; N/D sans position nette ; put acheté positif | `test_35_40_gex.py` test_37_exposition_brute_et_nette | 0,0 | réussi |
| 38 | Gamma Flip : une, plusieurs ou aucune racine ; aucun rajeunissement des entrées | `test_35_40_gex.py` test_38_gamma_flip_et_temps | 0,4 | réussi |
| 39 | Sélection entre les deux modèles ; apport non démontré ; horizons indépendants | `test_35_40_gex.py` test_39_selection_des_modeles | 2,4 | réussi |
| 40 | Désactivation pendant une analyse lente ; exports ; aucun effet sur les ordres | `test_35_40_gex.py` test_40_desactivation_pendant_une_analyse_lente | 3,3 | réussi |

Assertions réussies : 40 sur 40.

## Contrôles supplémentaires

| Ce qui est vérifié | Test | Cas | Durée s | Résultat |
|---|---|---|---|---|
| Chaque scénario passe par le vrai moteur ; le générateur n'écrit aucune décision. | `test_11_19_moteur.py` test_scenarios_nommes | 9 | 10,4 | réussi |
| Une hypothèse manuelle donne un net et un Flip supposés, sans changer ni la chaîne, ni les niveaux, ni l'analyse, ni les ordres. | `test_35_40_gex.py` test_bac_a_sable_isole | 1 | 0,9 | réussi |
| Niveau B : côtés estimés contre les cotations antérieures ; des codes acheteur et vendeur inversés sont détectés. | `test_50_complements.py` test_agresseurs_estimes_et_codes_inverses | 1 | 0,0 | réussi |
| Alertes à 30, 10 et 1 minute, puis à la réception du chiffre. | `test_50_complements.py` test_alertes_locales | 1 | 0,4 | réussi |
| VWAP ancré sur une heure, une annonce ou un pivot, jamais avant la confirmation de ce pivot. | `test_50_complements.py` test_ancrages_evenement_et_pivot | 1 | 3,4 | réussi |
| Arrêt du serveur en position, puis redémarrage : heure, position, protection et journal retrouvés. | `test_50_complements.py` test_arret_du_programme_et_reprise | 1 | 1,5 | réussi |
| Volume dominant deux séances de suite : passage à plat, historique propre à la nouvelle échéance. | `test_50_complements.py` test_changement_d_echeance_dans_un_jeu | 1 | 3,2 | réussi |
| Lecture d'un fichier qui grandit, sans doublon, puis reprise au point de contrôle. | `test_50_complements.py` test_fichier_continu_et_reprise | 1 | 2,0 | réussi |
| Exporter, importer puis rejouer donne exactement les mêmes décisions, exécutions et soldes. | `test_50_complements.py` test_import_niveau_a_identique_au_moteur_direct | 1 | 11,1 | réussi |
| Coupure, messages perdus, spread élargi, cotations figées et saut de prix : effet attendu, protections conservées. | `test_50_complements.py` test_incidents_simules | 5 | 4,9 | réussi |
| Observation : aucun ordre. Assisté : confirmation obligatoire, proposition périmée refusée. | `test_50_complements.py` test_mode_assiste_et_observation | 1 | 1,6 | réussi |
| Seuil de décision au cycle suivant ; réglage structurel recalculé ; passé et trade ouvert intacts. | `test_50_complements.py` test_reglages_a_chaud | 1 | 2,5 | réussi |
| Retour arrière puis relecture : mêmes décisions, exécutions et soldes. | `test_50_complements.py` test_retour_arriere_puis_relecture_identiques | 1 | 1,4 | réussi |
| Stratégie B sur cassure et nouveau test ; un actif désactivé est analysé sans être négocié. | `test_50_complements.py` test_strategie_b_et_actif_non_negocie | 1 | 8,6 | réussi |
| Distincte, désactivée par défaut, déterministe et sans donnée postérieure à la transaction reçue. | `test_50_complements.py` test_variante_intrabougie | 1 | 4,9 | réussi |
| Transactions corrigées ou annulées : vue observée et vue corrigée conservées séparément. | `test_50_complements.py` test_versions_observee_et_corrigee | 1 | 0,2 | réussi |
| Flux interrompu ou donnée périmée : aucun nouveau score, l'ancien résultat reste daté. | `test_60_analyses_et_etudes.py` test_actualisation_impossible | 1 | 0,8 | réussi |
| Canaux market, macro, risk et health distincts ; progression de l'analyse sur son propre canal. | `test_60_analyses_et_etudes.py` test_canaux_separes_et_analyse_en_direct | 1 | 0,9 | réussi |
| Un modèle dont les prévisions réalisées se dégradent est suspendu. | `test_60_analyses_et_etudes.py` test_derive_des_modeles | 1 | 0,0 | réussi |
| Étude avec et sans filtre macro ; réactions regroupées par famille d'annonce et signe de surprise. | `test_60_analyses_et_etudes.py` test_etude_macro_et_reactions | 1 | 40,2 | réussi |
| Avec des données déclarées réelles, signées, à jour et deux modèles validés : trois colonnes, écarts en points, total 100 %. | `test_60_analyses_et_etudes.py` test_gex_integre_de_bout_en_bout | 1 | 15,3 | réussi |
| Relevés d'options successifs : chaque instant n'utilise que ce qui était disponible ; cadences des strikes et des niveaux. | `test_60_analyses_et_etudes.py` test_gex_releves_successifs_et_cadences | 1 | 0,7 | réussi |
| Calendrier historique attaché à un jeu : utilisé par ce replay et par lui seul. | `test_60_analyses_et_etudes.py` test_macro_csv_attachee_a_un_jeu | 1 | 18,1 | réussi |
| La chaîne complète tourne, puis refuse : une démonstration ne valide aucune probabilité. | `test_60_analyses_et_etudes.py` test_modele_enrichi_sur_donnees_fictives | 1 | 9,3 | réussi |
| Optimisation sur développement et validation ; test final ouvert une seule fois. | `test_60_analyses_et_etudes.py` test_optimisation_puis_ouverture_unique | 1 | 44,8 | réussi |
| Séries au modèle CSV et tableau au format du BEA ; lignes invalides citées. | `test_60_analyses_et_etudes.py` test_series_importees | 1 | 0,2 | réussi |
| Validation glissante placée avant le test final ; profondeur insuffisante signalée. | `test_60_analyses_et_etudes.py` test_validation_glissante_et_test_final_scelle | 1 | 20,3 | réussi |
| Bougies, calendrier, séries et chaîne d'options fournis dans samples/ : tous importables. | `test_70_exemples.py` test_autres_exemples | 1 | 0,4 | réussi |
| Fichier de flux continu fourni : lu en entier, dans l'ordre, sans erreur. | `test_70_exemples.py` test_flux_exemple | 1 | 0,0 | réussi |
| Jeu long de 13 séances : importé, rejoué, avec des trades. | `test_70_exemples.py` test_long_jeu_importable | 1 | 34,6 | réussi |
| Petit jeu : VWAP, variance, delta, couverture et empilement égaux au calcul à la main. | `test_70_exemples.py` test_petit_jeu_verifiable_a_la_main | 1 | 0,7 | réussi |
| Calendrier fourni à l'heure de Chicago : fermeture anticipée et jour férié convertis à New York. | `test_80_flux_et_interfaces.py` test_calendrier_fournisseur_a_chicago | 1 | 0,0 | réussi |
| Une étude en cours est lue pendant que son calcul la modifie : aucune erreur, et la copie reçue ne bouge plus. | `test_80_flux_et_interfaces.py` test_etude_lue_pendant_son_calcul | 1 | 3,3 | réussi |
| Flux différé : étiquette, horloge décalée et automatisation bloquée sans référentiel. | `test_80_flux_et_interfaces.py` test_flux_differe_etiquete | 1 | 1,6 | réussi |
| Source et passerelle respectent leur interface ; les quatre fichiers de config/ donnent le profil initial. | `test_80_flux_et_interfaces.py` test_interfaces_et_profil_en_fichiers | 1 | 0,0 | réussi |
| Port pris par un autre programme, seconde ouverture, réinitialisation refusée en marche, arrêt propre. | `test_80_flux_et_interfaces.py` test_lancement_port_occupe_et_arret | 1 | 1,9 | réussi |
| Chaque ligne refusée cite le champ, la valeur reçue et le format attendu, sans message technique en anglais. | `test_80_flux_et_interfaces.py` test_messages_d_import_en_francais | 1 | 0,1 | réussi |
| Sans autre signal avant la fin, l'heure, le capital et le journal restent exactement ceux de départ. | `test_80_flux_et_interfaces.py` test_prochain_signal_absent_ne_bouge_pas | 1 | 4,1 | réussi |
| Chiffre ou communiqué officiel rattaché à l'annonce prévue, sans heure officielle inventée. | `test_80_flux_et_interfaces.py` test_publications_rattachees_au_calendrier | 1 | 1,0 | réussi |
| Saut d'horloge du poste : flux bloqué jusqu'à la resynchronisation. | `test_80_flux_et_interfaces.py` test_saut_d_horloge | 1 | 0,7 | réussi |
| Hôte et origine étrangers refusés, champs inconnus rejetés, requête rejouée sans second effet. | `test_80_flux_et_interfaces.py` test_securite_locale | 1 | 1,0 | réussi |
| Huit demandes simultanées d'ouverture du test final : une seule acceptée. | `test_80_flux_et_interfaces.py` test_test_final_ouvert_une_seule_fois_meme_en_parallele | 1 | 0,2 | réussi |

## Ce que ces tests ne prouvent pas

- Aucune rentabilité : les données de la démo sont fabriquées et suivent des scénarios choisis.
- Aucune qualité de prévision sur un marché réel : le mode probabilités a été vérifié sur des données artificielles isolées, et reste refusé dans l'application.
- Aucune vitesse de marché réel : les latences mesurent ce poste, sur des événements locaux.
- Les limites connues et les résultats négatifs sont conservés dans [LIMITES.md](LIMITES.md).
