# Rapport de validation

> Écrit par `python scripts/rapport.py` à partir d'une exécution réelle. Un échec ou un test non exécuté y figure tel quel.

MACROFLOW, 24/12/2026 15:26. 4 cœurs, x86_64, Linux (Ubuntu 24.04), Python 3.12.3. Durée : 195 s.

**266 tests réussis, 0 en échec, 0 non exécutés.**

## Exécutions

| Système | Date | Python | Réussis | Échecs | Non exécutés |
|---|---|---|---|---|---|
| macOS 26, processeur Apple, machine neuve de GitHub (version de 11:13, avant les ajouts du jour) | 24/12/2026 11:29 | 3.12.10 | 124 | 0 | 0 |
| Linux, machine neuve de GitHub | 24/12/2026 15:11 | 3.14.11 | 266 | 0 | 0 |
| Windows Server 2025, machine neuve de GitHub, PowerShell 5.1 | 24/12/2026 15:10 | 3.12.10 | 266 | 0 | 0 |
| Linux (Ubuntu 24.04) | 24/12/2026 15:26 | 3.12.3 | 266 | 0 | 0 |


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
| 09 | Sorties 2/1/1 : 2,25 fois le risque ; aucun reliquat ni fraction | `test_01_10_calculs.py` test_09_repartition_des_lots | 0,0 | réussi |
| 10 | Miroir achat / vente ; barre inachevée ; stop suiveur sans recul | `test_01_10_calculs.py` test_10_miroir_barre_inachevee_et_stop_suiveur | 3,3 | réussi |
| 11 | Aucune fuite du futur ; frontières de barres, jours fériés, changement d'heure, échéance MGC | `test_11_19_moteur.py` test_11_causalite_frontieres_calendrier_echeances | 1,4 | réussi |
| 12 | Doublon sans effet ; reprise après exécution partielle ; double arrêt d'urgence ; rejet d'un ordre invalide | `test_11_19_moteur.py` test_12_doublon_panne_partielle_arret_urgence, `test_11_19_moteur.py` test_12_rejet_d_un_ordre_invalide | 1,8 | réussi |
| 13 | Limite du groupe MES + MNQ ; perte journalière conservée après redémarrage | `test_11_19_moteur.py` test_13_groupe_indices_et_limite_journaliere | 0,9 | réussi |
| 14 | OHLCV seul : pas de Footprint, refus expliqué ; source retardée étiquetée | `test_11_19_moteur.py` test_14_ohlcv_sans_footprint_et_source_retardee | 1,5 | réussi |
| 15 | Même replay à toute vitesse ; journal et portefeuille au centime | `test_11_19_moteur.py` test_15_meme_replay_a_toute_vitesse | 2,8 | réussi |
| 16 | Parcours complet dans un navigateur, vues compactes, persistance, export | `test_16_navigateur.py` test_16_ecrans_completes, `test_16_navigateur.py` test_16_parcours_navigateur, `test_16_navigateur.py` test_16_interactions_navigateur, `test_16_navigateur.py` test_16_guide_navigateur, `test_16_navigateur.py` test_16_imports_navigateur | 197,1 | réussi |
| 17 | Transactions comptées une seule fois ; navigateur lent sans effet | `test_11_19_moteur.py` test_17_volumes_comptes_une_fois_et_navigateur_lent | 9,9 | réussi |
| 18 | Coupure, rattrapage, doublons ; protections actives, aucun ordre rétroactif | `test_11_19_moteur.py` test_18_coupure_rattrapage | 1,8 | réussi |
| 19 | Démo complète sans clé ni compte ; rien n'est dit « en direct » | `test_11_19_moteur.py` test_19_demo_sans_cle_ni_direct | 0,7 | réussi |
| 20 | Annonce de 08:30 en semaine de décalage d'heure ; retard de deux minutes ; position MGC protégée | `test_20_27_macro_sources.py` test_20_annonce_semaine_de_decalage | 0,6 | réussi |
| 21 | Surprise +0,1 point figée ; prévision tardive et révision sans effet ; N/D sans consensus | `test_20_27_macro_sources.py` test_21_consensus_surprise_revision | 0,0 | réussi |
| 22 | Annonces simultanées, annulation, report, conférence prolongée | `test_20_27_macro_sources.py` test_22_fusion_annulation_report_conference | 2,5 | réussi |
| 23 | Réaction à 1 s : N/D sur données minute ; heure officielle et réception distinctes | `test_20_27_macro_sources.py` test_23_reaction_resolution_et_futur | 0,3 | réussi |
| 24 | Rapport de charge : p50, p95, p99, pertes, files, dérive d'horloge | `test_20_27_macro_sources.py` test_24_rapport_de_charge | 5,9 | réussi |
| 25 | Réseau coupé : scénarios, macro fictive, comparaison et export | `test_20_27_macro_sources.py` test_25_tout_hors_ligne | 8,7 | réussi |
| 26 | Quota, HTTP 429, conditions changées ; décodage BLS, Fed et Trésor | `test_20_27_macro_sources.py` test_26_quota_429_conditions_et_decodeurs | 0,0 | réussi |
| 27 | Audit des dépendances, des domaines et des coûts | `test_20_27_macro_sources.py` test_27_audit_dependances_domaines_couts | 1,4 | réussi |
| 28 | « Analyser maintenant » : 3 actifs × 2 horizons, six fiches, aucun ordre, double clic | `test_28_34_analyse.py` test_28_un_clic | 0,6 | réussi |
| 29 | Scores 16 / 16 / 68 ; indécision ; symétrie ; total de 100 | `test_28_34_analyse.py` test_29_scores_controles | 0,0 | réussi |
| 30 | Classes hausse, baisse et range ; bornes incluses ; rapport initial figé | `test_28_34_analyse.py` test_30_resultat_et_futur | 1,6 | réussi |
| 31 | Données manquantes : N/D ; aucun pourcentage sans modèle valable | `test_28_34_analyse.py` test_31_donnees_manquantes_et_mode_probabilites | 2,1 | réussi |
| 32 | Délai global de 20 s ; réponse tardive ignorée ; 30 lancements mesurés | `test_28_34_analyse.py` test_32_delai_global_de_vingt_secondes | 24,3 | réussi |
| 33 | Entraînement, calibration et test chronologiques ; refus d'un modèle moins bon | `test_28_34_analyse.py` test_33_entrainement_calibration_selection | 2,4 | réussi |
| 34 | Effet des paramètres de chaque famille ; annonce prioritaire ; horizon hors séance | `test_28_34_analyse.py` test_34_parametres_horizons_et_verrou | 10,8 | réussi |
| 35 | GEX désactivé par défaut ; ON puis OFF sans effet ; aucune lecture en mode OFF | `test_35_40_gex.py` test_35_desactive_par_defaut | 0,6 | réussi |
| 36 | Chaîne absente, ancienne ou incomplète : motif propre à chaque actif | `test_35_40_gex.py` test_36_chaines_absente_ancienne_incomplete | 0,6 | réussi |
| 37 | GEX brut 1 000 USD et net −200 USD ; N/D sans position nette ; put acheté positif | `test_35_40_gex.py` test_37_exposition_brute_et_nette | 0,0 | réussi |
| 38 | Gamma Flip : une, plusieurs ou aucune racine ; aucun rajeunissement des entrées | `test_35_40_gex.py` test_38_gamma_flip_et_temps | 0,3 | réussi |
| 39 | Sélection entre les deux modèles ; apport non démontré ; horizons indépendants | `test_35_40_gex.py` test_39_selection_des_modeles | 1,2 | réussi |
| 40 | Désactivation pendant une analyse lente ; exports ; aucun effet sur les ordres | `test_35_40_gex.py` test_40_desactivation_pendant_une_analyse_lente | 2,7 | réussi |

