# MACROFLOW V2.3

Terminal local de simulation pour trois contrats micro : **MES** (S&P 500), **MNQ** (Nasdaq-100) et **MGC** (or). Order flow, macroéconomie, bot simulé et laboratoire de backtest. En français, sur votre PC, pour 0 €.

![Cockpit MACROFLOW](docs/images/marches.png)

**Aucun ordre réel n'est possible.** Le programme ne contient aucune connexion à un courtier. Les données de la démo sont fictives.

## Démarrer sous Windows

1. Installez [Python 3.12 ou plus récent](https://www.python.org/downloads/), version 64 bits (gratuit).
2. Décompressez l'archive dans un dossier à vous.
3. Double-cliquez sur **`MACROFLOW.cmd`**. La première fois, il installe les dépendances libres (une à trois minutes).
4. Dans le navigateur, cliquez sur **Explorer la démo**.

Détails, scripts PowerShell et solution manuelle : [docs/INSTALLATION_WINDOWS.md](docs/INSTALLATION_WINDOWS.md).

| Action | Commande, depuis le dossier du projet |
|---|---|
| Installer et démarrer | `.\MACROFLOW.cmd` |
| Arrêter | `Ctrl+C` dans la fenêtre, ou `.\MACROFLOW.cmd --stop` |
| Réinitialiser la démo | `.\MACROFLOW.cmd --reset-demo` |
| Installer les outils de test | `.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt` |
| Contrôler l'installation | `.\.venv\Scripts\python.exe scripts\controle.py`, MACROFLOW étant lancé |
| Exécuter les tests | `.\.venv\Scripts\python.exe -m pytest -n auto` |

Linux et macOS : `./scripts/macroflow.sh`, avec les mêmes options.

## Le voir sans rien installer

Le même cockpit peut tourner entièrement dans une page web : le serveur Python y est exécuté par le navigateur, avec les mêmes résultats. Pour fabriquer cette page, une fois le projet installé et avec Node.js :

```
cd web && npm ci && cd ..
.\.venv\Scripts\python.exe scripts\page_navigateur.py page
```

Le dossier `page` se dépose tel quel sur n'importe quel hébergement de fichiers. Démo, replay, analyse, options, Laboratoire et imports CSV y fonctionnent. La synchronisation des sources publiques, les fichiers Parquet et la lecture d'un fichier qui grandit restent réservés à la version installée.

## Ce que fait MACROFLOW

- **Analyser maintenant** : un clic, trois actifs, 5 et 30 minutes, trois scores sur 100 (hausse, baisse, range), expliqués indicateur par indicateur.
- **Six indicateurs** : VWAP et ancrages, Volume Profile, CVD, Footprint, RVOL, ATR. Module GEX facultatif, désactivé par défaut.
- **Bot simulé** : observation, assisté ou automatique ; scalping, day trading ou hybride ; risque commun aux trois actifs.
- **Macro** : calendrier, surprises, réaction des marchés, suspension des entrées, sources publiques BLS, Census, Fed, Fed de New York et Trésor ; BCE, Banque d'Angleterre et Banque du Japon en option.
- **Replay et laboratoire** : pas à pas, retour arrière exact, comparaison des sorties, coûts, optimisation, test final scellé.
- **Imports locaux** : exports de NinjaTrader et de Sierra Chart, CSV, Parquet, ICS, tableaux du BEA et fichiers XML de la Réserve fédérale, fichier lu en continu.

## Documentation

| Document | Contenu |
|---|---|
| [Installation Windows](docs/INSTALLATION_WINDOWS.md) | Pas à pas, commandes exactes, désinstallation |
| [Guide d'utilisation](docs/GUIDE_UTILISATION.md) | Démo en cinq minutes, lecture des écrans |
| [Utiliser MACROFLOW à 0 €](docs/GUIDE_0_EURO.md) | Coûts, hors ligne, sources, limites des données gratuites |
| [Guide des erreurs](docs/ERREURS.md) | Message, cause, solution |
| [Méthodes de calcul](docs/METHODES.md) | Formules et conventions |
| [Paramètres](docs/PARAMETRES.md) | 118 réglages, bornes, aide |
| [Sources](docs/SOURCES.md) et [licences](docs/LICENCES.md) | Droits, quotas, composants |
| [API locale](docs/API.md) | Requêtes, réponses, exemples réels |
| [Cahier des charges](docs/CAHIER_DES_CHARGES.md) | Le texte de référence, mot pour mot |
| [Traçabilité](docs/TRACABILITE.md) | Chaque exigence, où la voir, sa preuve et son état |
| [Rapport de validation](docs/RAPPORT_VALIDATION.md) | Les 40 assertions et les contrôles supplémentaires |
| [Rapport de charge](docs/RAPPORT_CHARGE.md) | Latence, débit, mode fluide contre économe |
| [Limites et résultats négatifs](docs/LIMITES.md) | Ce qui n'est pas prouvé, ce qui a échoué |
| [Avancement](PROGRESS.md) | État de chaque chapitre |

## Organisation du code

```
MACROFLOW.cmd        lanceur Windows
config/              profil initial : global, MES, MNQ, MGC
server/macroflow/    moteur et serveur (Python)
  market_data, indicators, strategies, risk, execution, portfolio, engine
  calendars, macro_calendar, macro_releases, economic_series, event_study
  analysis, gex, backtest, adapters, market_local, telemetry, storage, api
web/src/             interface (React, TypeScript strict)
web/dist/            interface construite, servie sans Node.js ni CDN
samples/             données fictives et exemples d'import
navigateur/          version navigateur : adaptateur du serveur, pont avec l'interface
scripts/             scripts Windows, exemples, rapports, documentation
tests/               tests Python et parcours dans un navigateur
var/                 vos données locales (créé au premier lancement)
```

Un seul moteur prend les décisions, pour tous les écrans et tous les modes. Le navigateur n'en recalcule aucune.

## Développer

L'interface livrée est déjà construite. Pour la modifier, avec Node.js 20 ou plus :

```
cd web
npm ci
npm run build
```

| Tâche | Commande |
|---|---|
| Rapport des 40 assertions | `python scripts/rapport.py` |
| Mesure de charge | `python scripts/charge.py --note "avant"` |
| Documentation générée | `python scripts/generer_docs.py` |
| Jeux d'exemple | `python scripts/generer_exemples.py --long` |

## À savoir

L'onglet **Actions** du dépôt peut vérifier l'archive sur des machines Windows, macOS et Linux neuves. Le lancement est manuel et gratuit pour un dépôt public.

Les réglages initiaux sont des hypothèses de recherche. Aucun résultat sur données fictives n'annonce un gain réel. Ce logiciel n'est pas un conseil en investissement.
