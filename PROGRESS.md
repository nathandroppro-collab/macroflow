# Avancement de MACROFLOW V2.3

Dernière mise à jour : 24 décembre 2026. Pour reprendre, dites « Continue MACROFLOW » : le travail repart du premier élément non terminé ci-dessous.

**Quatre états.** ✅ exécuté et vérifié · 🟦 implémenté mais non exécuté · ⬜ à faire · 🔶 dépend d'un accès externe

## Suivi par chapitre

| Chapitre | Élément | État | Preuve ou motif |
|---|---|---|---|
| 01 | Coût nul, hors ligne, aucun compte ni clé | ✅ | tests 19, 25, 27 |
| 02 | Démo, replay, backtest, simulation continue, isolés | ✅ | tests 14, 15, 19 ; `test_fichier_continu_et_reprise` |
| 02 | Politiques observation, assisté, automatique | ✅ | `test_mode_assiste_et_observation` |
| 03 | Contrats, profils par actif, échéances, calendriers New York et Chicago | ✅ | tests 7, 11 ; `test_calendrier_fournisseur_a_chicago` |
| 03 | Relecture directe des fiches sur le site du CME | 🔶 | le CME interdit la lecture automatique ; valeurs retrouvées par recherche, conformes |
| 04 | Import CSV et Parquet, niveaux A, B, C, erreurs par ligne, corrections versionnées | ✅ | tests 14, 31 ; `test_70`, `test_versions_observee_et_corrigee`, `test_messages_d_import_en_francais` |
| 04 A | Chemins séparés, latence, charge à 1×, 5× et 10×, mode fluide et économe | ✅ | tests 17, 24 ; [RAPPORT_CHARGE.md](docs/RAPPORT_CHARGE.md) |
| 04 A | Fichier lu en continu, reprise, saut d'horloge, flux différé | ✅ | test 18 ; `test_80` |
| 04 A | Flux de marché réel gratuit | 🔶 | aucune source autorisée identifiée, aucune activée |
| 04 B | Calendrier versionné, consensus figé, surprise, révision, réaction | ✅ | tests 20 à 23 |
| 04 B | Réserve fédérale (RSS) et Trésor (XML), sources réelles | ✅ | réception réelle les 23 et 24/12/2026 |
| 04 B | BLS, API réelle | 🔶 | 1 série sur 9 reçue le 23/12, puis quota de l'adresse partagée atteint |
| 04 B | BLS, RSS et calendrier ICS réels | 🔶 | refusés par le BLS sans contact (HTTP 403) ; contact facultatif prévu, import manuel disponible |
| 04 B | BEA, vrai fichier téléchargé | 🟦 | import testé sur un tableau construit au même format |
| 05 | Six indicateurs, ancrages, composite, HVN et LVN, divergences | ✅ | tests 1 à 6 ; `test_ancrages_evenement_et_pivot` |
| 05 | Épuisement du Footprint, facultatif | ⬜ | non demandé comme obligatoire, signalé comme absent |
| 05 A | « Analyser maintenant », scores, fiches, délais, archives, exports | ✅ | tests 28 à 34 |
| 05 A | Entraînement, calibration, refus des modèles, dérive | ✅ | test 33 ; `test_derive_des_modeles` |
| 05 A | Probabilités sur données réelles | 🔶 | historique réel, signé et autorisé nécessaire |
| 05 B | GEX, bac à sable, comparaison, isolement | ✅ | tests 35 à 40 ; `test_bac_a_sable_isole` |
| 05 B | Chaîne d'options réelle | 🔶 | fichier autorisé nécessaire |
| 06, 06 A | Stratégies A et B, variante intrabougie, filtre macro | ✅ | tests 10, 20, 22 ; `test_strategie_b_et_actif_non_negocie`, `test_variante_intrabougie` |
| 07 | Scalping, day trading, hybride, lots, stop suiveur | ✅ | tests 9, 10 ; `test_reglages_a_chaud` |
| 08 | Risque partagé, limites, pause, arrêt d'urgence | ✅ | tests 8, 12, 13 |
| 09 | Ordres, délais, exécutions partielles, rejet, reprise | ✅ | tests 12, 18 ; `test_arret_du_programme_et_reprise` |
| 10 | Onglets A à M, vues 1920, 1366, tablette et mobile | ✅ | test 16, dans Chromium |
| 11, 11 A | Backtest, stress, ablation, validation glissante, test scellé, apport macro | ✅ | `test_60`, sur données fictives |
| 12 | Modules, API, canaux WebSocket, sécurité locale | ✅ | `test_canaux_separes_et_analyse_en_direct`, `test_securite_locale` |
| 13 | Les 40 assertions | ✅ | [RAPPORT_VALIDATION.md](docs/RAPPORT_VALIDATION.md) |
| 14 | `MACROFLOW.cmd`, serveur et tests en version Windows | ✅ | exécutés sous Wine 9.0 avec Python pour Windows |
| 14 | Scripts PowerShell | ✅ | exécutés avec PowerShell 7.7 sous Linux |
| 14 | PC Windows 10 ou 11 réel, Windows PowerShell 5.1, macOS | 🟦 | aucun disponible pendant le développement |
| 14 | Archive ZIP, extraite et lancée dans un dossier neuf | ✅ | voir « Tests effectués » |

## Fichiers livrés

- `MACROFLOW.cmd`, `scripts/` : lancement, arrêt, réinitialisation, tests, rapports.
- `server/macroflow/` : moteur, indicateurs, stratégies, risque, macro, GEX, statistiques, API.
- `web/src/` et `web/dist/` : interface, sources et version construite.
- `config/` : profil global, MES, MNQ, MGC.
- `samples/` : petit jeu vérifiable à la main, jeu long de 13 séances, exemples macro, options et flux.
- `tests/` : tests Python et trois parcours dans un navigateur.
- `docs/` : guides, méthodes, paramètres, sources, licences, API, rapports, limites.

## Tests effectués

Les chiffres à jour sont dans [docs/RAPPORT_VALIDATION.md](docs/RAPPORT_VALIDATION.md). Ils viennent d'exécutions réelles, sous Linux et avec Python pour Windows.

## Erreurs et points ouverts

Aucun test en échec connu. Les limites et résultats défavorables sont conservés dans [docs/LIMITES.md](docs/LIMITES.md).

## Prochaine étape

1. Premier lancement sur votre PC Windows :

   ```
   .\MACROFLOW.cmd
   ```

2. Vérification complète sur ce PC :

   ```
   .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
   .\.venv\Scripts\python.exe scripts\rapport.py
   ```

3. Synchronisation réelle du BLS depuis votre connexion, onglet **Conjoncture**, puis import d'un vrai tableau du BEA.
