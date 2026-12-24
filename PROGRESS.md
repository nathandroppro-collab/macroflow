# Avancement de MACROFLOW V2.3

Dernière mise à jour : 24 décembre 2026. Pour reprendre, dites « Continue MACROFLOW » : le travail repart du premier élément non terminé ci-dessous.

**Quatre états.** ✅ exécuté et vérifié · 🟦 implémenté mais non exécuté · ⬜ à faire · 🔶 dépend d'un accès externe

**Détail complet.** Chaque exigence du [cahier des charges](docs/CAHIER_DES_CHARGES.md) est reliée à sa preuve dans [docs/TRACABILITE.md](docs/TRACABILITE.md). Un test échoue si une exigence perd sa preuve, ou si un test n'est rattaché à aucune exigence.

## Suivi par chapitre

| Chapitre | Élément | État | Preuve ou motif |
|---|---|---|---|
| 01 | Coût nul, hors ligne, aucun compte ni clé | ✅ | tests 19, 25, 27 |
| 02 | Démo, replay, backtest, simulation continue, isolés | ✅ | tests 14, 15, 19 ; `test_fichier_continu_et_reprise` |
| 02 | Politiques observation, assisté, automatique | ✅ | `test_mode_assiste_et_observation` |
| 03 | Contrats, profils par actif, échéances admissibles et motifs, fiche des contrats, calendriers New York et Chicago | ✅ | tests 7, 11 ; `test_calendrier_fournisseur_a_chicago`, `test_echeances_admissibles_listees`, `test_fiche_des_contrats` |
| 03 | Relecture directe des fiches sur le site du CME | 🔶 | le CME interdit la lecture automatique ; valeurs retrouvées par recherche, conformes |
| 04 | Import CSV et Parquet, niveaux A, B, C, erreurs par ligne, corrections versionnées, trous prouvés et réparés | ✅ | tests 14, 31 ; `test_70`, `test_98`, `test_versions_observee_et_corrigee`, `test_messages_d_import_en_francais` |
| 04 A | Chemins séparés, latence, charge à 1×, 5× et 10×, mode fluide et économe | ✅ | tests 17, 24 ; [RAPPORT_CHARGE.md](docs/RAPPORT_CHARGE.md) |
| 04 A | Fichier lu en continu, reprise, saut d'horloge, flux différé | ✅ | test 18 ; `test_80` |
| 04 A | Exports de NinjaTrader et de Sierra Chart, fichiers de plusieurs millions de lignes, fuseau vérifié avant l'import | ✅ | `test_91`, sur fichiers fabriqués : 5,6 millions de transactions importées en 5 s, séance de 400 000 transactions ouverte en 4 s. Un vrai export reste à essayer |
| 04 A | Flux de marché réel gratuit | 🔶 | aucune source autorisée identifiée, aucune activée |
| 04 B | Calendrier versionné, horaire approximatif ou inconnu, consensus figé, surprise, révision, réaction | ✅ | tests 20 à 23 ; `test_95` |
| 04 B | Réserve fédérale (RSS) et Trésor (XML), sources réelles | ✅ | réception réelle les 23 et 24/12/2026 |
| 04 B | BLS, API réelle | ✅ | neuf séries, 633 valeurs reçues le 24/12/2026 en une requête ; `test_bls_en_une_requete` |
| 04 B | Réserve fédérale, fichiers XML H.15, G.17, H.10 | ✅ | trois vrais fichiers importés le 24/12/2026 ; `test_fichier_xml_de_la_reserve_federale` |
| 04 B | Fed de New York : fourchette cible et taux effectif des Fed Funds | ✅ | 1 498 jours reçus le 24/12/2026, identiques au fichier H.15 ; `test_97` |
| 04 B | Census : ventes au détail | ✅ | 83 mois reçus le 24/12/2026 ; `test_ventes_au_detail_du_census` |
| 04 B | En option, éteintes au départ : BCE, Banque d'Angleterre et Banque du Japon | ✅ | reçues le 24/12/2026 ; `test_options_eteintes_puis_choisies` |
| 04 B | Demandes d'allocations chômage | 🔶 | le site du ministère du Travail refuse les programmes (HTTP 403) ; import du CSV de FRED testé sur un fichier fabriqué |
| 04 B | BLS, RSS et calendrier ICS réels | 🔶 | refusés par le BLS sans contact (HTTP 403) ; contact facultatif prévu, import manuel disponible |
| 04 B | BEA : fichiers complets et tableaux interactifs, PCE et PIB | ✅ | quatre vrais fichiers importés le 24/12/2026 ; `test_vrais_tableaux_du_bea`, `test_fichiers_complets_du_bea` |
| 05 | Six indicateurs, ancrages, composite, HVN et LVN, divergences | ✅ | tests 1 à 6 ; `test_98`, `test_ancrages_evenement_et_pivot` |
| 05, 05 A | Double calcul : indicateurs et scores retrouvés depuis les transactions brutes, sans aucune fonction du moteur | ✅ | `test_92` |
| 05 | Épuisement du Footprint, facultatif, sans effet sur le score | ✅ | `test_epuisement_du_footprint` |
| 05 A | « Analyser maintenant », scores, fiches, délais, compteur, horizons réglables, archives, exports | ✅ | tests 28 à 34 ; `test_horizons_reglables_dans_l_atelier` |
| 05 A | Entraînement, calibration, diagrammes de fiabilité, critères réglables, refus des modèles, dérive | ✅ | test 33 ; `test_derive_des_modeles`, `test_criteres_des_modeles_reglables_et_figes` |
| 05 A | Probabilités sur données réelles | 🔶 | historique réel, signé et autorisé nécessaire |
| 05 B | GEX, bac à sable, comparaison, isolement | ✅ | tests 35 à 40 ; `test_bac_a_sable_isole` |
| 05 B | Chaîne d'options réelle | 🔶 | fichier autorisé nécessaire |
| 06, 06 A | Stratégies A et B, variante intrabougie, filtre macro, liste personnelle d'annonces par actif | ✅ | tests 10, 20, 22 ; `test_95` et `test_96`, règle par règle, à l'achat et à la vente ; `test_strategie_b_et_actif_non_negocie`, `test_variante_intrabougie`, `test_liste_macro_personnalisee_par_actif` |
| 07 | Scalping, day trading, hybride, lots, stop suiveur | ✅ | tests 9, 10 ; `test_96`, `test_reglages_a_chaud` |
| 08 | Risque partagé, limites, pause, arrêt d'urgence | ✅ | tests 8, 12, 13 ; `test_96` |
| 09 | Ordres, délais, exécutions partielles et identifiées, rejet, reprise | ✅ | tests 12, 18 ; `test_96`, `test_arret_du_programme_et_reprise`, `test_executions_identifiees_et_transactions_distinctes` |
| 10 | Onglets A à M, vues 1920, 1366, tablette et mobile, zoom, repères, dispositions, atelier, mode assisté | ✅ | test 16, cinq parcours dans Chromium |
| 11, 11 A | Backtest, sélecteurs d'actifs, de version et de période, drawdown tracé, stress, ablation, validation glissante, test scellé, apport macro avec retards | ✅ | `test_60`, `test_99`, `test_laboratoire_bornes_drawdown_export`, `test_publication_et_reception_en_retard`, sur données fictives |
| 12 | Modules, API, canaux WebSocket, sécurité locale | ✅ | `test_canaux_separes_et_analyse_en_direct`, `test_securite_locale` |
| 13 | Les 40 assertions, et chaque valeur initiale du texte comparée au profil livré | ✅ | [RAPPORT_VALIDATION.md](docs/RAPPORT_VALIDATION.md) ; `test_93` |
| 14 | Vrai Windows (Server 2025) : `MACROFLOW.cmd`, scripts avec Windows PowerShell 5.1, 266 tests, navigateur | ✅ | [exécution du 24/12/2026](https://github.com/nathandroppro-collab/macroflow/actions/runs/51609983315) |
| 14 | Linux avec Python 3.12 et 3.14 | ✅ | même exécution, et rapport de validation |
| 14 | macOS | 🟦 | processeur Apple : 124 tests réussis sur la version de 11:13 ([exécution](https://github.com/nathandroppro-collab/macroflow/actions/runs/51573097896)). Processeur Intel : 265 sur 266 sur la version de 14:58 ([exécution](https://github.com/nathandroppro-collab/macroflow/actions/runs/51609983315)) ; seul échec, un délai d'attente trop court sur cette machine lente, corrigé depuis, vérification à refaire |
| 14 | Traçabilité : 285 exigences reliées à leur preuve, contrôlées par un test | ✅ | [TRACABILITE.md](docs/TRACABILITE.md), `test_tracabilite` |
| en plus | Cockpit complet dans une page web, sans installation | ✅ | `test_94`, `tests/e2e/navigateur.cjs` : 16 réponses identiques à celles du serveur installé, prêt en 20 s, rouvert en 8 s |
| 14 | Votre PC, Windows 10 ou 11 édition courante | 🔶 | à lancer chez vous |
| 14 | Archive ZIP, extraite et lancée dans un dossier neuf | ✅ | voir « Tests effectués » |

## Fichiers livrés

- `MACROFLOW.cmd`, `scripts/` : lancement, arrêt, réinitialisation, tests, rapports.
- `server/macroflow/` : moteur, indicateurs, stratégies, risque, macro, GEX, statistiques, API.
- `web/src/` et `web/dist/` : interface, sources et version construite.
- `config/` : profil global, MES, MNQ, MGC.
- `samples/` : petit jeu vérifiable à la main, jeu long de 13 séances, exemples macro, options et flux.
- `tests/` : tests Python et cinq parcours dans un navigateur.
- `.github/workflows/` : vérification de l'archive sur machines neuves, lancée à la main.
- `docs/` : cahier des charges, traçabilité, guides, méthodes, paramètres, sources, licences, API, rapports, limites.

## Tests effectués

Les chiffres à jour sont dans [docs/RAPPORT_VALIDATION.md](docs/RAPPORT_VALIDATION.md). Ils viennent d'exécutions réelles, sous Windows, macOS et Linux.

## Erreurs et points ouverts

Aucun test en échec connu. Les limites et résultats défavorables sont conservés dans [docs/LIMITES.md](docs/LIMITES.md).

## Prochaine étape

1. Premier lancement sur votre PC Windows :

   ```
   .\MACROFLOW.cmd
   ```

2. Contrôle rapide, dans un second terminal ouvert dans le même dossier :

   ```
   .\.venv\Scripts\python.exe scripts\controle.py
   ```

3. Quand vous aurez des transactions MES, MNQ ou MGC dont vous avez les droits : onglet **Imports**, puis **Laboratoire**. C'est la seule façon de mesurer quoi que ce soit sur un marché réel.