Assertions réussies : 40 sur 40.

## Contrôles supplémentaires

| Ce qui est vérifié | Test | Cas | Durée s | Résultat |
|---|---|---|---|---|
| Chaque scénario passe par le vrai moteur ; le générateur n'écrit aucune décision. | `test_11_19_moteur.py` test_scenarios_nommes | 9 | 11,0 | réussi |
| Une hypothèse manuelle donne un net et un Flip supposés, sans changer ni la chaîne, ni les niveaux, ni l'analyse, ni les ordres. | `test_35_40_gex.py` test_bac_a_sable_isole | 1 | 0,6 | réussi |
| Niveau B : côtés estimés contre les cotations antérieures ; des codes acheteur et vendeur inversés sont détectés. | `test_50_complements.py` test_agresseurs_estimes_et_codes_inverses | 1 | 0,0 | réussi |
| Alertes à 30, 10 et 1 minute, puis à la réception du chiffre. | `test_50_complements.py` test_alertes_locales | 1 | 0,2 | réussi |
| VWAP ancré sur une heure, une annonce ou un pivot, jamais avant la confirmation de ce pivot. | `test_50_complements.py` test_ancrages_evenement_et_pivot | 1 | 5,3 | réussi |
| Arrêt du serveur en position, puis redémarrage : heure, position, protection et journal retrouvés. | `test_50_complements.py` test_arret_du_programme_et_reprise | 1 | 0,8 | réussi |
| Volume dominant deux séances de suite : passage à plat, historique propre à la nouvelle échéance. | `test_50_complements.py` test_changement_d_echeance_dans_un_jeu | 1 | 2,8 | réussi |
| Lecture d'un fichier qui grandit, sans doublon, puis reprise au point de contrôle. | `test_50_complements.py` test_fichier_continu_et_reprise | 1 | 1,6 | réussi |
| Exporter, importer puis rejouer donne exactement les mêmes décisions, exécutions et soldes. | `test_50_complements.py` test_import_niveau_a_identique_au_moteur_direct | 1 | 12,8 | réussi |
| Coupure, messages perdus, spread élargi, cotations figées et saut de prix : effet attendu, protections conservées. | `test_50_complements.py` test_incidents_simules | 5 | 4,2 | réussi |
| Observation : aucun ordre. Assisté : confirmation obligatoire, proposition périmée refusée. | `test_50_complements.py` test_mode_assiste_et_observation | 1 | 0,9 | réussi |
| Seuil de décision au cycle suivant ; réglage structurel recalculé ; passé et trade ouvert intacts. | `test_50_complements.py` test_reglages_a_chaud | 1 | 1,9 | réussi |
| Retour arrière puis relecture : mêmes décisions, exécutions et soldes. | `test_50_complements.py` test_retour_arriere_puis_relecture_identiques | 1 | 2,7 | réussi |
| Stratégie B sur cassure et nouveau test ; un actif désactivé est analysé sans être négocié. | `test_50_complements.py` test_strategie_b_et_actif_non_negocie | 1 | 7,1 | réussi |
| Distincte, désactivée par défaut, déterministe et sans donnée postérieure à la transaction reçue. | `test_50_complements.py` test_variante_intrabougie | 1 | 3,0 | réussi |
| Transactions corrigées ou annulées : vue observée et vue corrigée conservées séparément. | `test_50_complements.py` test_versions_observee_et_corrigee | 1 | 0,2 | réussi |
| Flux interrompu ou donnée périmée : aucun nouveau score, l'ancien résultat reste daté. | `test_60_analyses_et_etudes.py` test_actualisation_impossible | 1 | 0,8 | réussi |
| CSV « une date, une colonne par série » : allocations chômage reconnues, case vide jamais remplacée, ligne illisible citée, série retirée des indisponibles. | `test_60_analyses_et_etudes.py` test_allocations_chomage_par_fichier | 1 | 0,2 | réussi |
| Canaux market, macro, risk et health distincts ; progression de l'analyse sur son propre canal. | `test_60_analyses_et_etudes.py` test_canaux_separes_et_analyse_en_direct | 1 | 0,8 | réussi |
| Un modèle dont les prévisions réalisées se dégradent est suspendu. | `test_60_analyses_et_etudes.py` test_derive_des_modeles | 1 | 0,0 | réussi |
| Étude avec et sans filtre macro ; réactions regroupées par famille d'annonce et signe de surprise. | `test_60_analyses_et_etudes.py` test_etude_macro_et_reactions | 1 | 36,7 | réussi |
| Avec des données déclarées réelles, signées, à jour et deux modèles validés : trois colonnes, écarts en points, total 100 %. | `test_60_analyses_et_etudes.py` test_gex_integre_de_bout_en_bout | 1 | 10,0 | réussi |
| Relevés d'options successifs : chaque instant n'utilise que ce qui était disponible ; cadences des strikes et des niveaux. | `test_60_analyses_et_etudes.py` test_gex_releves_successifs_et_cadences | 1 | 0,4 | réussi |
| Calendrier historique attaché à un jeu : utilisé par ce replay et par lui seul. | `test_60_analyses_et_etudes.py` test_macro_csv_attachee_a_un_jeu | 1 | 7,8 | réussi |
| La chaîne complète tourne, puis refuse : une démonstration ne valide aucune probabilité. | `test_60_analyses_et_etudes.py` test_modele_enrichi_sur_donnees_fictives | 1 | 9,0 | réussi |
| Optimisation sur développement et validation ; test final ouvert une seule fois. | `test_60_analyses_et_etudes.py` test_optimisation_puis_ouverture_unique | 1 | 53,0 | réussi |
| Séries au modèle CSV et tableau au format du BEA ; lignes invalides citées. | `test_60_analyses_et_etudes.py` test_series_importees | 1 | 0,2 | réussi |
| Validation glissante placée avant le test final ; profondeur insuffisante signalée. | `test_60_analyses_et_etudes.py` test_validation_glissante_et_test_final_scelle | 1 | 16,9 | réussi |
| Bougies, calendrier, séries et chaîne d'options fournis dans samples/ : tous importables. | `test_70_exemples.py` test_autres_exemples | 1 | 0,4 | réussi |
| Fichier de flux continu fourni : lu en entier, dans l'ordre, sans erreur. | `test_70_exemples.py` test_flux_exemple | 1 | 0,0 | réussi |
| Jeu long de 13 séances : importé, rejoué, avec des trades. | `test_70_exemples.py` test_long_jeu_importable | 1 | 23,8 | réussi |
| Petit jeu : VWAP, variance, delta, couverture et empilement égaux au calcul à la main. | `test_70_exemples.py` test_petit_jeu_verifiable_a_la_main | 1 | 0,7 | réussi |
| Calendrier fourni à l'heure de Chicago : fermeture anticipée et jour férié convertis à New York. | `test_80_flux_et_interfaces.py` test_calendrier_fournisseur_a_chicago | 1 | 0,0 | réussi |
| Une étude en cours est lue pendant que son calcul la modifie : aucune erreur, et la copie reçue ne bouge plus. | `test_80_flux_et_interfaces.py` test_etude_lue_pendant_son_calcul | 1 | 1,8 | réussi |
| Flux différé : étiquette, horloge décalée et automatisation bloquée sans référentiel. | `test_80_flux_et_interfaces.py` test_flux_differe_etiquete | 1 | 0,3 | réussi |
| Source et passerelle respectent leur interface ; les quatre fichiers de config/ donnent le profil initial. | `test_80_flux_et_interfaces.py` test_interfaces_et_profil_en_fichiers | 1 | 0,0 | réussi |
| Port pris par un autre programme, seconde ouverture, réinitialisation refusée en marche, arrêt propre. | `test_80_flux_et_interfaces.py` test_lancement_port_occupe_et_arret | 1 | 3,2 | réussi |
| Chaque ligne refusée cite le champ, la valeur reçue et le format attendu, sans message technique en anglais. | `test_80_flux_et_interfaces.py` test_messages_d_import_en_francais | 1 | 0,1 | réussi |
| Sans autre signal avant la fin, l'heure, le capital et le journal restent exactement ceux de départ. | `test_80_flux_et_interfaces.py` test_prochain_signal_absent_ne_bouge_pas | 1 | 3,6 | réussi |
| Chiffre ou communiqué officiel rattaché à l'annonce prévue, sans heure officielle inventée. | `test_80_flux_et_interfaces.py` test_publications_rattachees_au_calendrier | 1 | 0,5 | réussi |
| Saut d'horloge du poste : flux bloqué jusqu'à la resynchronisation. | `test_80_flux_et_interfaces.py` test_saut_d_horloge | 1 | 0,3 | réussi |
| Hôte et origine étrangers refusés, champs inconnus rejetés, requête rejouée sans second effet. | `test_80_flux_et_interfaces.py` test_securite_locale | 1 | 0,6 | réussi |
| Huit demandes simultanées d'ouverture du test final : une seule acceptée. | `test_80_flux_et_interfaces.py` test_test_final_ouvert_une_seule_fois_meme_en_parallele | 1 | 0,2 | réussi |
| Une annonce secondaire ajoutée au filtre d'un actif déclenche aussi les alertes à T-30, T-10, T-1 et à la réception. | `test_90_relecture.py` test_alertes_de_la_liste_personnelle | 1 | 1,2 | réussi |
| Chaque entrée est jugée sur la fenêtre de son propre actif, marges et liste personnelle comprises. | `test_90_relecture.py` test_apport_macro_mesure_actif_par_actif | 1 | 0,0 | réussi |
| Fermeture brutale puis arrêt propre pendant un calcul : aucun processus orphelin, étude marquée « interrompu », réponse rapide. | `test_90_relecture.py` test_arret_pendant_une_etude | 1 | 3,9 | réussi |
| La lecture des transactions reste courte même après des millions d'échanges : elle ne retarde pas le moteur. | `test_90_relecture.py` test_bande_des_transactions_bornee | 1 | 0,7 | réussi |
| Toutes les séries du BLS tiennent en un appel ; une série vide est nommée, une série inconnue refusée. | `test_90_relecture.py` test_bls_en_une_requete | 1 | 0,0 | réussi |
| Tant que frais et marge ne sont pas déclarés vérifiés, chaque résultat le dit, actif par actif. | `test_90_relecture.py` test_couts_supposes_signales | 1 | 10,4 | réussi |
| Les critères de l'atelier sont copiés dans la fiche du modèle ; les changer invalide un modèle déjà validé. | `test_90_relecture.py` test_criteres_des_modeles_reglables_et_figes | 1 | 0,1 | réussi |
| Depassements de delai comptes. | `test_90_relecture.py` test_depassements_de_delai_comptes | 1 | 0,0 | réussi |
| Une copie dont le fichier d'état est périmé ne prend pas une autre copie, active sur le même port, pour elle-même. | `test_90_relecture.py` test_deux_copies_sur_le_meme_poste | 1 | 0,6 | réussi |
| Chaque échéance est listée avec ses jours restants et son motif ; la sélection n'en retient que d'admissibles. | `test_90_relecture.py` test_echeances_admissibles_listees | 1 | 0,0 | réussi |
| Rangée extrême presque vide face aux trois voisines, clôture en deçà : signalé au sommet comme au creux, jamais au score. | `test_90_relecture.py` test_epuisement_du_footprint | 1 | 4,9 | réussi |
| Apport du filtre : glissement et drawdown avant et après, groupes par gestion, variante de publication en retard. | `test_90_relecture.py` test_etude_macro_complete | 1 | 26,3 | réussi |
| Chaque exécution porte un identifiant unique, rattaché à son ordre et à son trade ; la bande des transactions de marché en est séparée. | `test_90_relecture.py` test_executions_identifiees_et_transactions_distinctes | 1 | 0,7 | réussi |
| Référentiel affiché : place, devise, incréments, valeurs, dates limites, séance, frais supposés, provenance, retard et droits. | `test_90_relecture.py` test_fiche_des_contrats | 1 | 0,3 | réussi |
| Séries reconnues par leur identifiant exact, valeurs absentes écartées, mois normalisés, import en deux temps, série retirée des manques. | `test_90_relecture.py` test_fichier_xml_de_la_reserve_federale | 1 | 0,1 | réussi |
| Import des fichiers complets : rythmes jamais mélangés, base contrôlée, séries retirées des manques, variations adaptées au type de série. | `test_90_relecture.py` test_fichiers_complets_du_bea | 1 | 0,2 | réussi |
| Flux autorisation et rattrapage. | `test_90_relecture.py` test_flux_autorisation_et_rattrapage | 1 | 0,3 | réussi |
| La durée projetée se règle séparément des barres lues : échéance, titre, bande et résultat suivent ; les scores ne bougent pas. | `test_90_relecture.py` test_horizons_reglables_dans_l_atelier | 1 | 1,0 | réussi |
| Une série importée porte le statut IMPORT, jamais celui d'un flux ou d'une publication reçue. | `test_90_relecture.py` test_imports_locaux_identifies | 1 | 0,2 | réussi |
| Bornes des dates, version choisie, drawdown tracé égal au drawdown calculé, export complet. | `test_90_relecture.py` test_laboratoire_bornes_drawdown_export | 1 | 5,3 | réussi |
| La fenêtre affichée au calendrier est celle de chaque actif, et le moteur bloque le seul actif concerné. | `test_90_relecture.py` test_liste_macro_appliquee_au_bot | 1 | 1,3 | réussi |
| Une annonce secondaire ajoutée pour le MGC ne suspend que le MGC ; une annonce retirée du MNQ ne suspend plus que les deux autres. | `test_90_relecture.py` test_liste_macro_personnalisee_par_actif | 1 | 0,0 | réussi |
| La part du volume classée est calculée par le serveur, à la minute comme en barres agrégées. | `test_90_relecture.py` test_part_classee_sur_le_graphique | 1 | 0,3 | réussi |
| Réception retardée : heure officielle inchangée. Publication retardée : les deux glissent. Rien n'est connu avant. | `test_90_relecture.py` test_publication_et_reception_en_retard | 1 | 0,0 | réussi |
| Annonces du jour, créneaux par actif, variations nommées, révisions, manques déclarés. Aucune phrase sans donnée reçue. | `test_90_relecture.py` test_resume_du_matin_sans_invention | 1 | 0,0 | réussi |
| Un test final ouvert puis coupé reprend avec le même réglage : il ne reste ni bloqué « en cours », ni rouvrable à un autre choix. | `test_90_relecture.py` test_test_final_repris_apres_un_arret | 1 | 0,0 | réussi |
| Le chômage passe de 4,0 à 4,2 % : +0,2 point, pas +5 %. Un indice garde sa variation en pourcentage. | `test_90_relecture.py` test_un_taux_varie_en_points | 1 | 0,1 | réussi |
| Les trimestres et les mois du fichier réel gardent leur date ; les séries connues sont reconnues ; un en-tête illisible est refusé. | `test_90_relecture.py` test_vrais_tableaux_du_bea | 1 | 0,0 | réussi |
| Cotation presque continue : la pause de 17 h à 18 h trahit un mauvais fuseau et désigne le bon. Fichier trop court : aucun avis. | `test_91_formats.py` test_controle_du_fuseau | 1 | 0,0 | réussi |
| Format reconnu, contrat et échéance proposés, mauvais fuseau refusé avant tout enregistrement, puis mêmes barres que la source. Le sens étant déduit, le bot attend. | `test_91_formats.py` test_export_ninjatrader_de_bout_en_bout | 1 | 10,5 | réussi |
| Fichier .scid à prix en centièmes : heures UTC, sens lu dans les volumes au bid et à l'ask. Source déclarée signée : niveau A et bot simulé actif. | `test_91_formats.py` test_fichier_sierra_puis_bot | 1 | 9,1 | réussi |
| Fichiers truffés d'erreurs, de doublons, de fuseaux mêlés et de trous de numérotation : même rapport, mêmes données, au nombre près, que ligne par ligne. | `test_91_formats.py` test_lecture_par_blocs_identique | 1 | 6,2 | réussi |
| Contrat lu dans le nom du fichier, mois et troisième vendredi ; aucune date proposée pour l'or ni pour un symbole continu. | `test_91_formats.py` test_symboles_et_echeances | 1 | 0,0 | réussi |
| Indicateurs et scores retrouves depuis les transactions. | `test_92_double_calcul.py` test_indicateurs_et_scores_retrouves_depuis_les_transactions | 1 | 18,0 | réussi |
| Couleurs du theme. | `test_93_conformite.py` test_couleurs_du_theme | 1 | 0,0 | réussi |
| Chaque réponse reçue est gardée telle quelle, horodatée, vingt au plus par source. | `test_93_conformite.py` test_messages_originaux_conserves | 1 | 0,0 | réussi |
| Réception et première image mesurées par le navigateur, décalage d'horloge avec incertitude. Une alerte critique n'attend pas la cadence d'affichage. La provenance est journalisée. | `test_93_conformite.py` test_mesures_du_navigateur_et_alerte_immediate | 1 | 1,2 | réussi |
| MACROFLOW partout, macroflow pour les identifiants ; versions figées ; écoute sur la seule boucle locale ; premier affichage d'une annonce daté. | `test_93_conformite.py` test_nom_et_perimetre | 1 | 1,0 | réussi |
| Chaque exigence cite un test ou un document qui existe ; tous les chapitres et les quarante assertions y sont ; aucun test n'est laissé sans exigence. | `test_93_conformite.py` test_tracabilite | 1 | 0,2 | réussi |
| Chapitres 03 à 09 : chaque valeur chiffrée du texte, recopiée à la main, est bien celle du profil initial. | `test_93_conformite.py` test_valeurs_initiales_du_cahier_des_charges | 1 | 0,0 | réussi |
| Un navigateur calcule en 32 bits par défaut : les microsecondes exigent un type explicite dans le générateur et les agrégats. | `test_94_navigateur.py` test_entiers_64_bits_partout | 1 | 0,0 | réussi |
| Séances, transactions, événements, bougies et contrôle des agresseurs : SQLite rend exactement ce que rend DuckDB sur 10 séances d'exemple. | `test_94_navigateur.py` test_jeux_importes_sans_duckdb | 1 | 19,2 | réussi |
| La page n'appelle aucun autre site, refuse un téléchargement dont l'empreinte a changé et n'emporte ni jeu importé, ni réglage, ni trade. | `test_94_navigateur.py` test_page_sans_secret_ni_dependance_cachee | 1 | 0,0 | réussi |
| Démo, analyse, bot, options, import, étude : réponses identiques à celles du serveur habituel. Un seul fil, aucun processus, aucune synchronisation simulée. | `test_94_navigateur.py` test_un_seul_fil_memes_resultats | 1 | 18,1 | réussi |
| Un seul actif silencieux est calme ; tous silencieux, c'est la source. Les deux bloquent les entrées, avec un motif différent. | `test_95_annonces_et_flux.py` test_actif_calme_ou_flux_muet | 1 | 0,1 | réussi |
| Alerte sans compte a rebours invente. | `test_95_annonces_et_flux.py` test_alerte_sans_compte_a_rebours_invente | 1 | 0,0 | réussi |
| Reçue sans avoir été programmée : effet dès la réception, jamais avant. Les marges se règlent actif par actif. | `test_95_annonces_et_flux.py` test_annonce_inattendue_et_marges_par_actif | 1 | 0,0 | réussi |
| Titres officiels reconnus. Décision, conférence et compte rendu du FOMC restent trois annonces distinctes : seule la décision suspend dès T-15. | `test_95_annonces_et_flux.py` test_annonces_reconnues_par_leur_titre | 1 | 0,0 | réussi |
| Heure inconnue et annonce secondaire atteignent le moteur : la liste personnelle et la prudence s'appliquent aussi au calendrier public. | `test_95_annonces_et_flux.py` test_calendrier_public_complet_en_simulation_continue | 1 | 0,4 | réussi |
| Sans heure officielle, l'attendu figé est celui d'avant l'horaire prévu, et l'incertitude est marquée. | `test_95_annonces_et_flux.py` test_consensus_incertain_signale | 1 | 0,0 | réussi |
| Le modèle CSV transporte la précision, le fuseau de la source, son identifiant et son estimation ; une date seule vaut « jour ». | `test_95_annonces_et_flux.py` test_csv_precision_fuseau_et_fournisseur | 1 | 0,7 | réussi |
| Début avant l'heure prévue, fin comptée depuis la plus tardive des heures prévue et reçue. Une annonce secondaire ne suspend rien. | `test_95_annonces_et_flux.py` test_fenetre_de_chaque_type_d_annonce | 6 | 0,0 | réussi |
| Seule la date est connue : suspension du jour entier, avec ou sans heures de réception, levée par la réception ou à la main. | `test_95_annonces_et_flux.py` test_heure_inconnue_suspend_jusqu_a_verification | 1 | 0,0 | réussi |
| Horaire approximatif : la marge s'ajoute avant et après. Reçu plus tôt que prévu, la reprise part de la réception. | `test_95_annonces_et_flux.py` test_horaire_approximatif_marge_ajoutee | 1 | 0,0 | réussi |
| Aucune donnée de marché n'arrive : la suspension commence et finit quand même à la seconde prévue. | `test_95_annonces_et_flux.py` test_minuterie_sans_aucun_tick | 1 | 0,0 | réussi |
| Référence, variations, spread, excursions, volume et delta recalculés à la main sur une poignée de cotations. Cotation trop ancienne : N/D. | `test_95_annonces_et_flux.py` test_reaction_mesuree_a_la_main | 1 | 0,0 | réussi |
| Borne franchie pendant la barre puis clôture dans la zone : rejet, en haut comme en bas. Information seule : P reste celui d'une zone non quittée. | `test_95_annonces_et_flux.py` test_rejet_d_une_borne | 1 | 0,2 | réussi |
| À la fin de la suspension : cotation fraîche, spread conforme pendant trente secondes de suite et barre entièrement postérieure. Un signal d'avant ne revient pas. | `test_95_annonces_et_flux.py` test_reprise_apres_suspension | 1 | 0,0 | réussi |
| Il manque un seul critère : pas de signal, la zone reste ouverte. L'absorption confirmée remplace l'empilement, elle seule. | `test_96_regles.py` test_a_confirmation_simultanee | 14 | 0,0 | réussi |
| Chaque condition de contexte manquante suffit à écarter le contact. | `test_96_regles.py` test_a_contexte_et_zone | 10 | 0,0 | réussi |
| Prochain niveau à moins de 1 R : refus. Niveaux de la zone de contact et barre de confirmation ignorés. Sans niveau : accepté, ou refusé par la variante. | `test_96_regles.py` test_a_espace_disponible | 2 | 0,0 | réussi |
| Clôture sous V − T ou contexte 5 min inversé : annulation, même si la barre confirme par ailleurs. | `test_96_regles.py` test_a_invalidation_prioritaire | 2 | 0,0 | réussi |
| S = 0,10, D3 et RVOL au seuil exact sont acceptés ; contact au bord extérieur de la zone accepté. | `test_96_regles.py` test_a_seuils_inclus | 2 | 0,0 | réussi |
| Contact, confirmation dans la même minute : déclenchement un tick au-delà, stop derrière la séquence, quantités miroir. | `test_96_regles.py` test_a_signal_de_reference | 2 | 0,0 | réussi |
| Distance minimale de 0,50 ATR 1 min, arrondie au tick supérieur ; refus au-delà de 1,50 ATR 5 min. | `test_96_regles.py` test_a_stop_minimal_maximal | 2 | 0,0 | réussi |
| Contact, puis deux minutes au plus. La zone ne bouge pas pendant l'attente ; un nouveau signal exige un nouveau départ de l'extérieur. | `test_96_regles.py` test_a_trois_barres_puis_expiration | 2 | 0,0 | réussi |
| Objectif arrondi au tick supérieur à l'achat, inférieur à la vente : jamais plus proche que prévu. | `test_96_regles.py` test_arrondi_des_objectifs | 1 | 0,0 | réussi |
| Plage des 15 premières minutes, clôture 5 min au-delà d'un tick avec volume, retour dans les cinq minutes, un seul essai. | `test_96_regles.py` test_b_cassure_et_nouveau_test | 1 | 0,0 | réussi |
| Spread élargi, cotation figée, annonce inattendue, trou de données ou pause : l'ordre d'entrée non exécuté est annulé et son risque libéré. | `test_96_regles.py` test_blocage_pendant_l_attente | 5 | 0,3 | réussi |
| Budget : plus petit entre risque par trade, reliquat du risque global et capacité quotidienne restante. | `test_96_regles.py` test_budget_plus_petit_des_trois | 1 | 0,0 | réussi |
| Position en perte latente : la capacité restante compte la perte déjà subie, puis celle qui reste jusqu'au stop, une seule fois chacune. | `test_96_regles.py` test_capacite_quotidienne_au_pire_cas | 1 | 0,0 | réussi |
| Net = brut − frais. Valeur = réalisé + latent au prix de liquidation, frais de sortie déduits ; le bid à l'achat, l'ask à la vente. | `test_96_regles.py` test_capital_brut_net_et_latent | 1 | 0,0 | réussi |
| Achat et vente simultanés sur un actif : deux refus. A et B dans le même sens : A seule. | `test_96_regles.py` test_conflit_de_sens_et_priorite_a | 1 | 0,1 | réussi |
| Après TP1 : clôture 5 min du bon côté, S favorable, RVOL cumulé au seuil du profil et D3 du bon signe. Il en manque un : sortie du reste. | `test_96_regles.py` test_continuation_apres_tp1 | 1 | 0,1 | réussi |
| Creux d invalidation casse avant le declenchement. | `test_96_regles.py` test_creux_d_invalidation_casse_avant_le_declenchement | 2 | 0,1 | réussi |
| Écart d'exécution : reliquat annulé, puis réduction jusqu'à revenir sous le budget. Le stop ne bouge pas. | `test_96_regles.py` test_depassement_du_budget_a_l_execution | 1 | 0,0 | réussi |
| Même minute, plusieurs actifs : le coût relatif au risque le plus faible passe d'abord ; à égalité, MES, MNQ puis MGC. | `test_96_regles.py` test_deux_actifs_departages_par_le_cout_puis_l_ordre | 1 | 0,1 | réussi |
| Huit minutes au plus pour le scalping et l'hybride avant TP1 ; jamais pour le day trading. | `test_96_regles.py` test_duree_maximale_du_scalp | 1 | 0,1 | réussi |
| Stop d'entrée touché alors que la cotation est périmée : aucun prix inventé, aucune exécution tardive au retour des cotations. | `test_96_regles.py` test_entree_declenchee_sans_cotation_annulee | 1 | 0,1 | réussi |
| Trois portefeuilles isolés : ni la perte journalière ni les pertes de suite n'annulent une entrée ou ne coupent un autre trade. Les trois styles gardent les mêmes entrées. | `test_96_regles.py` test_etude_isolee_memes_entrees_de_reference | 1 | 0,5 | réussi |
| Marge non renseignée ou capital insuffisant : aucune entrée automatique. | `test_96_regles.py` test_marge_inconnue_ou_insuffisante | 1 | 0,1 | réussi |
| Saut de prix au-delà du stop initial : sortie demandée tout de suite, perte réelle enregistrée telle quelle. | `test_96_regles.py` test_ouverture_au_dela_du_stop | 1 | 0,0 | réussi |
| Pause après perte sur l'actif seul, plafonds d'entrées par jour et par actif, arrêt après trois pertes de suite, remise à zéro par un gain. | `test_96_regles.py` test_pauses_plafonds_et_pertes_consecutives | 1 | 0,1 | réussi |
| La limite est contrôlée à la clôture même du trade : l'ordre d'entrée en attente sur un autre actif tombe aussitôt, pas à la minute suivante. | `test_96_regles.py` test_perte_journaliere_franchie_par_une_cloture | 1 | 0,1 | réussi |
| Marché : meilleur ask ou bid après le délai, plus le glissement. Limite : il faut une transaction strictement au-delà. | `test_96_regles.py` test_prix_d_execution_et_latence | 1 | 0,0 | réussi |
| Flux périmé : aucun prix récent fabriqué. La sortie reste demandée, visible, puis part à la première cotation utilisable. | `test_96_regles.py` test_sortie_en_attente_de_prix_fiable | 1 | 0,0 | réussi |
| Clôture 1 min opposée au VWAP avec D3 contraire : sortie. Une seule des deux conditions ne suffit pas. | `test_96_regles.py` test_sortie_sur_cloture_opposee | 2 | 0,2 | réussi |
| Scalping : +1 R. Day trading : +3 R. Hybride : 50/25/25 à +1, +2 et +5 R. Le stop initial est le même partout. | `test_96_regles.py` test_sorties_par_mode | 2 | 0,2 | réussi |
| Écart d'exécution : la distance réelle est recalculée, le stop reste où il était. | `test_96_regles.py` test_stop_jamais_eloigne_apres_execution | 2 | 0,1 | réussi |
| Même événement favorable au stop et à l'objectif d'une même barre : le stop déclenché d'abord garde la priorité, jamais de position inverse. | `test_96_regles.py` test_stop_prioritaire_sur_l_objectif | 1 | 0,0 | réussi |
| Activé à +1,5 R observé, à 1,5 ATR 5 min du meilleur prix, recalculé aux clôtures de cinq minutes et jamais éloigné. | `test_96_regles.py` test_stop_suiveur | 2 | 0,0 | réussi |
| Un seul contrat : scalp par défaut. Variante conditionnelle : visée +5 R, une seule fraction, sortie si la continuation manque à +1 R. | `test_96_regles.py` test_un_contrat_en_hybride | 1 | 0,0 | réussi |
| Stop d'entrée valable deux minutes. Expiré, il ne revient jamais, même si le prix passe ensuite. | `test_96_regles.py` test_validite_de_deux_minutes_sans_reactivation | 1 | 0,1 | réussi |
| Le verrou tient jusqu'à 00:00 New York, pas avant, et repart du capital du moment. | `test_96_regles.py` test_verrou_journalier_leve_a_minuit_new_york | 1 | 0,3 | réussi |
| Une réponse donne taux effectif et fourchette, triés par date. Une borne absente reste absente, une fourchette inversée est refusée. | `test_97_banques_centrales.py` test_fourchette_cible_decodee_et_verifiee | 1 | 0,0 | réussi |
| Séries affichées avec leur source et la mention exigée ; résumé du matin daté ; choix des options conservé. | `test_97_banques_centrales.py` test_fourchette_et_options_dans_l_application | 1 | 0,2 | réussi |
| Une banque en option très bavarde ne chasse jamais un message de la Réserve fédérale du résumé. | `test_97_banques_centrales.py` test_messages_americains_prioritaires | 1 | 0,2 | réussi |
| Éteintes par défaut, la BCE, la Banque d'Angleterre et la Banque du Japon ne sont jamais contactées. Allumées, elles le sont une fois par rythme autorisé. | `test_97_banques_centrales.py` test_options_eteintes_puis_choisies | 1 | 0,0 | réussi |
| Premier appel : six ans. Ensuite, quinze jours : un taux corrigé par la source garde ses deux versions datées. | `test_97_banques_centrales.py` test_relecture_des_quinze_derniers_jours | 1 | 0,0 | réussi |
| Une requête, série affichée avec son unité et sa source, variation mensuelle calculée, résumé du matin ; une annonce « ventes au détail » reçoit le chiffre du mois. | `test_97_banques_centrales.py` test_ventes_au_detail_dans_l_application | 1 | 0,2 | réussi |
| Niveaux CVS et non CVS lus par leurs codes, valeur absente jamais remplacée. Variations publiées incohérentes, colonnes changées ou archive illisible : rien n'est importé. | `test_97_banques_centrales.py` test_ventes_au_detail_du_census | 1 | 0,0 | réussi |
| Ventes agressives absorbées près d'un niveau : possible à la clôture, confirmée seulement si la suivante dépasse le sommet. Miroir pour l'autre sens. | `test_98_donnees_et_indicateurs.py` test_absorption_possible_puis_confirmee | 2 | 0,0 | réussi |
| Réception absente, carnet croisé, taille invalide, prix hors grille, doublon, annulation orpheline : chacun est nommé. Deux transactions identiques restent deux transactions. | `test_98_donnees_et_indicateurs.py` test_anomalies_signalees | 1 | 0,0 | réussi |
| Wilder poursuivi d'une séance à l'autre avec la dernière clôture pour le gap ; barre tronquée exclue ; période réglable. | `test_98_donnees_et_indicateurs.py` test_atr_par_unite_de_temps_et_entre_seances | 1 | 0,0 | réussi |
| Composite des cinq dernières séances closes, zone de valeur réglable, HVN et LVN lissés sur trois rangées, bords écartés. | `test_98_donnees_et_indicateurs.py` test_composite_zone_de_valeur_et_noeuds | 1 | 0,1 | réussi |
| Une seule minute sous 90 % de volume classé suffit à rendre D3 et le Footprint N/D ; l'inconnu reste dans le volume et le VWAP. | `test_98_donnees_et_indicateurs.py` test_couverture_exigee_sur_chaque_barre | 1 | 0,0 | réussi |
| Prix plus haut, CVD plus bas : divergence datée deux barres après le second pivot. Écart de plus de 30 barres, CVD conforme ou option éteinte : rien. | `test_98_donnees_et_indicateurs.py` test_divergence_datee_de_sa_confirmation | 2 | 0,0 | réussi |
| Une minute incomplète sort de la moyenne de son créneau, et la séance sort des cumuls à partir de là. Une clôture anticipée n'est jamais une référence. | `test_98_donnees_et_indicateurs.py` test_references_du_rvol_sans_creneau_incomplet | 1 | 0,3 | réussi |
| Messages manquants : entrées bloquées, minute incomplète, RVOL N/D. Arrivés avant la clôture, ils réparent le trou et la minute redevient comparable. | `test_98_donnees_et_indicateurs.py` test_trou_de_sequence_repare_ou_non | 1 | 0,1 | réussi |
| Numérotation garantie par la source : chaque numéro compte, corrections et annulations comprises. Le trou bloque jusqu'à la séance suivante, pas jusqu'à la fin du jeu. | `test_98_donnees_et_indicateurs.py` test_trous_prouves_d_un_historique | 1 | 0,6 | réussi |
| Semaine du calendrier de marché, remise à zéro le lundi. Bandes = dispersion des prix. La pente ne franchit jamais la remise à zéro. | `test_98_donnees_et_indicateurs.py` test_vwap_hebdomadaire_bandes_et_pente | 1 | 0,0 | réussi |
| Chaque route du cahier des charges existe, avec description et schéma ; chaque module demandé est un dossier séparé. | `test_99_mesures.py` test_api_et_modules_exiges | 1 | 0,5 | réussi |
| Une chaîne ES ou NQ reste une référence distincte, même si l'on coche « correspondance vérifiée » : informative, jamais superposée au micro-contrat. | `test_99_mesures.py` test_chaine_d_options_d_un_autre_contrat | 1 | 0,0 | réussi |
| 60 / 20 / 20 dans l'ordre, sans chevauchement ; fenêtres glissantes 60 + 20 par pas de 20, arrêtées avant le test scellé ; profondeur insuffisante : aucune fenêtre. | `test_99_mesures.py` test_decoupage_chronologique | 1 | 0,0 | réussi |
| Un exemple d'apprentissage exige une fenêtre complète : une seule minute vide, coupée ou incomplète l'écarte. Un par cadence, même sans trade. | `test_99_mesures.py` test_exemples_sans_interruption | 1 | 0,0 | réussi |
| Intervalle par rééchantillonnage de journées entières, reproductible ; concentration du gain sur les trois meilleures séances signalée. | `test_99_mesures.py` test_incertitude_et_concentration_par_seance | 1 | 0,0 | réussi |
| Stop et objectif dans la même barre : scénario défavorable, trade ambigu. Ouverture au-delà du stop : prix dégradé. Première exécution à la barre suivante. | `test_99_mesures.py` test_ohlcv_barre_ambigue | 1 | 0,0 | réussi |
| Coûts normaux, doubles et triples, délais de 50, 150 et 500 ms, paramètres voisins, retrait de chaque filtre : une seule chose change à la fois. | `test_99_mesures.py` test_plans_de_robustesse | 1 | 0,3 | réussi |
| Sans aucun filtre d'opportunité, le bot propose davantage d'entrées, mais limites de risque, stop maximal, fenêtre horaire et suspensions macro tiennent toujours. | `test_99_mesures.py` test_retirer_un_filtre_garde_les_garde_fous | 1 | 20,6 | réussi |
| Comparer des seuils personnalisés à des seuils communs exige les mêmes séances et les mêmes coûts : seuls les seuils changent. | `test_99_mesures.py` test_seuils_communs_a_couts_egaux | 1 | 0,0 | réussi |
| Taux de réussite, moyennes, espérance, profit factor, série, coûts, exposition et drawdown sur la valeur liquidative, positions ouvertes comprises. | `test_99_mesures.py` test_statistiques_a_la_main | 1 | 0,0 | réussi |

## Ce que ces tests ne prouvent pas

- Aucune rentabilité : les données de la démo sont fabriquées et suivent des scénarios choisis.
- Aucune qualité de prévision sur un marché réel : le mode probabilités a été vérifié sur des données artificielles isolées, et reste refusé dans l'application.
- Aucune vitesse de marché réel : les latences mesurent ce poste, sur des événements locaux.
- Les limites connues et les résultats négatifs sont conservés dans [LIMITES.md](LIMITES.md).
