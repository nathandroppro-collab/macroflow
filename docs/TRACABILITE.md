# Traçabilité des exigences

> Page écrite par `python scripts/generer_docs.py` à partir du code. Ne la modifiez pas à la main.

Chaque exigence du [cahier des charges](CAHIER_DES_CHARGES.md), l'endroit où la voir et ce qui la prouve. « n° 12 » désigne l'une des 40 assertions du chapitre 13. Les autres liens mènent au test qui vérifie la règle.

**285 exigences** : 278 exécutées et vérifiées, 0 implémentées mais non exécutées, 0 à faire, 7 dépendent d'un accès externe. S'y ajoutent 4 fonctions hors cahier.

« Exécuté et vérifié » veut dire que les tests cités passent dans la dernière exécution du [rapport de validation](RAPPORT_VALIDATION.md), sur données fictives sauf mention d'un essai réel. Cela ne dit rien d'un gain sur un marché réel : voir [LIMITES.md](LIMITES.md).

## 01 · Mission et règles prioritaires

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Suivre un signal, de la transaction qui l'a déclenché jusqu'à son résultat net | Marchés, Ordres et journal | [n° 15](../tests/test_11_19_moteur.py), [n° 16](../tests/test_16_navigateur.py), [navigateur, parcours complet](../tests/e2e/parcours.cjs), [executions identifiees et transactions distinctes](../tests/test_90_relecture.py) | exécuté et vérifié |
| Comprendre pourquoi un autre signal a été refusé | « Pourquoi le bot attend-il ? », Prochain refus | [n° 16](../tests/test_16_navigateur.py), [navigateur, guide en cinq minutes](../tests/e2e/guide.cjs), [a contexte et zone](../tests/test_96_regles.py) | exécuté et vérifié |
| 0 € à installer, utiliser et conserver : ni compte, ni clé, ni carte, ni essai, ni service payant | partout | [n° 19](../tests/test_11_19_moteur.py), [n° 26](../tests/test_20_27_macro_sources.py), [n° 27](../tests/test_20_27_macro_sources.py), [GUIDE_0_EURO.md](GUIDE_0_EURO.md) | exécuté et vérifié |
| Aucun connecteur commercial dans le code, les dépendances ou les réglages | requirements.txt, web/package.json | [n° 27](../tests/test_20_27_macro_sources.py) | exécuté et vérifié |
| Interface de données générique et remplaçable | adapters/base.py | [interfaces et profil en fichiers](../tests/test_80_flux_et_interfaces.py) | exécuté et vérifié |
| Nom MACROFLOW dans les écrans, documents, commandes, exports et métadonnées | partout | [nom et perimetre](../tests/test_93_conformite.py), [navigateur, parcours complet](../tests/e2e/parcours.cjs) | exécuté et vérifié |
| Accueil : « Explorer la démo », « Importer mes données », « Consulter la macro gratuite » | premier lancement | [navigateur, parcours complet](../tests/e2e/parcours.cjs), [navigateur, guide en cinq minutes](../tests/e2e/guide.cjs) | exécuté et vérifié |
| Aucune synchronisation externe obligatoire | partout | [n° 19](../tests/test_11_19_moteur.py), [n° 25](../tests/test_20_27_macro_sources.py) | exécuté et vérifié |
| Origine et heure de chaque mesure affichées | fiches, Sources et latence | [n° 28](../tests/test_28_34_analyse.py), [navigateur, écrans complétés](../tests/e2e/ecrans.cjs) | exécuté et vérifié |
| Source indisponible ou conditions modifiées : arrêt, explication, import local, aucune valeur inventée | Sources et latence | [n° 26](../tests/test_20_27_macro_sources.py), [resume du matin sans invention](../tests/test_90_relecture.py) | exécuté et vérifié |
| Frais et capital fictifs présentés comme hypothèses, jamais comme une somme à payer | atelier, fiche des contrats | [n° 27](../tests/test_20_27_macro_sources.py), [fiche des contrats](../tests/test_90_relecture.py), [couts supposes signales](../tests/test_90_relecture.py) | exécuté et vérifié |
| « Analyser maintenant » dès le premier écran, hausse, baisse et range séparés | barre persistante | [n° 28](../tests/test_28_34_analyse.py), [navigateur, parcours complet](../tests/e2e/parcours.cjs) | exécuté et vérifié |
| Interrupteur « Inclure le GEX dans l'analyse » dès le premier écran, éteint par défaut | barre persistante | [n° 35](../tests/test_35_40_gex.py), [navigateur, parcours complet](../tests/e2e/parcours.cjs) | exécuté et vérifié |
| Libellés et aide en français, noms techniques des paramètres en anglais | atelier, PARAMETRES.md | [n° 34](../tests/test_28_34_analyse.py), [messages d import en francais](../tests/test_80_flux_et_interfaces.py), [PARAMETRES.md](PARAMETRES.md) | exécuté et vérifié |

## 02 · Mandat et modes

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Démo synthétique à graine fixe, badge permanent « DONNÉES FICTIVES » | mode Démo | [n° 15](../tests/test_11_19_moteur.py), [n° 19](../tests/test_11_19_moteur.py), [navigateur, parcours complet](../tests/e2e/parcours.cjs) | exécuté et vérifié |
| Replay bougie par bougie ou transaction par transaction | mode Replay | [n° 15](../tests/test_11_19_moteur.py), [navigateur, parcours complet](../tests/e2e/parcours.cjs), [long jeu importable](../tests/test_70_exemples.py) | exécuté et vérifié |
| Backtest déterministe, portefeuille et chaque actif | Laboratoire | [n° 15](../tests/test_11_19_moteur.py), [etude macro et reactions](../tests/test_60_analyses_et_etudes.py), [laboratoire bornes drawdown export](../tests/test_90_relecture.py) | exécuté et vérifié |
| Simulation en continu, au rythme de l'horloge, sur scénario ou fichier local | Simulation continue | [fichier continu et reprise](../tests/test_50_complements.py), [flux autorisation et rattrapage](../tests/test_90_relecture.py) | exécuté et vérifié |
| Badges « SYNTHÉTIQUE » et « REPLAY » conservés à 1× | barre persistante | [n° 14](../tests/test_11_19_moteur.py), [n° 19](../tests/test_11_19_moteur.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| Données, comptes, ordres et statistiques isolés par mode | une base par mode | [n° 25](../tests/test_20_27_macro_sources.py), [arret du programme et reprise](../tests/test_50_complements.py) | exécuté et vérifié |
| « Démarrer le bot » ne démarre que la simulation ; aucune passerelle réelle, aucun mot de passe | barre persistante | [n° 19](../tests/test_11_19_moteur.py), [n° 27](../tests/test_20_27_macro_sources.py), [securite locale](../tests/test_80_flux_et_interfaces.py) | exécuté et vérifié |
| Observation : explique sans ouvrir de position | atelier, politique | [mode assiste et observation](../tests/test_50_complements.py) | exécuté et vérifié |
| Assisté : confirmation exigée, proposition périmée invalidée | atelier, politique | [mode assiste et observation](../tests/test_50_complements.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| Automatique : chaque ordre conforme est simulé, même contrôle du risque pour les trois politiques | atelier, politique | [n° 13](../tests/test_11_19_moteur.py), [mode assiste et observation](../tests/test_50_complements.py) | exécuté et vérifié |

## 03 · Instruments et plateforme

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Cockpit local dans Chrome sous Windows, sans service cloud | MACROFLOW.cmd | [n° 16](../tests/test_16_navigateur.py), [machines neuves, Windows, macOS et Linux](RAPPORT_VALIDATION.md) | exécuté et vérifié |
| Ticks, valeurs du tick et du point de MES, MNQ et MGC | fiche des contrats | [n° 07](../tests/test_01_10_calculs.py), [fiche des contrats](../tests/test_90_relecture.py), [navigateur, écrans complétés](../tests/e2e/ecrans.cjs) | exécuté et vérifié |
| Quantités entières, prix en ticks entiers, argent en cents | moteur | [n° 07](../tests/test_01_10_calculs.py), [n° 08](../tests/test_01_10_calculs.py), [n° 12](../tests/test_11_19_moteur.py) | exécuté et vérifié |
| ES, NQ, GC, ETF, CFD et XAU/USD jamais confondus avec les micros | import | [messages d import en francais](../tests/test_80_flux_et_interfaces.py), [chaine d options d un autre contrat](../tests/test_99_mesures.py) | exécuté et vérifié |
| Identifiant fournisseur, mois, dernière négociation, première notification, limites de séance | Sources et latence, Contrats suivis | [fiche des contrats](../tests/test_90_relecture.py), [navigateur, écrans complétés](../tests/e2e/ecrans.cjs) | exécuté et vérifié |
| Donnée critique absente : automatisation bloquée sur le contrat | Contrats suivis | [fiche des contrats](../tests/test_90_relecture.py), [flux differe etiquete](../tests/test_80_flux_et_interfaces.py) | exécuté et vérifié |
| Contrats fictifs évidents MES-DEMO, MNQ-DEMO, MGC-DEMO | démo | [n° 19](../tests/test_11_19_moteur.py) | exécuté et vérifié |
| Échéances admissibles listées, contrat au plus fort volume, deux séances de domination | Imports, Échéances | [n° 11](../tests/test_11_19_moteur.py), [changement d echeance dans un jeu](../tests/test_50_complements.py), [echeances admissibles listees](../tests/test_90_relecture.py) | exécuté et vérifié |
| Exclusion cinq jours de marché avant la première date limite, prioritaire ; passage forcé ; aucune échéance admissible | Imports, Échéances | [n° 11](../tests/test_11_19_moteur.py), [echeances admissibles listees](../tests/test_90_relecture.py), [symboles et echeances](../tests/test_91_formats.py) | exécuté et vérifié |
| Jamais de retour à une échéance plus ancienne, jamais de série ajustée, historique propre à la nouvelle échéance | moteur | [n° 11](../tests/test_11_19_moteur.py), [changement d echeance dans un jeu](../tests/test_50_complements.py) | exécuté et vérifié |
| Profils initiaux MES, MNQ et MGC, modifiables indépendamment | config/, atelier | [valeurs initiales du cahier des charges](../tests/test_93_conformite.py), [interfaces et profil en fichiers](../tests/test_80_flux_et_interfaces.py), [n° 34](../tests/test_28_34_analyse.py) | exécuté et vérifié |
| Comparaison avec une configuration commune, à coûts et séances égaux | Laboratoire, Seuils par actif ou communs | [seuils communs a couts egaux](../tests/test_99_mesures.py) | exécuté et vérifié |
| Heures en America/New_York, calendrier fournisseur en America/Chicago accepté | import | [n° 11](../tests/test_11_19_moteur.py), [calendrier fournisseur a chicago](../tests/test_80_flux_et_interfaces.py) | exécuté et vérifié |
| Fermeture anticipée : dernière entrée 20 minutes avant, sortie forcée 5 minutes avant | moteur | [n° 11](../tests/test_11_19_moteur.py), [calendrier fournisseur a chicago](../tests/test_80_flux_et_interfaces.py) | exécuté et vérifié |
| Calendrier inconnu : automatisation bloquée ; la démo a son propre calendrier | moteur | [n° 11](../tests/test_11_19_moteur.py), [n° 19](../tests/test_11_19_moteur.py) | exécuté et vérifié |
| Relecture directe des fiches de contrat sur le site du CME | LIMITES.md | [LIMITES.md](LIMITES.md) | **dépend d'un accès externe** |

## 04 · Contrat de données et qualité

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Temps en UTC, heure du marché et heure de Paris affichées, fuseaux IANA | barre persistante | [n° 11](../tests/test_11_19_moteur.py), [n° 20](../tests/test_20_27_macro_sources.py), [navigateur, parcours complet](../tests/e2e/parcours.cjs) | exécuté et vérifié |
| Barres [début, fin[ ; seuls les événements reçus et les barres closes sont donnés au moteur | moteur | [n° 11](../tests/test_11_19_moteur.py), [n° 15](../tests/test_11_19_moteur.py) | exécuté et vérifié |
| Ordre des égalités d'horodatage documenté | METHODES.md | [n° 15](../tests/test_11_19_moteur.py), [METHODES.md](METHODES.md) | exécuté et vérifié |
| Assistant CSV et Parquet : exemples, prévisualisation, fuseau, colonnes détectées, erreurs par ligne | Imports | [navigateur, imports](../tests/e2e/imports.cjs), [controle du fuseau](../tests/test_91_formats.py), [messages d import en francais](../tests/test_80_flux_et_interfaces.py), [petit jeu verifiable a la main](../tests/test_70_exemples.py) | exécuté et vérifié |
| Schémas transactions, cotations, bougies et métadonnées | Imports, modèles CSV | [petit jeu verifiable a la main](../tests/test_70_exemples.py), [autres exemples](../tests/test_70_exemples.py) | exécuté et vérifié |
| Réception absente : latence supposée annoncée, réception reconstruite | rapport d'import | [anomalies signalees](../tests/test_98_donnees_et_indicateurs.py), [import niveau a identique au moteur direct](../tests/test_50_complements.py) | exécuté et vérifié |
| Données retardées signalées | badge, Sources et latence | [flux differe etiquete](../tests/test_80_flux_et_interfaces.py) | exécuté et vérifié |
| Trous signalés : minute incomplète, entrées bloquées, réparation reconnue | journal, Imports | [n° 18](../tests/test_11_19_moteur.py), [trou de sequence repare ou non](../tests/test_98_donnees_et_indicateurs.py), [trous prouves d un historique](../tests/test_98_donnees_et_indicateurs.py) | exécuté et vérifié |
| Corrections et annulations : vue observée et vue corrigée, décisions passées intactes | Imports | [versions observee et corrigee](../tests/test_50_complements.py) | exécuté et vérifié |
| Tailles invalides, prix hors incrément, carnets croisés, doublons, séquences hors ordre | rapport d'import, anomalies | [anomalies signalees](../tests/test_98_donnees_et_indicateurs.py), [n° 12](../tests/test_11_19_moteur.py), [n° 18](../tests/test_11_19_moteur.py), [messages d import en francais](../tests/test_80_flux_et_interfaces.py) | exécuté et vérifié |
| Deux transactions identiques en prix, heure et volume restent distinctes | moteur | [anomalies signalees](../tests/test_98_donnees_et_indicateurs.py) | exécuté et vérifié |
| Bougies 1, 5, 15 et 60 minutes depuis la même source | graphique | [n° 11](../tests/test_11_19_moteur.py), [n° 17](../tests/test_11_19_moteur.py), [atr par unite de temps et entre seances](../tests/test_98_donnees_et_indicateurs.py) | exécuté et vérifié |
| Niveau A : transactions signées et cotations, codes d'agresseur vérifiés | Imports | [import niveau a identique au moteur direct](../tests/test_50_complements.py), [agresseurs estimes et codes inverses](../tests/test_50_complements.py) | exécuté et vérifié |
| Niveau B : estimation par les cotations antérieures, étiquetée, sinon inconnu | Imports, atelier | [agresseurs estimes et codes inverses](../tests/test_50_complements.py) | exécuté et vérifié |
| Niveau C : bougies seules, calculs approchés annoncés, Footprint et CVD coupés, aucun passage automatique | Imports | [n° 14](../tests/test_11_19_moteur.py), [n° 31](../tests/test_28_34_analyse.py) | exécuté et vérifié |
| Volume inconnu compté dans le total et le VWAP, jamais dans le delta ; part classée affichée | Footprint, fiches | [n° 02](../tests/test_01_10_calculs.py), [couverture exigee sur chaque barre](../tests/test_98_donnees_et_indicateurs.py), [part classee sur le graphique](../tests/test_90_relecture.py) | exécuté et vérifié |
| Mesure absente = « N/D », blocage expliqué, dernier horodatage de chaque flux | partout | [n° 14](../tests/test_11_19_moteur.py), [n° 31](../tests/test_28_34_analyse.py), [actif calme ou flux muet](../tests/test_95_annonces_et_flux.py) | exécuté et vérifié |
| Trou, horloge figée, déconnexion : entrées bloquées, protections actives | moteur | [n° 18](../tests/test_11_19_moteur.py), [saut d horloge](../tests/test_80_flux_et_interfaces.py), [incidents simules](../tests/test_50_complements.py) | exécuté et vérifié |

## 04 A · Données gratuites et traitement local

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Générateur de transactions signées et de cotations, scénarios reproductibles | démo | [n° 15](../tests/test_11_19_moteur.py), [scenarios nommes](../tests/test_11_19_moteur.py) | exécuté et vérifié |
| Lecteur de fichiers locaux complétés en continu | Imports, Fichier mis à jour en continu | [fichier continu et reprise](../tests/test_50_complements.py), [flux exemple](../tests/test_70_exemples.py) | exécuté et vérifié |
| Latence et débit mesurés, pic de volatilité compris | RAPPORT_CHARGE.md | [n° 24](../tests/test_20_27_macro_sources.py), [RAPPORT_CHARGE.md](RAPPORT_CHARGE.md) | exécuté et vérifié |
| Flux gratuit, officiel et autorisé de transactions CME ou COMEX : aucun identifié, aucun activé, et c'est écrit à l'écran | Sources et latence | [n° 19](../tests/test_11_19_moteur.py), [LIMITES.md](LIMITES.md) | **dépend d'un accès externe** |
| Capacités disponibles indiquées par symbole | Imports, Capacités par actif | [n° 14](../tests/test_11_19_moteur.py), [navigateur, imports](../tests/e2e/imports.cjs) | exécuté et vérifié |
| Donnée quotidienne ou différée jamais présentée comme instantanée | badges et statuts | [n° 14](../tests/test_11_19_moteur.py), [n° 19](../tests/test_11_19_moteur.py), [flux differe etiquete](../tests/test_80_flux_et_interfaces.py) | exécuté et vérifié |
| Mises à jour du carnet jamais comptées comme volume | moteur | [n° 17](../tests/test_11_19_moteur.py) | exécuté et vérifié |
| Registre des sources : adresse, accès, vérification, conditions, coût, limites, fréquence, droits | Sources et latence, SOURCES.md | [n° 27](../tests/test_20_27_macro_sources.py), [navigateur, écrans complétés](../tests/e2e/ecrans.cjs), [SOURCES.md](SOURCES.md) | exécuté et vérifié |
| Liste blanche de domaines, limite de requêtes, cache, date du prochain essai | Sources et latence | [n° 26](../tests/test_20_27_macro_sources.py), [n° 27](../tests/test_20_27_macro_sources.py) | exécuté et vérifié |
| Chemin de décision sans HTTP, base analytique, IA ni navigateur ; interface fermée sans effet | moteur | [n° 17](../tests/test_11_19_moteur.py), [n° 25](../tests/test_20_27_macro_sources.py) | exécuté et vérifié |
| Chemin d'affichage : WebSocket différentiel, 20 à 50 ms, mode économe 100 ou 250 ms | Sources et latence, Rythme | [n° 17](../tests/test_11_19_moteur.py), [n° 24](../tests/test_20_27_macro_sources.py), [navigateur, guide en cinq minutes](../tests/e2e/guide.cjs), [canaux separes et analyse en direct](../tests/test_60_analyses_et_etudes.py) | exécuté et vérifié |
| Alerte critique diffusée aussitôt ; client lent resynchronisé par instantané, aucune transaction perdue | serveur | [mesures du navigateur et alerte immediate](../tests/test_93_conformite.py), [n° 17](../tests/test_11_19_moteur.py), [canaux separes et analyse en direct](../tests/test_60_analyses_et_etudes.py), [bande des transactions bornee](../tests/test_90_relecture.py) | exécuté et vérifié |
| À chaque tick : aperçu, stops, objectifs, annulations ; restrictions d'annonce aussi par minuterie | moteur | [minuterie sans aucun tick](../tests/test_95_annonces_et_flux.py), [n° 20](../tests/test_20_27_macro_sources.py), [n° 22](../tests/test_20_27_macro_sources.py), [prix d execution et latence](../tests/test_96_regles.py) | exécuté et vérifié |
| Variante intrabougie distincte, éteinte par défaut, réservée au tick par tick | atelier, Laboratoire | [variante intrabougie](../tests/test_50_complements.py) | exécuté et vérifié |
| Heures séparées : marché, fournisseur, réception, décodage, traitement, envoi, navigateur, première image | Sources et latence | [mesures du navigateur et alerte immediate](../tests/test_93_conformite.py), [n° 24](../tests/test_20_27_macro_sources.py), [fichier continu et reprise](../tests/test_50_complements.py) | exécuté et vérifié |
| Horloge monotone pour les durées, dérive surveillée, décalage du navigateur avec incertitude, « délai inconnu » sinon | Sources et latence | [mesures du navigateur et alerte immediate](../tests/test_93_conformite.py), [n° 24](../tests/test_20_27_macro_sources.py), [saut d horloge](../tests/test_80_flux_et_interfaces.py) | exécuté et vérifié |
| Médiane, p95, p99, maximum, nombre et période sur 60 s et 15 min, par symbole | Sources et latence | [n° 24](../tests/test_20_27_macro_sources.py), [depassements de delai comptes](../tests/test_90_relecture.py) | exécuté et vérifié |
| Inactivité d'un actif distinguée d'une perte de connexion | « Pourquoi », Sources et latence | [actif calme ou flux muet](../tests/test_95_annonces_et_flux.py) | exécuté et vérifié |
| Objectif p99 ≤ 5 ms à 1×, 5× et 10×, trois actifs, matériel et version publiés, mesures avant et après | RAPPORT_CHARGE.md | [n° 24](../tests/test_20_27_macro_sources.py), [RAPPORT_CHARGE.md](RAPPORT_CHARGE.md) | exécuté et vérifié |
| Mode fluide et mode économe comparés sur la même machine | RAPPORT_CHARGE.md | [RAPPORT_CHARGE.md](RAPPORT_CHARGE.md) | exécuté et vérifié |
| Reprise au dernier point de contrôle, dédoublonnage, aucun ordre dupliqué pendant le rattrapage | simulation continue | [n° 18](../tests/test_11_19_moteur.py), [fichier continu et reprise](../tests/test_50_complements.py), [arret du programme et reprise](../tests/test_50_complements.py) | exécuté et vérifié |
| Cohérence du portefeuille vérifiée avant de réarmer | Réconcilier | [n° 12](../tests/test_11_19_moteur.py), [n° 18](../tests/test_11_19_moteur.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| Aucun basculement silencieux de source ; changement de provenance affiché | journal | [mesures du navigateur et alerte immediate](../tests/test_93_conformite.py), [n° 18](../tests/test_11_19_moteur.py) | exécuté et vérifié |

## 04 B · Centre de macroéconomie

| Exigence | Où | Preuve | État |
|---|---|---|---|
| BLS : API v1 sans inscription, identifiants et transformations contrôlés, un niveau n'est jamais un taux | Conjoncture | [n° 26](../tests/test_20_27_macro_sources.py), [bls en une requete](../tests/test_90_relecture.py), [un taux varie en points](../tests/test_90_relecture.py), essai réel du 24/12/2026 | exécuté et vérifié |
| BLS : flux RSS et calendrier ICS, implémentés, refusés aux programmes sans contact (HTTP 403) | Sources et latence, import ICS | [n° 26](../tests/test_20_27_macro_sources.py), essai réel du 24/12/2026 | **dépend d'un accès externe** |
| Réserve fédérale : flux RSS de politique monétaire et de discours, liens FOMC et communiqués | Conjoncture | [n° 26](../tests/test_20_27_macro_sources.py), [publications rattachees au calendrier](../tests/test_80_flux_et_interfaces.py), essai réel du 24/12/2026 | exécuté et vérifié |
| Trésor : courbes nominale et réelle quotidiennes en XML, dates alignées, étiquette « QUOTIDIEN » | Conjoncture | [n° 19](../tests/test_11_19_moteur.py), [n° 26](../tests/test_20_27_macro_sources.py), essai réel du 24/12/2026 | exécuté et vérifié |
| BEA : PIB et PCE par fichiers officiels gratuits, lien vers le calendrier | Conjoncture, Importer une série | [vrais tableaux du bea](../tests/test_90_relecture.py), [fichiers complets du bea](../tests/test_90_relecture.py), essai réel du 24/12/2026 | exécuté et vérifié |
| Fourchette cible des Fed Funds et taux effectif | Conjoncture, Résumé du matin | [fourchette cible decodee et verifiee](../tests/test_97_banques_centrales.py), [fourchette et options dans l application](../tests/test_97_banques_centrales.py), essai réel du 24/12/2026 | exécuté et vérifié |
| Modèle CSV des événements et prévisions, import ICS | Imports, modèles | [macro csv attachee a un jeu](../tests/test_60_analyses_et_etudes.py), [csv precision fuseau et fournisseur](../tests/test_95_annonces_et_flux.py), [navigateur, imports](../tests/e2e/imports.cjs) | exécuté et vérifié |
| « Estimation personnelle » horodatée, séparée du consensus ; aucun consensus fabriqué | Macro et calendrier | [n° 21](../tests/test_20_27_macro_sources.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| « Synchroniser les sources gratuites », rafraîchissement au rythme autorisé, requêtes conditionnelles, attente progressive | Conjoncture | [n° 26](../tests/test_20_27_macro_sources.py), [options eteintes puis choisies](../tests/test_97_banques_centrales.py) | exécuté et vérifié |
| Date économique, dernière réception, délai, dernière réussite, prochain contrôle ; badge « ancien » en panne | Conjoncture, Sources | [n° 26](../tests/test_20_27_macro_sources.py), [navigateur, écrans complétés](../tests/e2e/ecrans.cjs) | exécuté et vérifié |
| Inflation : CPI, Core CPI, PPI, PCE, Core PCE, mensuel et annuel, CVS et non CVS | Conjoncture | [bls en une requete](../tests/test_90_relecture.py), [fichiers complets du bea](../tests/test_90_relecture.py), [resume du matin sans invention](../tests/test_90_relecture.py) | exécuté et vérifié |
| Emploi : NFP, chômage, salaires, JOLTS, révisions séparées | Conjoncture | [bls en une requete](../tests/test_90_relecture.py), [resume du matin sans invention](../tests/test_90_relecture.py) | exécuté et vérifié |
| Allocations chômage : le site du ministère du Travail refuse les programmes ; import du CSV de FRED prévu | Conjoncture, Importer une série | [allocations chomage par fichier](../tests/test_60_analyses_et_etudes.py), essai réel du 24/12/2026 | **dépend d'un accès externe** |
| Activité : ventes au détail du Census ; PIB, consommation et production industrielle par fichiers officiels ; ISM et PMI par import autorisé | Conjoncture | [ventes au detail du census](../tests/test_97_banques_centrales.py), [ventes au detail dans l application](../tests/test_97_banques_centrales.py), [fichiers complets du bea](../tests/test_90_relecture.py), [fichier xml de la reserve federale](../tests/test_90_relecture.py), [series importees](../tests/test_60_analyses_et_etudes.py), essai réel du 24/12/2026 | exécuté et vérifié |
| FOMC : décision, conférence et compte rendu représentés séparément ; projections par lien | Macro et calendrier | [annonces reconnues par leur titre](../tests/test_95_annonces_et_flux.py), [n° 22](../tests/test_20_27_macro_sources.py), [publications rattachees au calendrier](../tests/test_80_flux_et_interfaces.py) | exécuté et vérifié |
| Options BCE, Banque d'Angleterre et Banque du Japon, éteintes par défaut, jamais prioritaires sur la Fed | Sources et latence | [options eteintes puis choisies](../tests/test_97_banques_centrales.py), [messages americains prioritaires](../tests/test_97_banques_centrales.py), essai réel du 24/12/2026 | exécuté et vérifié |
| Rendements à 2 et 10 ans, écart en points de base, taux réel, compensation d'inflation à même date | Conjoncture | [n° 26](../tests/test_20_27_macro_sources.py), [resume du matin sans invention](../tests/test_90_relecture.py) | exécuté et vérifié |
| Séries sans accès gratuit nommées comme indisponibles | Conjoncture | [resume du matin sans invention](../tests/test_90_relecture.py), [fourchette et options dans l application](../tests/test_97_banques_centrales.py) | exécuté et vérifié |
| Événement versionné : identifiants, période, unité, transformation, horaire, précision, fuseau, heures de publication, de réception et d'affichage | détail d'une annonce | [n° 21](../tests/test_20_27_macro_sources.py), [csv precision fuseau et fournisseur](../tests/test_95_annonces_et_flux.py), [nom et perimetre](../tests/test_93_conformite.py) | exécuté et vérifié |
| Messages originaux conservés quand la licence l'autorise | var/cache/sources/originaux | [messages originaux conserves](../tests/test_93_conformite.py) | exécuté et vérifié |
| CPI mensuel et annuel jamais fusionnés ; reports, annulations, horaires approximatifs, annonces simultanées | Macro et calendrier | [n° 22](../tests/test_20_27_macro_sources.py), [horaire approximatif marge ajoutee](../tests/test_95_annonces_et_flux.py), [heure inconnue suspend jusqu a verification](../tests/test_95_annonces_et_flux.py), [un taux varie en points](../tests/test_90_relecture.py) | exécuté et vérifié |
| Consensus figé avant publication et réception ; heure incertaine : borne prudente et incertitude marquée | détail d'une annonce | [n° 21](../tests/test_20_27_macro_sources.py), [consensus incertain signale](../tests/test_95_annonces_et_flux.py) | exécuté et vérifié |
| Chaque révision gardée avec sa propre date de réception | Conjoncture, Résumé du matin | [n° 21](../tests/test_20_27_macro_sources.py), [relecture des quinze derniers jours](../tests/test_97_banques_centrales.py), [resume du matin sans invention](../tests/test_90_relecture.py) | exécuté et vérifié |
| Surprise brute, révision, surprise standardisée sur 24 (minimum 12), N/D si l'écart type est nul | Macro et calendrier | [n° 21](../tests/test_20_27_macro_sources.py) | exécuté et vérifié |
| Aucune règle « chiffre donc sens » ; hypothèse étiquetée, événements proches montrés | Réaction des marchés | [n° 23](../tests/test_20_27_macro_sources.py), [etude macro et reactions](../tests/test_60_analyses_et_etudes.py) | exécuté et vérifié |
| Résumé par règles locales, sources et heure, hors du moteur de décision | Macro et calendrier, Conjoncture | [resume du matin sans invention](../tests/test_90_relecture.py), [n° 25](../tests/test_20_27_macro_sources.py) | exécuté et vérifié |

## 05 · Les six indicateurs

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Double calcul indépendant : VWAP, écart type, CVD, quatre ATR, RVOL, profils, pente et scores retrouvés depuis les transactions brutes | moteur | [indicateurs et scores retrouves depuis les transactions](../tests/test_92_double_calcul.py) | exécuté et vérifié |
| Chaque paramètre modifiable, validé par le moteur, exportable et versionné, avec unité, bornes, préchauffage et valeur effective | atelier | [n° 34](../tests/test_28_34_analyse.py), [navigateur, interactions](../tests/e2e/interactions.cjs), [PARAMETRES.md](PARAMETRES.md) | exécuté et vérifié |
| Nouvelle version au prochain cycle ; trade ouvert et passé intacts ; durcissement du risque immédiat | atelier | [reglages a chaud](../tests/test_50_complements.py) | exécuté et vérifié |
| VWAP et variance pondérée, HLC3 avec avertissement en bougies, volume nul = N/D | 5.1 | [n° 01](../tests/test_01_10_calculs.py), [n° 14](../tests/test_11_19_moteur.py) | exécuté et vérifié |
| Bandes à ±1, ±2 et ±3 écarts-types, autour des prix | 5.1 | [n° 01](../tests/test_01_10_calculs.py), [vwap hebdomadaire bandes et pente](../tests/test_98_donnees_et_indicateurs.py) | exécuté et vérifié |
| VWAP hebdomadaire selon le calendrier, deux ancrages : heure, événement, pivot confirmé | 5.1 | [vwap hebdomadaire bandes et pente](../tests/test_98_donnees_et_indicateurs.py), [ancrages evenement et pivot](../tests/test_50_complements.py) | exécuté et vérifié |
| Distance en points, ticks et %, z-score, pente S sans franchir la remise à zéro | fiche VWAP | [indicateurs et scores retrouves depuis les transactions](../tests/test_92_double_calcul.py), [vwap hebdomadaire bandes et pente](../tests/test_98_donnees_et_indicateurs.py), [n° 28](../tests/test_28_34_analyse.py), [n° 34](../tests/test_28_34_analyse.py) | exécuté et vérifié |
| Profil : séance précédente, séance en formation, composite de cinq séances | 5.2 | [composite zone de valeur et noeuds](../tests/test_98_donnees_et_indicateurs.py), [n° 34](../tests/test_28_34_analyse.py) | exécuté et vérifié |
| POC, VAH, VAL, égalités, rangées vides, zone de valeur de 50 à 95 % | 5.2 | [n° 05](../tests/test_01_10_calculs.py), [composite zone de valeur et noeuds](../tests/test_98_donnees_et_indicateurs.py) | exécuté et vérifié |
| HVN et LVN en option, lissés sur trois rangées, bords écartés | 5.2 | [composite zone de valeur et noeuds](../tests/test_98_donnees_et_indicateurs.py) | exécuté et vérifié |
| Niveaux de la veille figés toute la séance ; profil final du jour jamais lu en cours de séance | 5.2 | [n° 11](../tests/test_11_19_moteur.py), [n° 30](../tests/test_28_34_analyse.py) | exécuté et vérifié |
| Delta, CVD, delta relatif D, chandeliers CVD, part classée | 5.3 | [n° 02](../tests/test_01_10_calculs.py), [n° 17](../tests/test_11_19_moteur.py), [part classee sur le graphique](../tests/test_90_relecture.py) | exécuté et vérifié |
| D3 sur trois minutes closes, couverture minimale de 90 % sur chaque barre | 5.3 | [n° 02](../tests/test_01_10_calculs.py), [couverture exigee sur chaque barre](../tests/test_98_donnees_et_indicateurs.py) | exécuté et vérifié |
| Divergences entre pivots confirmés, datées de la confirmation, 30 barres au plus, annotation seule | 5.3 | [divergence datee de sa confirmation](../tests/test_98_donnees_et_indicateurs.py) | exécuté et vérifié |
| Footprint : vendeurs à gauche, acheteurs à droite, inconnu, volume, delta, POC de barre | Footprint | [n° 06](../tests/test_01_10_calculs.py), [n° 17](../tests/test_11_19_moteur.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| Déséquilibres diagonaux, volume dominant minimal, dénominateur nul ignoré, empilement | 5.4 | [n° 06](../tests/test_01_10_calculs.py) | exécuté et vérifié |
| Absorption possible, confirmée à la clôture suivante, amplitude nulle écartée, sans étiquette d'institution | 5.4 | [absorption possible puis confirmee](../tests/test_98_donnees_et_indicateurs.py), [scenarios nommes](../tests/test_11_19_moteur.py) | exécuté et vérifié |
| RVOL par barre et cumulé, 20 séances (10 à 60), jamais le cumul d'une journée entière | 5.5 | [n° 03](../tests/test_01_10_calculs.py), [references du rvol sans creneau incomplet](../tests/test_98_donnees_et_indicateurs.py) | exécuté et vérifié |
| RVOL : jour férié, clôture anticipée, créneau incomplet, référence nulle ; dates des références montrées | 5.5, fiche RVOL | [n° 03](../tests/test_01_10_calculs.py), [references du rvol sans creneau incomplet](../tests/test_98_donnees_et_indicateurs.py), [trou de sequence repare ou non](../tests/test_98_donnees_et_indicateurs.py), [n° 28](../tests/test_28_34_analyse.py) | exécuté et vérifié |
| ATR de Wilder à 1, 5, 15 et 60 minutes, gaps, séances précédentes du même contrat, jamais un sens de trade | 5.6 | [n° 04](../tests/test_01_10_calculs.py), [atr par unite de temps et entre seances](../tests/test_98_donnees_et_indicateurs.py) | exécuté et vérifié |

## 05 A · « Analyser maintenant »

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Gratuit, local, utilisable bot arrêté, aucun ordre soumis, modifié ou annulé | barre persistante | [n° 28](../tests/test_28_34_analyse.py) | exécuté et vérifié |
| Trois actifs ou un seul, scalping, day trading ou les deux, horizons réglables | barre persistante, atelier | [n° 28](../tests/test_28_34_analyse.py), [horizons reglables dans l atelier](../tests/test_90_relecture.py), [navigateur, écrans complétés](../tests/e2e/ecrans.cjs) | exécuté et vérifié |
| Vue complète en moins de 20 s, cible 10 s, aucun délai artificiel, p50, p95, maximum et dépassements | Sources et latence, RAPPORT_CHARGE.md | [n° 32](../tests/test_28_34_analyse.py), [depassements de delai comptes](../tests/test_90_relecture.py), [RAPPORT_CHARGE.md](RAPPORT_CHARGE.md) | exécuté et vérifié |
| À 20 s : lignes prêtes visibles, retardataires identifiés, relance ciblée ; une tâche tardive n'écrase rien | Analyse | [n° 32](../tests/test_28_34_analyse.py) | exécuté et vérifié |
| Étapes réelles, compteur, annulation, double clic sans second calcul | barre persistante | [n° 28](../tests/test_28_34_analyse.py), [navigateur, écrans complétés](../tests/e2e/ecrans.cjs) | exécuté et vérifié |
| Démarrage à froid : préparation, séances manquantes et cache montrés à part | écran d'attente, Sources | [n° 32](../tests/test_28_34_analyse.py), [RAPPORT_CHARGE.md](RAPPORT_CHARGE.md) | exécuté et vérifié |
| Instant figé, versions figées, barres déjà closes seulement, dernier prix à part | rapport d'analyse | [n° 28](../tests/test_28_34_analyse.py), [n° 30](../tests/test_28_34_analyse.py) | exécuté et vérifié |
| « À actualiser » après une nouvelle bougie ; bouton utilisable en pause ou pendant une suspension | Marchés | [navigateur, interactions](../tests/e2e/interactions.cjs), [n° 34](../tests/test_28_34_analyse.py), [n° 40](../tests/test_35_40_gex.py) | exécuté et vérifié |
| « DÉMO FICTIVE », « REPLAY DU… », « DIFFÉRÉ DE… » ; fenêtre projetée depuis la date des données | rapport d'analyse | [n° 14](../tests/test_11_19_moteur.py), [flux differe etiquete](../tests/test_80_flux_et_interfaces.py), [n° 28](../tests/test_28_34_analyse.py) | exécuté et vérifié |
| Donnée périmée : ancien résultat daté, « actualisation impossible » | Marchés | [actualisation impossible](../tests/test_60_analyses_et_etudes.py) | exécuté et vérifié |
| Scénario dominant, écart en points, qualité, indicateurs exploitables sur six, heure de fin, horizons divergents écrits | Marchés, Analyse | [n° 28](../tests/test_28_34_analyse.py), [n° 34](../tests/test_28_34_analyse.py), [navigateur, parcours complet](../tests/e2e/parcours.cjs) | exécuté et vérifié |
| Scores /100 sans symbole % ; probabilités seulement après validation | Marchés, Analyse | [n° 31](../tests/test_28_34_analyse.py), [navigateur, parcours complet](../tests/e2e/parcours.cjs) | exécuté et vérifié |
| Six fiches : valeur, précédente, variation, unité, heure, provenance, règle, seuils, rôle, état, calcul | « Pourquoi ce résultat ? » | [n° 28](../tests/test_28_34_analyse.py), [navigateur, parcours complet](../tests/e2e/parcours.cjs) | exécuté et vérifié |
| Un clic sur un seuil ouvre le bon réglage ; aucun seuil dupliqué dans le navigateur | fiches, atelier | [n° 34](../tests/test_28_34_analyse.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| Maintien et rejet d'une borne, sans compter un franchissement comme une cassure | fiche Volume Profile | [rejet d une borne](../tests/test_95_annonces_et_flux.py) | exécuté et vérifié |
| Épuisement facultatif du Footprint, information sans effet sur le score | fiche Footprint | [epuisement du footprint](../tests/test_90_relecture.py) | exécuté et vérifié |
| Deux arguments, un facteur contraire, niveaux qui changeraient l'analyse, prochaine annonce, spread, filtres | « Pourquoi ce résultat ? » | [n° 28](../tests/test_28_34_analyse.py), [n° 34](../tests/test_28_34_analyse.py), [navigateur, écrans complétés](../tests/e2e/ecrans.cjs) | exécuté et vérifié |
| Formules V, P, C, F, flux, direction, activité, volatilité, impulsion et R | analysis/scanner.py | [indicateurs et scores retrouves depuis les transactions](../tests/test_92_double_calcul.py), [n° 29](../tests/test_28_34_analyse.py), [n° 34](../tests/test_28_34_analyse.py), [rejet d une borne](../tests/test_95_annonces_et_flux.py) | exécuté et vérifié |
| Total exact de 100, plancher de 1, plus fort reste, ex æquo, indécis, contradictoires | analysis/scoring.py | [n° 29](../tests/test_28_34_analyse.py) | exécuté et vérifié |
| Donnée requise absente : trois scores N/D, informations exploitables listées | Analyse | [n° 31](../tests/test_28_34_analyse.py), [trou de sequence repare ou non](../tests/test_98_donnees_et_indicateurs.py) | exécuté et vérifié |
| Bande de range figée, classes hausse, baisse et range, bornes incluses | rapport d'analyse | [n° 30](../tests/test_28_34_analyse.py) | exécuté et vérifié |
| « Horizon hors séance » ; fenêtres interrompues et changements d'échéance exclus ; résultat rapproché sans recalcul | Historique des analyses | [n° 30](../tests/test_28_34_analyse.py), [n° 34](../tests/test_28_34_analyse.py), [exemples sans interruption](../tests/test_99_mesures.py) | exécuté et vérifié |
| Régression logistique multinomiale régularisée, standardisation apprise en développement | Laboratoire, Préparer les probabilités | [n° 33](../tests/test_28_34_analyse.py) | exécuté et vérifié |
| Découpage 60/20/20, calibration par température, purge, aucun clic compté comme observation | Laboratoire | [n° 33](../tests/test_28_34_analyse.py), [decoupage chronologique](../tests/test_99_mesures.py), [exemples sans interruption](../tests/test_99_mesures.py) | exécuté et vérifié |
| Fiabilité par tranche, effectifs, incertitude, Brier, perte logarithmique, comparaison à la référence | Laboratoire | [n° 33](../tests/test_28_34_analyse.py) | exécuté et vérifié |
| Seuils avant affichage (60 séances, 300 observations, 30 par classe, calibration ≤ 0,08), réglables et figés dans la fiche | atelier, Laboratoire | [n° 33](../tests/test_28_34_analyse.py), [criteres des modeles reglables et figes](../tests/test_90_relecture.py) | exécuté et vérifié |
| Trois probabilités, total 100 %, plus fort reste au dixième, sans plancher | Analyse | [n° 33](../tests/test_28_34_analyse.py), [n° 39](../tests/test_35_40_gex.py) | exécuté et vérifié |
| Dérive et validité de 30 séances ; sinon retour aux scores | Analyse | [n° 31](../tests/test_28_34_analyse.py), [derive des modeles](../tests/test_60_analyses_et_etudes.py) | exécuté et vérifié |
| Probabilités sur données réelles : historique réel, signé et autorisé nécessaire ; la démo ne les débloque jamais | LIMITES.md | [n° 33](../tests/test_28_34_analyse.py), [n° 39](../tests/test_35_40_gex.py), [LIMITES.md](LIMITES.md) | **dépend d'un accès externe** |
| Historique archivé avant le résultat, exports JSON et CSV complets, qualité mesurée à part des trades | Analyse, Historique | [n° 30](../tests/test_28_34_analyse.py), [n° 40](../tests/test_35_40_gex.py) | exécuté et vérifié |
| API /analyses, /models/validate, progression sur un canal distinct, cache par versions | API.md | [api et modules exiges](../tests/test_99_mesures.py), [canaux separes et analyse en direct](../tests/test_60_analyses_et_etudes.py), [API.md](API.md) | exécuté et vérifié |
| Démo avec un exemple complet, un contradictoire et un incomplet | scénarios | [n° 34](../tests/test_28_34_analyse.py), [n° 31](../tests/test_28_34_analyse.py), [scenarios nommes](../tests/test_11_19_moteur.py) | exécuté et vérifié |

## 05 B · Gamma Exposure facultatif

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Interrupteur accessible au clavier, mémorisé par profil, distinct du calque des niveaux | barre persistante, Options · GEX | [n° 35](../tests/test_35_40_gex.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| Éteint : aucune lecture de chaîne ni de modèle, résultat identique à la version à six indicateurs | Analyse | [n° 35](../tests/test_35_40_gex.py) | exécuté et vérifié |
| Allumé : référence conservée, statut exclu, indisponible, informatif ou intégré, et sa cause | Marchés, Analyse | [n° 36](../tests/test_35_40_gex.py), [gex integre de bout en bout](../tests/test_60_analyses_et_etudes.py) | exécuté et vérifié |
| Changement en cours de calcul : branche gamma invalidée, réponse tardive ignorée | Analyse | [n° 40](../tests/test_35_40_gex.py) | exécuté et vérifié |
| Exemple fictif hors ligne, badge « GEX FICTIF », import CSV et Parquet, modèle, erreurs par ligne | Options · GEX | [n° 36](../tests/test_35_40_gex.py), [autres exemples](../tests/test_70_exemples.py), [navigateur, imports](../tests/e2e/imports.cjs) | exécuté et vérifié |
| Identification complète d'une option, positions nettes signées avec méthode et heure | Options · GEX | [n° 37](../tests/test_35_40_gex.py), [autres exemples](../tests/test_70_exemples.py) | exécuté et vérifié |
| Chaîne ES, NQ ou GC : référence distincte, informative, jamais transposée | Options · GEX | [chaine d options d un autre contrat](../tests/test_99_mesures.py) | exécuté et vérifié |
| Fraîcheurs indépendantes, « veille » affichée, un recalcul ne rajeunit rien, aucune publication future | Options · GEX | [n° 38](../tests/test_35_40_gex.py), [gex releves successifs et cadences](../tests/test_60_analyses_et_etudes.py) | exécuté et vérifié |
| Black-76 pour les options européennes ; américaines sans gamma fiable, expirées, doublons et valeurs non finies écartées | gex/core.py | [n° 37](../tests/test_35_40_gex.py) | exécuté et vérifié |
| Exposition brute = \|gamma\| × OI × M × F² × 0,01 ; nette signée ; put acheté à gamma positif ; signe inconnu = N/D | Options · GEX | [n° 37](../tests/test_35_40_gex.py) | exécuté et vérifié |
| Préparation de séance ou recalcul dynamique, strikes 5 s, niveaux 10 s, réglables | Options · GEX | [gex releves successifs et cadences](../tests/test_60_analyses_et_etudes.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| Histogramme, carte thermique, historique, 0DTE, murs et ex æquo, distances | Options · GEX | [n° 37](../tests/test_35_40_gex.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| Gamma Flip : recalcul à chaque prix, ±5 % réglable, racines multiples, motif si absent, sensibilité | Options · GEX | [n° 38](../tests/test_35_40_gex.py) | exécuté et vérifié |
| Régime positif : amortissement possible ; négatif : amplification possible ; jamais un sens | Options · GEX | [n° 38](../tests/test_35_40_gex.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| Colonnes « Sans GEX », « Avec GEX » et « Écart en points », N/D si informatif | Analyse | [n° 36](../tests/test_35_40_gex.py), [n° 39](../tests/test_35_40_gex.py), [gex integre de bout en bout](../tests/test_60_analyses_et_etudes.py) | exécuté et vérifié |
| Second modèle par actif et horizon, comparé sur les mêmes fenêtres, « Apport du GEX non démontré » sinon | Laboratoire | [n° 39](../tests/test_35_40_gex.py), [modele enrichi sur donnees fictives](../tests/test_60_analyses_et_etudes.py) | exécuté et vérifié |
| Hypothèses manuelles isolées dans un bac à sable | Options · GEX | [bac a sable isole](../tests/test_35_40_gex.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| « Revenir aux six indicateurs » sans effacer les imports ; champs gex_* dans le journal et les exports | atelier | [n° 40](../tests/test_35_40_gex.py), [navigateur, écrans complétés](../tests/e2e/ecrans.cjs) | exécuté et vérifié |
| Chaîne d'options réelle : fichier autorisé nécessaire | LIMITES.md | [LIMITES.md](LIMITES.md) | **dépend d'un accès externe** |

## 06 · Règles d'entrée

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Détection, déclenchement et sortie séparés ; mêmes signaux pour les trois styles | moteur | [etude isolee memes entrees de reference](../tests/test_96_regles.py), [sorties par mode](../tests/test_96_regles.py) | exécuté et vérifié |
| États ATTENTE à BLOQUÉ, avec heure et motif, sur barre close | Marchés | [n° 10](../tests/test_01_10_calculs.py), [n° 16](../tests/test_16_navigateur.py), [navigateur, parcours complet](../tests/e2e/parcours.cjs) | exécuté et vérifié |
| A1. Contrôles préalables, mesure reçue, seuil et action corrective | « Pourquoi le bot attend-il ? » | [n° 14](../tests/test_11_19_moteur.py), [navigateur, parcours complet](../tests/e2e/parcours.cjs) | exécuté et vérifié |
| A2. Contexte : pente S, clôtures 5 et 15 minutes déjà closes | stratégie A | [a contexte et zone](../tests/test_96_regles.py), [a seuils inclus](../tests/test_96_regles.py), [n° 11](../tests/test_11_19_moteur.py) | exécuté et vérifié |
| A3. Zone figée, tolérance, niveau de la veille à moins de 0,50 ATR, départ de l'extérieur, contact | stratégie A | [a contexte et zone](../tests/test_96_regles.py), [a seuils inclus](../tests/test_96_regles.py), [a signal de reference](../tests/test_96_regles.py) | exécuté et vérifié |
| A4. Confirmation simultanée sur trois barres au plus, invalidation prioritaire | stratégie A | [a confirmation simultanee](../tests/test_96_regles.py), [a trois barres puis expiration](../tests/test_96_regles.py), [a invalidation prioritaire](../tests/test_96_regles.py) | exécuté et vérifié |
| A5. Ordre stop un tick au-delà, deux minutes, jamais réactivé, annulé si l'invalidation casse ou si un blocage apparaît | stratégie A | [validite de deux minutes sans reactivation](../tests/test_96_regles.py), [creux d invalidation casse avant le declenchement](../tests/test_96_regles.py), [blocage pendant l attente](../tests/test_96_regles.py) | exécuté et vérifié |
| A6. Stop derrière la séquence, minimum 0,50 ATR 1 min, maximum 1,50 ATR 5 min, jamais éloigné | stratégie A | [a signal de reference](../tests/test_96_regles.py), [a stop minimal maximal](../tests/test_96_regles.py), [stop jamais eloigne apres execution](../tests/test_96_regles.py) | exécuté et vérifié |
| A7. Espace d'au moins 1 R avant le prochain niveau ; variante si non mesurable | stratégie A | [a espace disponible](../tests/test_96_regles.py) | exécuté et vérifié |
| A8. Vente : miroir exact, testé à part | stratégie A | [a signal de reference](../tests/test_96_regles.py), [a confirmation simultanee](../tests/test_96_regles.py), [n° 10](../tests/test_01_10_calculs.py) | exécuté et vérifié |
| A9. Long et court simultanés : deux refus ; VWAP plat : attente | moteur | [conflit de sens et priorite a](../tests/test_96_regles.py), [scenarios nommes](../tests/test_11_19_moteur.py) | exécuté et vérifié |
| B. Plage de 15 minutes, cassure 5 minutes avec volume, nouveau test, un essai par niveau, éteinte par défaut | stratégie B | [b cassure et nouveau test](../tests/test_96_regles.py), [strategie b et actif non negocie](../tests/test_50_complements.py) | exécuté et vérifié |
| B. Journal séparé, priorité à A dans le même sens | journal | [conflit de sens et priorite a](../tests/test_96_regles.py), [strategie b et actif non negocie](../tests/test_50_complements.py) | exécuté et vérifié |

## 06 A · Filtre macroéconomique

| Exigence | Où | Preuve | État |
|---|---|---|---|
| CPI, Core PCE et emploi : de T−10 à dix minutes après la réception | moteur | [n° 20](../tests/test_20_27_macro_sources.py), [fenetre de chaque type d annonce](../tests/test_95_annonces_et_flux.py), [annonces reconnues par leur titre](../tests/test_95_annonces_et_flux.py) | exécuté et vérifié |
| FOMC : dès T−15, quinze minutes après la fin confirmée de la conférence, vingt sans conférence | moteur | [n° 22](../tests/test_20_27_macro_sources.py), [fenetre de chaque type d annonce](../tests/test_95_annonces_et_flux.py) | exécuté et vérifié |
| Autres annonces élevées ±5 minutes ; secondaires sans effet ; listes et marges par actif | atelier | [fenetre de chaque type d annonce](../tests/test_95_annonces_et_flux.py), [liste macro personnalisee par actif](../tests/test_90_relecture.py), [liste macro appliquee au bot](../tests/test_90_relecture.py), [annonce inattendue et marges par actif](../tests/test_95_annonces_et_flux.py) | exécuté et vérifié |
| Retard, flux absent ou horaire non fiable : suspension maintenue, incertitude affichée | Macro et calendrier | [n° 20](../tests/test_20_27_macro_sources.py), [heure inconnue suspend jusqu a verification](../tests/test_95_annonces_et_flux.py), [horaire approximatif marge ajoutee](../tests/test_95_annonces_et_flux.py) | exécuté et vérifié |
| Annulation, report, fenêtres fusionnées, annonce inattendue dès sa réception | moteur | [n° 22](../tests/test_20_27_macro_sources.py), [annonce inattendue et marges par actif](../tests/test_95_annonces_et_flux.py) | exécuté et vérifié |
| Début de suspension : entrées et propositions annulées, positions protégées, sorties conservées | moteur | [n° 20](../tests/test_20_27_macro_sources.py), [n° 22](../tests/test_20_27_macro_sources.py) | exécuté et vérifié |
| Variante de clôture préventive | atelier, Laboratoire | [etude macro et reactions](../tests/test_60_analyses_et_etudes.py) | exécuté et vérifié |
| Reprise : cotations fraîches, spread conforme 30 s, barre entièrement postérieure, aucun ancien signal | moteur | [reprise apres suspension](../tests/test_95_annonces_et_flux.py), [n° 22](../tests/test_20_27_macro_sources.py) | exécuté et vérifié |
| Calendrier du jeu seul, jamais celui d'un autre temps ; historique macro absent : rien n'est affirmé | moteur | [macro csv attachee a un jeu](../tests/test_60_analyses_et_etudes.py), [calendrier public complet en simulation continue](../tests/test_95_annonces_et_flux.py) | exécuté et vérifié |
| Alertes à T−30, T−10, T−1 et à la réception, son éteint, compte à rebours, motif exact | barre de lecture, journal | [alertes locales](../tests/test_50_complements.py), [alerte sans compte a rebours invente](../tests/test_95_annonces_et_flux.py), [alertes de la liste personnelle](../tests/test_90_relecture.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| Filtre désactivé, calendrier seul ou strict | atelier | [horaire approximatif marge ajoutee](../tests/test_95_annonces_et_flux.py), [etude macro et reactions](../tests/test_60_analyses_et_etudes.py) | exécuté et vérifié |

## 07 · Trois gestions de sortie

| Exigence | Où | Preuve | État |
|---|---|---|---|
| R de prix figé ; R net sur risque initial budgété, frais et glissement compris ; dénominateur jamais modifié | moteur, journal | [n° 09](../tests/test_01_10_calculs.py), [statistiques a la main](../tests/test_99_mesures.py), [capital brut net et latent](../tests/test_96_regles.py) | exécuté et vérifié |
| Scalping : +1 R, stop, clôture opposée avec D3 opposé, huit minutes | moteur | [sorties par mode](../tests/test_96_regles.py), [sortie sur cloture opposee](../tests/test_96_regles.py), [duree maximale du scalp](../tests/test_96_regles.py) | exécuté et vérifié |
| Day trading : +3 R, stop suiveur dès +1,5 R, jamais de recul, clôture forcée | moteur | [sorties par mode](../tests/test_96_regles.py), [stop suiveur](../tests/test_96_regles.py), [n° 10](../tests/test_01_10_calculs.py), [n° 22](../tests/test_20_27_macro_sources.py) | exécuté et vérifié |
| Hybride : 50 / 25 / 25 à +1, +2 et +5 R, continuation vérifiée après TP1 et à chaque clôture 5 min | moteur | [sorties par mode](../tests/test_96_regles.py), [continuation apres tp1](../tests/test_96_regles.py), [n° 09](../tests/test_01_10_calculs.py) | exécuté et vérifié |
| Lots de 1, 2, 3, 4 et plus ; « hybride réduit à un scalp » ; variante conditionnelle | moteur | [n° 09](../tests/test_01_10_calculs.py), [un contrat en hybride](../tests/test_96_regles.py) | exécuté et vérifié |
| Exécution partielle : seule la quantité exécutée est protégée, jamais de position inverse | moteur | [n° 12](../tests/test_11_19_moteur.py), [prix d execution et latence](../tests/test_96_regles.py), [stop prioritaire sur l objectif](../tests/test_96_regles.py) | exécuté et vérifié |
| Part des signaux hybrides fractionnables affichée | Laboratoire | [statistiques a la main](../tests/test_99_mesures.py) | exécuté et vérifié |

## 08 · Risque partagé

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Profil « Bac à sable » : 50 000 USD, 0,20 %, 0,40 %, 0,80 %, six entrées, trois par actif, deux positions, quatre contrats | config/, atelier | [valeurs initiales du cahier des charges](../tests/test_93_conformite.py), [interfaces et profil en fichiers](../tests/test_80_flux_et_interfaces.py), [n° 13](../tests/test_11_19_moteur.py) | exécuté et vérifié |
| Pause de dix minutes après perte, arrêt après trois pertes de suite, ni martingale, ni renfort, ni pyramide | moteur | [pauses plafonds et pertes consecutives](../tests/test_96_regles.py) | exécuté et vérifié |
| Groupe MES + MNQ : une seule exposition ou intention ; coût relatif le plus faible, puis ordre des symboles | moteur | [n° 13](../tests/test_11_19_moteur.py), [deux actifs departages par le cout puis l ordre](../tests/test_96_regles.py) | exécuté et vérifié |
| Budget réservé à la création de l'intention, libéré à l'annulation | moteur | [n° 12](../tests/test_11_19_moteur.py), [n° 13](../tests/test_11_19_moteur.py), [n° 22](../tests/test_20_27_macro_sources.py), [validite de deux minutes sans reactivation](../tests/test_96_regles.py) | exécuté et vérifié |
| Budget = minimum des trois capacités, sans double comptage | moteur | [budget plus petit des trois](../tests/test_96_regles.py), [capacite quotidienne au pire cas](../tests/test_96_regles.py) | exécuté et vérifié |
| Risque unitaire, quantité entière, marge ; marge inconnue : aucune automatisation | moteur | [n° 08](../tests/test_01_10_calculs.py), [marge inconnue ou insuffisante](../tests/test_96_regles.py) | exécuté et vérifié |
| Écart d'exécution : reliquat annulé, réduction immédiate, perte réelle montrée | moteur | [depassement du budget a l execution](../tests/test_96_regles.py), [ouverture au dela du stop](../tests/test_96_regles.py) | exécuté et vérifié |
| Journée de risque à 00:00 New York, réalisé et latent au prix de liquidation avec frais de sortie | moteur | [verrou journalier leve a minuit new york](../tests/test_96_regles.py), [capital brut net et latent](../tests/test_96_regles.py) | exécuté et vérifié |
| Franchissement : entrées bloquées, ordres annulés, clôture demandée, compteurs conservés au redémarrage | moteur | [n° 13](../tests/test_11_19_moteur.py), [perte journaliere franchie par une cloture](../tests/test_96_regles.py) | exécuté et vérifié |
| Priorité au stop, puis à l'horaire, puis aux objectifs ; les sorties ignorent les filtres d'entrée | moteur | [stop prioritaire sur l objectif](../tests/test_96_regles.py), [n° 20](../tests/test_20_27_macro_sources.py), [n° 22](../tests/test_20_27_macro_sources.py) | exécuté et vérifié |
| « Pause » et « Arrêt d'urgence » séparés ; réarmement manuel après contrôle | barre persistante | [n° 12](../tests/test_11_19_moteur.py), [n° 22](../tests/test_20_27_macro_sources.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| « Sortie en attente de prix fiable », position visible, aucune exécution fabriquée | Marchés | [sortie en attente de prix fiable](../tests/test_96_regles.py) | exécuté et vérifié |

## 09 · Exécutions et simulation

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Un seul moteur pour replay, démo, backtest et simulation ; horloge, flux et passerelle derrière des interfaces | engine/core.py, adapters/base.py | [n° 15](../tests/test_11_19_moteur.py), [import niveau a identique au moteur direct](../tests/test_50_complements.py), [interfaces et profil en fichiers](../tests/test_80_flux_et_interfaces.py) | exécuté et vérifié |
| Identifiants uniques de la stratégie au trade ; commande relancée sans second effet | journal | [n° 12](../tests/test_11_19_moteur.py), [securite locale](../tests/test_80_flux_et_interfaces.py), [executions identifiees et transactions distinctes](../tests/test_90_relecture.py) | exécuté et vérifié |
| Marché, limite, stop, ordres liés, annulation, remplacement ; soumission, acceptation, rejet, expiration, partiel, complet | moteur | [n° 12](../tests/test_11_19_moteur.py), [validite de deux minutes sans reactivation](../tests/test_96_regles.py), [prix d execution et latence](../tests/test_96_regles.py) | exécuté et vérifié |
| Protection mise à jour après chaque exécution, urgence si elle ne correspond pas | moteur | [n° 12](../tests/test_11_19_moteur.py), [n° 18](../tests/test_11_19_moteur.py) | exécuté et vérifié |
| Meilleur ask ou bid après délai, glissement défavorable, spread non compté deux fois, gap dégradant | moteur | [prix d execution et latence](../tests/test_96_regles.py), [ouverture au dela du stop](../tests/test_96_regles.py), [n° 08](../tests/test_01_10_calculs.py) | exécuté et vérifié |
| Limite passive : transaction strictement au-delà, taille limitée, jamais un prix pire | moteur | [prix d execution et latence](../tests/test_96_regles.py), [LIMITES.md](LIMITES.md) | exécuté et vérifié |
| Frais 1 USD par côté, délai 150 ms, marge 3 000 USD, fictifs ; fiche par actif ; vrais coûts exigés avant un test représentatif | Contrats suivis, Laboratoire | [n° 27](../tests/test_20_27_macro_sources.py), [couts supposes signales](../tests/test_90_relecture.py), [fiche des contrats](../tests/test_90_relecture.py) | exécuté et vérifié |
| Cotations de 2 s au plus, alerte à 5 s, réglables ; âge mesuré sur l'horloge simulée ; aucune exécution sans cotation utilisable | moteur, atelier | [n° 14](../tests/test_11_19_moteur.py), [actif calme ou flux muet](../tests/test_95_annonces_et_flux.py), [entree declenchee sans cotation annulee](../tests/test_96_regles.py) | exécuté et vérifié |
| Variante OHLCV distincte, exécution à la barre suivante, scénario défavorable, trade ambigu | Laboratoire | [ohlcv barre ambigue](../tests/test_99_mesures.py) | exécuté et vérifié |
| Fin sans cours : test incomplet ; redémarrage : comparaison, entrées bloquées si divergence | moteur | [arret du programme et reprise](../tests/test_50_complements.py), [n° 12](../tests/test_11_19_moteur.py) | exécuté et vérifié |

## 10 · Cockpit web

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Grille en 1920 × 1080 et 1366 × 768, tablette, surveillance mobile | interface | [n° 16](../tests/test_16_navigateur.py), [navigateur, parcours complet](../tests/e2e/parcours.cjs), [navigateur, écrans complétés](../tests/e2e/ecrans.cjs) | exécuté et vérifié |
| Thème graphite et couleurs demandées, icônes et mots en plus des couleurs, chiffres tabulaires | web/src/theme.ts, styles.css | [couleurs du theme](../tests/test_93_conformite.py), [navigateur, parcours complet](../tests/e2e/parcours.cjs) | exécuté et vérifié |
| Raccourcis clavier sûrs, dispositions, calques et repères mémorisés | Marchés | [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| A. Barre persistante complète, séance préchauffée arrêtée avant une annonce | tous les écrans | [navigateur, parcours complet](../tests/e2e/parcours.cjs), [navigateur, guide en cinq minutes](../tests/e2e/guide.cjs) | exécuté et vérifié |
| B. Trois panneaux : échéance, prix, bid/ask, spread, variation, VWAP, pente, niveau, D3, RVOL, ATR, exposition, état ; limite partagée signalée | Marchés | [navigateur, parcours complet](../tests/e2e/parcours.cjs), [n° 13](../tests/test_11_19_moteur.py) | exécuté et vérifié |
| C. Chandeliers 1/5/15/60, VWAP, bandes, profil, niveaux, stop, objectifs, ancrages, exécutions, zoom, curseur, dernière bougie, panneaux masquables | Marchés | [navigateur, interactions](../tests/e2e/interactions.cjs), [navigateur, parcours complet](../tests/e2e/parcours.cjs) | exécuté et vérifié |
| C. Footprint agrandi, légende français et anglais, agrégation, surbrillance, calcul exact au survol | Footprint | [navigateur, interactions](../tests/e2e/interactions.cjs), [part classee sur le graphique](../tests/test_90_relecture.py) | exécuté et vérifié |
| D. Valeur, seuil, unité, résultat et dernière transition de chaque condition ; obligatoires et facultatives séparées ; retour au graphique | « Pourquoi le bot attend-il ? » | [navigateur, parcours complet](../tests/e2e/parcours.cjs), [navigateur, guide en cinq minutes](../tests/e2e/guide.cjs) | exécuté et vérifié |
| D. Risque en dollars, contrats, distance au stop, plan de sortie, version | « Pourquoi le bot attend-il ? » | [navigateur, parcours complet](../tests/e2e/parcours.cjs) | exécuté et vérifié |
| E. Formulaire guidé, familles, aide, formules, global, exceptions, valeur effective, incidents | Atelier de stratégie | [n° 34](../tests/test_28_34_analyse.py), [incidents simules](../tests/test_50_complements.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| E. Cloner, renommer, comparer, importer, exporter, annuler, restaurer, refuser l'incohérent, trade témoin | Atelier de stratégie | [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| F. Positions, ordres, exécutions, filtres, commentaire, motifs, conditions, exports, « Rejouer 5 minutes avant » | Ordres et journal | [navigateur, parcours complet](../tests/e2e/parcours.cjs), [navigateur, écrans complétés](../tests/e2e/ecrans.cjs), [executions identifiees et transactions distinctes](../tests/test_90_relecture.py) | exécuté et vérifié |
| G. Période, données, actifs, versions, trois styles, capital, drawdown, distribution en R, carte horaire, refus, coûts, premier filtre bloquant | Laboratoire | [navigateur, écrans complétés](../tests/e2e/ecrans.cjs), [navigateur, guide en cinq minutes](../tests/e2e/guide.cjs), [laboratoire bornes drawdown export](../tests/test_90_relecture.py) | exécuté et vérifié |
| H. Lecture, pause, pas à pas, 1× à 100×, prochain signal, prochain refus, retour arrière déterministe, futur invisible, « Comparer les sorties » | barre de lecture, Laboratoire | [n° 15](../tests/test_11_19_moteur.py), [n° 25](../tests/test_20_27_macro_sources.py), [retour arriere puis relecture identiques](../tests/test_50_complements.py), [prochain signal absent ne bouge pas](../tests/test_80_flux_et_interfaces.py), [navigateur, guide en cinq minutes](../tests/e2e/guide.cjs) | exécuté et vérifié |
| I. Prochaine annonce, jour, semaine, passées, filtres, colonnes, détail, repères prévu et reçu, tiroir | Macro et calendrier | [navigateur, interactions](../tests/e2e/interactions.cjs), [navigateur, écrans complétés](../tests/e2e/ecrans.cjs) | exécuté et vérifié |
| J. Réaction de +1 s à +60 min, publication ou réception, base 100 ou ticks, N/D et « en attente » | Réaction des marchés | [n° 23](../tests/test_20_27_macro_sources.py), [reaction mesuree a la main](../tests/test_95_annonces_et_flux.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |
| K. Courbes sur 1 mois à 5 ans, thèmes séparés, unités, rythme, source, résumé du matin | Conjoncture | [navigateur, écrans complétés](../tests/e2e/ecrans.cjs), [navigateur, imports](../tests/e2e/imports.cjs), [resume du matin sans invention](../tests/test_90_relecture.py) | exécuté et vérifié |
| L. Statuts, autorisation, profondeur, dernier message, rattrapage, retard, latence, dérive, « Tester la connexion » | Sources et latence | [n° 19](../tests/test_11_19_moteur.py), [n° 24](../tests/test_20_27_macro_sources.py), [fourchette et options dans l application](../tests/test_97_banques_centrales.py), [navigateur, écrans complétés](../tests/e2e/ecrans.cjs), [imports locaux identifies](../tests/test_90_relecture.py) | exécuté et vérifié |
| M. Options · GEX, choix distincts, même interrupteur synchronisé | Options · GEX | [n° 35](../tests/test_35_40_gex.py), [navigateur, interactions](../tests/e2e/interactions.cjs) | exécuté et vérifié |

## 11 · Backtest et validation

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Étude 1 : mêmes signaux et mêmes entrées dans trois portefeuilles isolés | Laboratoire, Comparer les sorties | [etude isolee memes entrees de reference](../tests/test_96_regles.py), [n° 25](../tests/test_20_27_macro_sources.py), [navigateur, guide en cinq minutes](../tests/e2e/guide.cjs) | exécuté et vérifié |
| Étude 2 : portefeuille chronologique avec contraintes ; jamais une somme de trois backtests | Laboratoire | [n° 13](../tests/test_11_19_moteur.py), [plans de robustesse](../tests/test_99_mesures.py), [navigateur, guide en cinq minutes](../tests/e2e/guide.cjs) | exécuté et vérifié |
| 60 / 20 / 20 chronologique, test final scellé, ouvert une fois | Laboratoire | [decoupage chronologique](../tests/test_99_mesures.py), [optimisation puis ouverture unique](../tests/test_60_analyses_et_etudes.py), [test final ouvert une seule fois meme en parallele](../tests/test_80_flux_et_interfaces.py), [test final repris apres un arret](../tests/test_90_relecture.py) | exécuté et vérifié |
| Validation glissante 60 + 20 par pas de 20, profondeur insuffisante dite | Laboratoire | [decoupage chronologique](../tests/test_99_mesures.py), [validation glissante et test final scelle](../tests/test_60_analyses_et_etudes.py) | exécuté et vérifié |
| Rapport par actif, sens, heure, stratégie, sortie et portefeuille ; toutes les mesures demandées ; N/D motivé | Laboratoire | [statistiques a la main](../tests/test_99_mesures.py) | exécuté et vérifié |
| Drawdown sur valeur liquidative, positions ouvertes comprises | Laboratoire | [statistiques a la main](../tests/test_99_mesures.py), [laboratoire bornes drawdown export](../tests/test_90_relecture.py) | exécuté et vérifié |
| Coûts ×1, ×2 et ×3, délais 50, 150 et 500 ms, paramètres voisins, nombre de variantes journalisé | Laboratoire | [plans de robustesse](../tests/test_99_mesures.py), [optimisation puis ouverture unique](../tests/test_60_analyses_et_etudes.py) | exécuté et vérifié |
| Référence VWAP + stop ATR, retrait de chaque filtre, garde-fous du risque conservés | Laboratoire | [plans de robustesse](../tests/test_99_mesures.py), [retirer un filtre garde les garde fous](../tests/test_99_mesures.py) | exécuté et vérifié |
| Intervalle par rééchantillonnage de journées, concentration signalée, aucun badge « rentable » | Laboratoire | [incertitude et concentration par seance](../tests/test_99_mesures.py), [LIMITES.md](LIMITES.md) | exécuté et vérifié |

## 11 A · Apport du contexte macro

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Avec et sans filtre, à coûts et signaux égaux : refus, pertes évitées, gains manqués, glissement, drawdown, net, positions ouvertes | Laboratoire, Apport du filtre macro | [etude macro complete](../tests/test_90_relecture.py), [apport macro mesure actif par actif](../tests/test_90_relecture.py), [etude macro et reactions](../tests/test_60_analyses_et_etudes.py) | exécuté et vérifié |
| Signal isolé et portefeuille complet distingués ; groupes par famille, surprise, actif et gestion ; échantillons faibles | Laboratoire | [etude macro complete](../tests/test_90_relecture.py), [etude macro et reactions](../tests/test_60_analyses_et_etudes.py) | exécuté et vérifié |
| Publication et réception en retard ; une révision ne remplace jamais la première publication | Laboratoire | [publication et reception en retard](../tests/test_90_relecture.py), [n° 21](../tests/test_20_27_macro_sources.py) | exécuté et vérifié |

## 12 · Architecture et installation

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Python, FastAPI, Pydantic, WebSocket, React, TypeScript strict, Vite, SQLite, Parquet, DuckDB, Canvas | requirements.txt, web/ | [n° 27](../tests/test_20_27_macro_sources.py), [api et modules exiges](../tests/test_99_mesures.py) | exécuté et vérifié |
| Versions verrouillées, licences compatibles, aucune ressource distante, polices locales | LICENCES.md | [nom et perimetre](../tests/test_93_conformite.py), [n° 27](../tests/test_20_27_macro_sources.py), [LICENCES.md](LICENCES.md) | exécuté et vérifié |
| Modules séparés, un seul moteur de décision, aucun signal recalculé dans le navigateur | server/macroflow | [api et modules exiges](../tests/test_99_mesures.py), [navigateur, parcours complet](../tests/e2e/parcours.cjs) | exécuté et vérifié |
| API documentée, schémas, erreurs lisibles, exemples | API.md | [api et modules exiges](../tests/test_99_mesures.py), [messages d import en francais](../tests/test_80_flux_et_interfaces.py), [API.md](API.md) | exécuté et vérifié |
| Instantané initial, mises à jour horodatées, battements, canaux market, macro, risk et health | WebSocket | [canaux separes et analyse en direct](../tests/test_60_analyses_et_etudes.py), [api et modules exiges](../tests/test_99_mesures.py) | exécuté et vérifié |
| Une panne du calendrier ne ralentit jamais les sorties | moteur | [n° 22](../tests/test_20_27_macro_sources.py), [n° 25](../tests/test_20_27_macro_sources.py) | exécuté et vérifié |
| Prix exécutables toujours ramenés sur la grille de ticks | moteur | [arrondi des objectifs](../tests/test_96_regles.py), [n° 12](../tests/test_11_19_moteur.py) | exécuté et vérifié |
| Calculs longs dans des processus séparés : lecture en cours possible, arrêt propre, aucun orphelin | Laboratoire | [etude lue pendant son calcul](../tests/test_80_flux_et_interfaces.py), [arret pendant une etude](../tests/test_90_relecture.py) | exécuté et vérifié |
| Boucle locale seulement, contrôle d'origine, validation, requêtes uniques, confirmation selon le mode | serveur | [securite locale](../tests/test_80_flux_et_interfaces.py), [nom et perimetre](../tests/test_93_conformite.py) | exécuté et vérifié |
| Provenance, fraîcheur, droits et limites sur une page ; ni vente, ni paiement | Sources et latence | [n° 27](../tests/test_20_27_macro_sources.py), [navigateur, écrans complétés](../tests/e2e/ecrans.cjs) | exécuté et vérifié |

## 13 · Tests d'acceptation

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Petit jeu vérifiable à la main et jeu long à graine fixe, 21 séances de référence au moins | samples/ | [petit jeu verifiable a la main](../tests/test_70_exemples.py), [long jeu importable](../tests/test_70_exemples.py) | exécuté et vérifié |
| Dix scénarios nommés, tous par le vrai moteur | scénarios | [scenarios nommes](../tests/test_11_19_moteur.py) | exécuté et vérifié |
| Les 40 assertions, résultats communiqués | RAPPORT_VALIDATION.md | [n° 01](../tests/test_01_10_calculs.py), [n° 02](../tests/test_01_10_calculs.py), [n° 03](../tests/test_01_10_calculs.py), [n° 04](../tests/test_01_10_calculs.py), [n° 05](../tests/test_01_10_calculs.py), [n° 06](../tests/test_01_10_calculs.py), [n° 07](../tests/test_01_10_calculs.py), [n° 08](../tests/test_01_10_calculs.py), [n° 09](../tests/test_01_10_calculs.py), [n° 10](../tests/test_01_10_calculs.py), [n° 11](../tests/test_11_19_moteur.py), [n° 12](../tests/test_11_19_moteur.py), [n° 13](../tests/test_11_19_moteur.py), [n° 14](../tests/test_11_19_moteur.py), [n° 15](../tests/test_11_19_moteur.py), [n° 16](../tests/test_16_navigateur.py), [n° 17](../tests/test_11_19_moteur.py), [n° 18](../tests/test_11_19_moteur.py), [n° 19](../tests/test_11_19_moteur.py), [n° 20](../tests/test_20_27_macro_sources.py), [n° 21](../tests/test_20_27_macro_sources.py), [n° 22](../tests/test_20_27_macro_sources.py), [n° 23](../tests/test_20_27_macro_sources.py), [n° 24](../tests/test_20_27_macro_sources.py), [n° 25](../tests/test_20_27_macro_sources.py), [n° 26](../tests/test_20_27_macro_sources.py), [n° 27](../tests/test_20_27_macro_sources.py), [n° 28](../tests/test_28_34_analyse.py), [n° 29](../tests/test_28_34_analyse.py), [n° 30](../tests/test_28_34_analyse.py), [n° 31](../tests/test_28_34_analyse.py), [n° 32](../tests/test_28_34_analyse.py), [n° 33](../tests/test_28_34_analyse.py), [n° 34](../tests/test_28_34_analyse.py), [n° 35](../tests/test_35_40_gex.py), [n° 36](../tests/test_35_40_gex.py), [n° 37](../tests/test_35_40_gex.py), [n° 38](../tests/test_35_40_gex.py), [n° 39](../tests/test_35_40_gex.py), [n° 40](../tests/test_35_40_gex.py), [RAPPORT_VALIDATION.md](RAPPORT_VALIDATION.md) | exécuté et vérifié |

## 14 · Livraison

| Exigence | Où | Preuve | État |
|---|---|---|---|
| Dépôt complet et archive ZIP, testée après extraction dans un dossier neuf | GitHub, archive ZIP | [machines neuves, Windows, macOS et Linux](RAPPORT_VALIDATION.md) | exécuté et vérifié |
| README, configurations, dictionnaire des paramètres, jeux fictifs, exemples d'import, tests, rapport, erreurs, licences, sources | docs/, samples/, config/ | [autres exemples](../tests/test_70_exemples.py), [interfaces et profil en fichiers](../tests/test_80_flux_et_interfaces.py), [PARAMETRES.md](PARAMETRES.md), [ERREURS.md](ERREURS.md), [SOURCES.md](SOURCES.md) | exécuté et vérifié |
| Démarrage Windows par script PowerShell et solution manuelle, sans abaisser les protections | MACROFLOW.cmd, INSTALLATION_WINDOWS.md | [machines neuves, Windows, macOS et Linux](RAPPORT_VALIDATION.md), [lancement port occupe et arret](../tests/test_80_flux_et_interfaces.py), [INSTALLATION_WINDOWS.md](INSTALLATION_WINDOWS.md) | exécuté et vérifié |
| Installation, démarrage, arrêt, réinitialisation et tests : commandes exactes | INSTALLATION_WINDOWS.md | [machines neuves, Windows, macOS et Linux](RAPPORT_VALIDATION.md), [deux copies sur le meme poste](../tests/test_90_relecture.py), [INSTALLATION_WINDOWS.md](INSTALLATION_WINDOWS.md) | exécuté et vérifié |
| Guide « Utiliser MACROFLOW à 0 € » avec tableau des coûts | GUIDE_0_EURO.md | [GUIDE_0_EURO.md](GUIDE_0_EURO.md) | exécuté et vérifié |
| Parcours de démonstration en cinq minutes, GEX fictif puis retour, annonce, surprise, suspension, réaction, reprise | Guide | [navigateur, guide en cinq minutes](../tests/e2e/guide.cjs) | exécuté et vérifié |
| Suivi à quatre états, résultats négatifs conservés, limites de la démonstration | PROGRESS.md, LIMITES.md | [LIMITES.md](LIMITES.md) | exécuté et vérifié |
| Chaque exigence reliée à sa preuve, table vérifiée par un test | TRACABILITE.md | [tracabilite](../tests/test_93_conformite.py), [CAHIER_DES_CHARGES.md](CAHIER_DES_CHARGES.md) | exécuté et vérifié |
| Reprise au premier élément incomplet avec « Continue MACROFLOW » | PROGRESS.md | [RAPPORT_VALIDATION.md](RAPPORT_VALIDATION.md) | exécuté et vérifié |
| Premier lancement sur votre propre PC Windows 10 ou 11 | INSTALLATION_WINDOWS.md | [INSTALLATION_WINDOWS.md](INSTALLATION_WINDOWS.md) | **dépend d'un accès externe** |
| Cockpit complet dans une page web, sans installation : le même serveur, les mêmes résultats, études du Laboratoire et imports CSV compris | navigateur/, page_navigateur.py | [un seul fil memes resultats](../tests/test_94_navigateur.py), [jeux importes sans duckdb](../tests/test_94_navigateur.py), [entiers 64 bits partout](../tests/test_94_navigateur.py), [machines neuves, Windows, macOS et Linux](RAPPORT_VALIDATION.md) | **en plus du cahier**, exécuté et vérifié |
| Page autonome : aucun appel vers un autre site, téléchargements contrôlés par empreinte, données gardées dans le navigateur | navigateur/, page_navigateur.py | [page sans secret ni dependance cachee](../tests/test_94_navigateur.py), [un seul fil memes resultats](../tests/test_94_navigateur.py), [machines neuves, Windows, macOS et Linux](RAPPORT_VALIDATION.md) | **en plus du cahier**, exécuté et vérifié |
| Exports de NinjaTrader et de Sierra Chart lus tels quels : contrat, sens et cotations tirés du fichier, hypothèses affichées avant l'import | Imports | [export ninjatrader de bout en bout](../tests/test_91_formats.py), [fichier sierra puis bot](../tests/test_91_formats.py), [navigateur, imports](../tests/e2e/imports.cjs) | **en plus du cahier**, exécuté et vérifié |
| Fichiers de plusieurs millions de lignes lus par blocs, avec exactement les mêmes contrôles que ligne par ligne | Imports | [lecture par blocs identique](../tests/test_91_formats.py) | **en plus du cahier**, exécuté et vérifié |
