# API locale

> Page écrite par `python scripts/generer_docs.py` à partir du code. Ne la modifiez pas à la main.

Le serveur n'écoute que sur `127.0.0.1`. Hôte et origine étrangers sont refusés (403). Un en-tête `X-Request-Id` répété renvoie la première réponse sans rejouer l'action. Heures en microsecondes UTC, montants en cents USD sauf mention contraire.

## Erreurs

| Code | Sens | Forme |
|---|---|---|
| 400 | valeur refusée, message en français | `{"error": "…"}` |
| 403 | hôte ou origine non local | `{"error": "…"}` |
| 404 | identifiant inconnu | `{"error": "…"}` |
| 422 | champ manquant, de mauvais type ou inconnu ; réglages refusés | `{"detail": […]}` ou `{"error": "…", "errors": [{"key", "message"}]}` |

## Points d'accès

### /health

**GET /health** : Version, mémoire, processeur consommé, matériel et domaines contactés depuis le démarrage.

### /prep

**GET /prep** : Avancement de la préparation à froid, lisible pendant le calcul.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`)

### /instruments

**GET /instruments** : Référentiel des trois contrats dans ce mode : échéance, tick, valeurs, séance, hypothèses de frais, provenance et droits.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`)

### /scenarios

**GET /scenarios** : Scénarios fictifs disponibles, avec leur description et les réglages qu'ils étudient.

### /state

**GET /state** : État complet d'un mode : horloge, bot, risque, trois actifs, positions, ordres, propositions.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`)

### /conditions

**GET /conditions** : Conditions d'entrée de l'actif : valeur, seuil, résultat et date de la dernière transition.
  
Paramètres : `inst` (`MES` \| `MNQ` \| `MGC`, obligatoire), `mode` (`demo` \| `replay` \| `paper`)

### /chart

**GET /chart** : Bougies closes et calques du graphique en 1, 5, 15 ou 60 minutes.
  
Paramètres : `inst` (`MES` \| `MNQ` \| `MGC`, obligatoire), `tf` (entier), `n` (entier, min. 10, max. 3000), `mode` (`demo` \| `replay` \| `paper`)

### /footprint

**GET /footprint** : Footprint des dernières minutes closes : ventes au bid, achats à l'ask, inconnu, déséquilibres.
  
Paramètres : `inst` (`MES` \| `MNQ` \| `MGC`, obligatoire), `n` (entier, min. 1, max. 60), `mode` (`demo` \| `replay` \| `paper`)

### /signals

**GET /signals** : Signaux détectés, avec leur statut et leurs conditions.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`), `limit` (entier)

### /journal

**GET /journal** : Journal du mode, filtrable par type et à partir d'un numéro.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`), `since` (entier), `limit` (entier, max. 5000), `types` (texte)

### /decisions

**GET /decisions/{n}** : Une entrée du journal avec la copie de ses conditions.
  
Paramètres : `n` (entier, obligatoire), `mode` (`demo` \| `replay` \| `paper`)

### /decision-at

**GET /decision-at** : Dernière décision de l'actif connue à un instant.
  
Paramètres : `inst` (`MES` \| `MNQ` \| `MGC`, obligatoire), `t` (entier, obligatoire), `mode` (`demo` \| `replay` \| `paper`)

### /trades

**GET /trades** : Trades clos : prix moyen, sorties partielles, frais, résultat net et en R.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`), `all_runs` (booléen)

### /positions

**GET /positions** : Positions simulées ouvertes, avec leur protection et leurs objectifs restants.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`)

### /orders

**GET /orders** : Ordres simulés : statut, prix, quantité restante, exécutions.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`)

### /executions

**GET /executions** : Exécutions simulées du bot : identifiant unique, ordre, trade, prix, quantité, frais.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`)

### /tape

**GET /tape** : Transactions de marché reçues, avec leur agresseur. Distinctes des ordres et des exécutions du bot.
  
Paramètres : `inst` (`MES` \| `MNQ` \| `MGC`, obligatoire), `mode` (`demo` \| `replay` \| `paper`), `n` (entier, min. 1, max. 1000), `least` (entier, min. 1)

### /equity

**GET /equity** : Courbe de capital du mode.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`)

### /configs

**GET /configs** : Configuration active et versions enregistrées.

**POST /configs** : Enregistre une version et, par défaut, l'active au prochain cycle.
  
Corps : [ConfigIn](#configin)

**GET /configs/schema** : Registre des paramètres : libellés, aide, formules, bornes. Seule source des seuils de l'interface.

**GET /configs/{i}** : Une version de configuration et ses valeurs effectives par actif.
  
Paramètres : `i` (entier, obligatoire)

**POST /configs/validate** : Contrôle une configuration sans l'enregistrer et montre son effet sur un trade témoin.
  
Corps : [ConfigIn](#configin)

**POST /configs/{i}/activate** : Active une version déjà enregistrée.
  
Paramètres : `i` (entier, obligatoire)

### /profile

**GET /profile** : Préférences d'affichage, dont le choix d'inclure le GEX.

**POST /profile** : Enregistre des préférences d'affichage.

### /bot

**POST /bot/{action}** : Commande du bot simulé : démarrer, pause, reprise, arrêt d'urgence, contrôle, politique, confirmation, commentaire, incident.
  
Paramètres : `action` (`start` \| `pause` \| `resume` \| `kill` \| `reconcile` \| `policy` \| `confirm` \| `comment` \| `incident`, obligatoire)
  
Corps : [BotIn](#botin)

### /replay

**POST /replay** : Chargement et lecture d'une source : lecture, pause, pas à pas, vitesse, déplacement dans le temps.
  
Corps : [ReplayIn](#replayin)

### /analyses

**POST /analyses** : Lance « Analyser maintenant ». Aucun ordre n'est créé, modifié ou annulé.
  
Corps : [AnalysisIn](#analysisin)

**GET /analyses** : Historique des analyses archivées, avec leur résultat une fois l'échéance atteinte.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`), `limit` (entier, max. 500)

**GET /analyses/export** : Export de l'historique des analyses en JSON ou CSV.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`), `fmt` (`json` \| `csv`)

**GET /analyses/{i}** : Une analyse : lignes par actif et horizon, fiches des six indicateurs, statut du GEX.
  
Paramètres : `i` (texte, obligatoire), `mode` (`demo` \| `replay` \| `paper` ou nul)

**POST /analyses/{i}/cancel** : Annule seulement l'analyse en cours.
  
Paramètres : `i` (texte, obligatoire)

**POST /analyses/{i}/gex** : Inclut ou retire le GEX d'une analyse déjà calculée, au même instant de référence.
  
Paramètres : `i` (texte, obligatoire)
  
Corps : [GexIn](#gexin)

### /analysis-quality

**GET /analysis-quality** : Qualité des prévisions figées, mesurée séparément de la performance des trades. Fenêtres non chevauchantes.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`)

### /models

**POST /models/validate** : Prépare les probabilités : entraînement, calibration et contrôles, hors du bouton rapide.
  
Corps : [ModelIn](#modelin)

**GET /models** : Modèles préparés, avec le motif de chaque refus.

**GET /models/coefficients** : Coefficients du modèle courant d'un actif et d'un horizon.
  
Paramètres : `inst` (`MES` \| `MNQ` \| `MGC`, obligatoire), `horizon` (entier, obligatoire)

### /backtests

**GET /backtests** : Études en cours et archivées.

**POST /backtests** : Lance une étude du laboratoire dans des processus séparés.
  
Corps : [BacktestIn](#backtestin)

**GET /backtests/{i}/export** : Étude complète en JSON, ou trades de toutes ses variantes en CSV.
  
Paramètres : `i` (texte, obligatoire), `fmt` (`json` \| `csv`)

**GET /backtests/{i}** : Avancement ou résultats d'une étude.
  
Paramètres : `i` (texte, obligatoire)

**POST /backtests/{i}/open-test** : Lève le scellé du test final, une seule fois.
  
Paramètres : `i` (texte, obligatoire)

### /lab

**GET /lab/period** : Séances et actifs disponibles pour une étude : bornes des sélecteurs du laboratoire.
  
Paramètres : `source` (texte), `sessions` (entier, min. 5, max. 250)

### /compare-exits

**POST /compare-exits** : Trois gestions de sortie à partir des mêmes entrées, sur le scénario courant.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`)

### /imports

**POST /imports/validate** : Reçoit un fichier et renvoie l'aperçu, le type reconnu et l'association proposée des colonnes. Le fichier reste sur le poste.

**POST /imports** : Contrôle ligne par ligne puis enregistre le fichier dans un jeu local.
  
Corps : [ImportIn](#importin)

**GET /imports/contract** : Actif, mois d'échéance et date de dernière négociation proposée d'un symbole saisi à la main.
  
Paramètres : `symbol` (texte, obligatoire)

**GET /imports/progress** : Avancement de l'import en cours, entre 0 et 1, ou null.

**GET /imports/template/{kind}** : Modèle CSV à remplir.
  
Paramètres : `kind` (texte, obligatoire)

### /datasets

**GET /datasets** : Jeux de données importés, avec leur niveau de qualité et leurs capacités par actif.

**GET /datasets/{d}/plan** : Séances, échéances choisies et changements d'échéance d'un jeu.
  
Paramètres : `d` (texte, obligatoire)

**DELETE /datasets/{d}** : Supprime un jeu importé.
  
Paramètres : `d` (texte, obligatoire)

### /macro

**GET /macro/calendar** : Événements du jeu courant (séparés) et calendrier public ou importé.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`)

**POST /macro/events** : Saisie ou correction horodatée. « manual_clear » exige une note.
  
Corps : [MacroIn](#macroin)

**POST /macro/import** : Calendrier ICS ou CSV. Avec `dataset`, il devient le calendrier historique de ce jeu et de lui seul.
  
Paramètres : `token` (texte, obligatoire), `dataset` (texte ou nul)

**POST /macro/import-series** : Série au modèle CSV, tableau ou fichier complet du BEA, ZIP de la Réserve fédérale : aperçu d'abord, import des lignes choisies ensuite.
  
Paramètres : `token` (texte, obligatoire), `lines` (texte), `theme` (texte)

**GET /macro/releases** : Publications officielles reçues.

**GET /macro/series** : Séries économiques reçues ou importées, niveau ou variation, et séries indisponibles.
  
Paramètres : `ids` (texte), `how` (`niveau` \| `mensuel` \| `annuel` \| `variation`)

**POST /macro/sync** : Synchronise les sources gratuites et règle le rafraîchissement automatique.
  
Paramètres : `auto_min` (entier ou nul), `run` (booléen)

**GET /macro/sync** : État de la dernière synchronisation.

**POST /macro/contact** : Contact facultatif, conservé sur ce poste et transmis au seul BLS, dont le site refuse les programmes anonymes.
  
Corps : [ContactIn](#contactin)

**POST /macro/sources/{sid}/enable** : Active ou désactive une source en option (BCE, Banque d'Angleterre, Banque du Japon). Désactivée, elle n'est plus jamais contactée ; les données reçues restent.
  
Paramètres : `sid` (texte, obligatoire), `on` (booléen)

**POST /macro/sources/{sid}/reset** : Réactive une source arrêtée après vérification de ses conditions.
  
Paramètres : `sid` (texte, obligatoire)

**GET /macro/events/{eid}/reaction** : Réaction des trois actifs autour d'une annonce, depuis l'heure officielle ou la réception.
  
Paramètres : `eid` (texte, obligatoire), `mode` (`demo` \| `replay` \| `paper`), `anchor` (`official` \| `received`)

**GET /macro/brief** : Résumé par règles locales, sans IA. Reste hors du moteur de décision.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`)

**GET /macro/morning** : Résumé du matin à la demande : annonces publiques du jour, créneaux de suspension, dernières valeurs, révisions, manques. Données réelles seulement.

### /feeds

**GET /feeds/status** : Provenance, fraîcheur, droits et quotas de chaque flux.

**POST /feeds/test** : Vérifie une source publique choisie, dans les limites de son quota.
  
Paramètres : `sid` (texte, obligatoire)

**POST /feeds/reconnect** : Reprend la lecture d'un fichier continu au dernier point de contrôle.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`)

### /latency

**GET /latency** : Mesures de latence locales sur 60 secondes et 15 minutes, par actif.

### /gex

**GET /gex** : Exposition gamma de l'actif : par strike, par échéance, murs, Gamma Flip, âge des entrées.
  
Paramètres : `inst` (`MES` \| `MNQ` \| `MGC`, obligatoire), `mode` (`demo` \| `replay` \| `paper`)

**DELETE /gex** : Retire les chaînes chargées.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`), `inst` (`MES` \| `MNQ` \| `MGC` ou nul)

**POST /gex/demo** : Charge une chaîne d'options fictive pour les trois actifs.
  
Paramètres : `mode` (`demo` \| `replay` \| `paper`)

**POST /gex/sandbox** : Net et Gamma Flip sous une hypothèse saisie à la main. Rien n'est enregistré.
  
Corps : [SandboxIn](#sandboxin)

**POST /gex/import** : Importe une chaîne d'options, avec diagnostic ligne par ligne.
  
Paramètres : `token` (texte, obligatoire), `inst` (`MES` \| `MNQ` \| `MGC`, obligatoire), `mode` (`demo` \| `replay` \| `paper`), `source` (texte), `matched` (booléen), `fictive` (booléen), `oi_universe` (nombre ou nul), `delayed` (booléen), `dataset` (texte ou nul)

### /exports

**GET /exports/{kind}** : Export du journal, des trades, des décisions ou de la configuration.
  
Paramètres : `kind` (`journal` \| `trades` \| `executions` \| `config` \| `decisions`, obligatoire), `mode` (`demo` \| `replay` \| `paper`), `fmt` (`json` \| `csv`)

### /shutdown

**POST /shutdown** : Arrêt propre demandé depuis ce poste : l'état est enregistré avant la fermeture.

### /channels

**GET /channels** : Canaux WebSocket disponibles.

## Flux WebSocket

```json
{
  "/stream": {
    "parametres": {
      "mode": [
        "demo",
        "replay",
        "paper"
      ],
      "channels": [
        "market",
        "macro",
        "risk",
        "health"
      ]
    },
    "messages": {
      "snapshot": "état complet",
      "market": "prix, indicateurs, horloge",
      "macro": "calendrier et alertes",
      "risk": "bot, positions, ordres, limites",
      "health": "préparation et incidents",
      "pong": "échange d'horloge"
    }
  },
  "/stream/analysis": {
    "parametres": {
      "id": "identifiant d'analyse"
    }
  }
}
```

`/stream` envoie un instantané, puis des différences numérotées (`seq`) sur quatre canaux. Le client peut envoyer `{"type":"rate","ms":250}` pour changer le rythme, `{"type":"resync"}` pour recevoir un nouvel instantané et `{"type":"ping","c0":…}` pour l'échange d'horloge.

## Corps des requêtes

### AnalysisIn

| Champ | Type | Défaut |
|---|---|---|
| `mode` | `demo` \| `replay` \| `paper` | `"demo"` |
| `instruments` | liste de `MES` \| `MNQ` \| `MGC` | `null` |
| `horizons` | liste de `5` \| `30` | `null` |
| `include_gex` | booléen | `false` |
| `config_id` | entier ou nul | `null` |

Un champ inconnu est refusé.

### BacktestIn

| Champ | Type | Défaut |
|---|---|---|
| `plan` | `single` \| `exits` \| `macro` \| `ablation` \| `stress` \| `neighbors` \| `personal` \| `intrabar` \| `optimize` \| `walkforward` \| `study` \| `ohlcv` | `"single"` |
| `source` | texte | `"synthetic"` |
| `sessions` | entier, min. 5, max. 250 | `15` |
| `exit_mode` | `scalping` \| `day` \| `hybrid` ou nul | `null` |
| `roots` | liste de `MES` \| `MNQ` \| `MGC` | `null` |
| `date_from` | texte ou nul | `null` |
| `date_to` | texte ou nul | `null` |
| `config_id` | entier ou nul | `null` |
| `view` | `observed` \| `corrected` | `"observed"` |
| `train` | entier, min. 5, max. 200 | `60` |
| `test` | entier, min. 5, max. 100 | `20` |

Un champ inconnu est refusé.

### BotIn

| Champ | Type | Défaut |
|---|---|---|
| `mode` | `demo` \| `replay` \| `paper` | `"demo"` |
| `inst` | `MES` \| `MNQ` \| `MGC` ou nul | `null` |
| `incident` | `coupure` \| `trou` \| `spread` \| `fige` \| `saut` ou nul | `null` |
| `seconds` | entier, min. 5, max. 1800 | `60` |
| `ticks` | entier, min. -400, max. 400 | `4` |
| `policy` | `observation` \| `assisted` \| `auto` ou nul | `null` |
| `signal_id` | texte ou nul | `null` |
| `trade_id` | texte ou nul | `null` |
| `comment` | texte ou nul | `null` |

Un champ inconnu est refusé.

### ConfigIn

| Champ | Type | Défaut |
|---|---|---|
| `doc` | objet | obligatoire |
| `activate` | booléen | `true` |
| `mode` | `demo` \| `replay` \| `paper` ou nul | `null` |

Un champ inconnu est refusé.

### ContactIn

| Champ | Type | Défaut |
|---|---|---|
| `contact` | texte | `""` |

Un champ inconnu est refusé.

### GexIn

| Champ | Type | Défaut |
|---|---|---|
| `include_gex` | booléen | obligatoire |

Un champ inconnu est refusé.

### ImportIn

| Champ | Type | Défaut |
|---|---|---|
| `token` | texte | obligatoire |
| `name` | texte | `"Import"` |
| `kind` | `trades` \| `quotes` \| `bars` | obligatoire |
| `mapping` | objet | obligatoire |
| `timezone` | texte | `"UTC"` |
| `dataset` | texte ou nul | `null` |
| `source` | texte | `"Import local"` |
| `rights` | booléen | `false` |
| `signed_by_source` | booléen | `true` |
| `delay_s` | nombre ou nul | `null` |
| `contracts` | objet ou nul | `null` |
| `calendar` | objet ou nul | `null` |
| `sequence_contiguous` | booléen | `false` |
| `fictive` | booléen | `false` |
| `since` | texte ou nul | `null` |
| `keep_timezone` | booléen | `false` |

Un champ inconnu est refusé.

### MacroIn

| Champ | Type | Défaut |
|---|---|---|
| `mode` | `demo` \| `replay` \| `paper` | `"demo"` |
| `kind` | `schedule` \| `consensus` \| `release` \| `revision` \| `cancel` \| `postpone` \| `conference_end` \| `manual_clear` | obligatoire |
| `event_id` | texte | obligatoire |
| `data` | objet | `null` |

Un champ inconnu est refusé.

### ModelIn

| Champ | Type | Défaut |
|---|---|---|
| `include_gex` | booléen | `false` |
| `source` | texte | `"synthetic"` |
| `sessions` | entier, min. 10, max. 400 | `20` |
| `instruments` | liste de `MES` \| `MNQ` \| `MGC` | `null` |
| `horizons` | liste de `5` \| `30` | `null` |

Un champ inconnu est refusé.

### ReplayIn

| Champ | Type | Défaut |
|---|---|---|
| `mode` | `demo` \| `replay` \| `paper` | `"demo"` |
| `action` | `load` \| `play` \| `pause` \| `step` \| `seek` \| `speed` \| `reset` | obligatoire |
| `source` | objet ou nul | `null` |
| `speed` | nombre, max. 1000 ou nul | `null` |
| `step` | `tick` \| `bar` \| `signal` \| `refusal` ou nul | `null` |
| `t` | entier ou nul | `null` |
| `inst` | `MES` \| `MNQ` \| `MGC` ou nul | `null` |

Un champ inconnu est refusé.

### SandboxIn

| Champ | Type | Défaut |
|---|---|---|
| `inst` | `MES` \| `MNQ` \| `MGC` | obligatoire |
| `mode` | `demo` \| `replay` \| `paper` | `"demo"` |
| `call_share` | nombre, min. -1, max. 1 | obligatoire |
| `put_share` | nombre, min. -1, max. 1 | obligatoire |

Un champ inconnu est refusé.

## Exemples réels

Appels exécutés pendant l'écriture de cette page sur la démo fictive. Les longues réponses sont raccourcies.

### GET /health

Réponse 200 :

```json
{
 "name": "MACROFLOW",
 "version": "2.3.0",
 "pid": 32095,
 "status": "ok",
 "uptime_s": 1,
 "memory_mb": 300,
 "cpu_s": 1.94,
 "python": "3.12.3",
 "os": "Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39",
 "cpu": 4,
 "real_trading": false,
 "cost_eur": 0,
 "network_contacted": []
}
```

### GET /state

Réponse 200 :

```json
{
 "mode": "demo",
 "mode_label": "Démo",
 "run": "demo-demo-d96342",
 "source": {
  "type": "scenario",
  "key": "demo"
 },
 "badge": {
  "text": "DÉMO FICTIVE",
  "kind": "demo"
 },
 "fictive": true,
 "title": "Parcours guidé : attente, rebond, annonce, reprise",
 "now": 1773756000100001,
 "t0": 1773748800021000,
 "t1": 1773777599989196,
 "day": "2026-03-17",
 "playing": false,
 "speed": 1.0,
 "bot": {
  "running": false,
  "paused": false,
  "killed": false,
  "policy": "auto",
  "status": "NON DÉMARRÉ"
 },
 "…": "18 autres champs"
}
```

### GET /instruments

Réponse 200 :

```json
[
 {
  "root": "MES",
  "contract": "MES-DEMO",
  "provider_id": "SYNTH:MES",
  "month": "2099-12",
  "last_trade": "2099-12-18",
  "first_notice": null,
  "missing": [],
  "name": "Micro E-mini S&P 500",
  "venue": "CME",
  "currency": "USD",
  "unit": "points d'indice",
  "qty_unit": "contrat",
  "qty_step": 1,
  "tick": 0.25,
  "…": "20 autres champs"
 },
 {
  "root": "MNQ",
  "contract": "MNQ-DEMO",
  "provider_id": "SYNTH:MNQ",
  "month": "2099-12",
  "last_trade": "2099-12-18",
  "first_notice": null,
  "missing": [],
  "name": "Micro E-mini Nasdaq-100",
  "venue": "CME",
  "currency": "USD",
  "unit": "points d'indice",
  "qty_unit": "contrat",
  "qty_step": 1,
  "tick": 0.25,
  "…": "20 autres champs"
 },
 "… 1 autres"
]
```

### POST /analyses

Démarre une analyse. Sans `include_gex`, le GEX est exclu..

Requête :

```json
{
 "mode": "demo",
 "instruments": [
  "MES"
 ],
 "horizons": [
  5,
  30
 ],
 "include_gex": false
}
```

Réponse 200 :

```json
{
 "id": "A-3229520d8b"
}
```

### GET /analyses/A-3229520d8b

Lecture du résultat.

Réponse 200 :

```json
{
 "id": "A-3229520d8b",
 "status": "terminée",
 "stage": 3,
 "stages": [
  "Vérification des données",
  "… 3 autres"
 ],
 "mode": "demo",
 "run": "demo-demo-d96342",
 "t_ref": 1773756000100001,
 "badge": {
  "text": "DÉMO FICTIVE",
  "kind": "demo"
 },
 "fictive": true,
 "config": "7961001a37ce",
 "model_config": "1d381b446f3f",
 "score_version": "A4-1",
 "include_gex": false,
 "first_ms": 2.8049,
 "…": "6 autres champs"
}
```

### POST /bot/start

Démarre la simulation. Aucun ordre réel n'existe dans MACROFLOW..

Requête :

```json
{
 "mode": "demo"
}
```

Réponse 200 :

```json
{
 "ok": true,
 "message": "ok",
 "bot": {
  "running": true,
  "paused": false,
  "killed": false,
  "policy": "auto",
  "status": "ACTIF"
 }
}
```

### POST /replay

Avance jusqu'au prochain signal.

Requête :

```json
{
 "mode": "demo",
 "action": "step",
 "step": "signal"
}
```

Réponse 200 :

```json
{
 "mode": "demo",
 "mode_label": "Démo",
 "run": "demo-demo-d96342",
 "source": {
  "type": "scenario",
  "key": "demo"
 },
 "badge": {
  "text": "DÉMO FICTIVE",
  "kind": "demo"
 },
 "fictive": true,
 "title": "Parcours guidé : attente, rebond, annonce, reprise",
 "now": 1773756240457007,
 "t0": 1773748800021000,
 "t1": 1773777599989196,
 "day": "2026-03-17",
 "playing": false,
 "speed": 1.0,
 "bot": {
  "running": true,
  "paused": false,
  "killed": false,
  "policy": "auto",
  "status": "ACTIF"
 },
 "…": "18 autres champs"
}
```

### GET /orders

Réponse 200 :

```json
[
 {
  "order_id": "O:demo-demo-d96342:MES:A:L:1773756120:E",
  "inst": "MES",
  "role": "entry",
  "side": 1,
  "typ": "stop",
  "qty": 4,
  "rem": 4,
  "px": 27633,
  "t_submit": 1773756240100000,
  "t_active": 1773756240250000,
  "t_expire": 1773756360000000,
  "trade_id": null,
  "intent_id": "I:demo-demo-d96342:MES:A:L:1773756120",
  "status": "accepté",
  "…": "5 autres champs"
 }
]
```

### GET /signals

Réponse 200 :

```json
[
 {
  "signal_id": "demo-demo-d96342:MES:A:L:1773756120",
  "inst": "MES",
  "strat": "A",
  "side": 1,
  "t": 1773756240000000,
  "bar_start": 1773756180000000,
  "V": 27624.4183,
  "T": 2,
  "level": "vah",
  "trigger": 27633,
  "stop": 27625,
  "invalid": 27626,
  "dist": 8,
  "space_r": 1.375,
  "…": "9 autres champs"
 }
]
```

### POST /imports

Après `POST /imports/validate`, qui renvoie `token` et l'association proposée des colonnes.

Requête :

```json
{
 "token": "ad9ba7bd0f5f46f882ebb090e15ee034-transactions.csv",
 "kind": "trades",
 "mapping": {
  "event_time_utc": "event_time_utc",
  "instrument_id": "instrument_id",
  "price": "price",
  "quantity": "quantity",
  "received_at_utc": "received_at_utc",
  "venue": "venue",
  "sequence": "sequence",
  "trade_id": "trade_id",
  "aggressor_side": "aggressor_side",
  "flags": "flags",
  "best_bid": null,
  "best_ask": null,
  "bid_size": null,
  "ask_size": null
 },
 "timezone": "UTC",
 "name": "petit jeu",
 "source": "Exemple MACROFLOW",
 "rights": true,
 "signed_by_source": true,
 "fictive": true
}
```

Réponse 200 :

```json
{
 "ok": true,
 "report": {
  "kind": "trades",
  "rows": 12,
  "valid": 12,
  "errors": 0,
  "error_lines": [],
  "warnings": {},
  "first": "2026-03-17T13:30:01Z",
  "last": "2026-03-17T13:32:30Z",
  "contracts": [
   "MES-DEMO"
  ],
  "roots": [
   "MES"
  ],
  "by_root": {
   "MES": {
    "rows": 12,
    "signed_pct": 98.65
   }
  },
  "timezone": {
   "ok": null,
   "text": "",
   "suggestion": null
  },
  "signed_pct": 98.65,
  "sequence": {
   "numbered": 12,
   "gaps": 0,
   "missing": 0,
   "declared": false
  }
 },
 "dataset": {
  "id": "petit-jeu-bd6eb5",
  "name": "petit jeu",
  "created": 1798124292.6966,
  "files": {
   "trades": [
    {
     "file": "trades-1.parquet",
     "report": {
      "kind": "trades",
      "rows": 12,
      "valid": 12,
      "errors": 0,
      "warnings": {},
      "first": "2026-03-17T13:30:01Z",
      "last": "2026-03-17T13:32:30Z",
      "contracts": [
       "MES-DEMO"
      ],
      "…": "5 autres champs"
     }
    }
   ]
  },
  "version": 1,
  "source": "Exemple MACROFLOW",
  "rights": true,
  "signed_by_source": true,
  "sequence_contiguous": false,
  "fictive": true,
  "provenance": "sactions.csv",
  "level": "B",
  "capabilities": {
   "MES": {
    "level": "B",
    "VWAP": "exact",
    "Volume Profile": "exact",
    "CVD": "exact",
    "Footprint": "exact",
    "RVOL": "exact",
    "ATR": "exact",
    "Exécution simulée": "impossible sans cotations"
   }
  }
 }
}
```

### POST /configs/validate

Erreur 422 : chaque réglage refusé est nommé avec sa borne.

Requête :

```json
{
 "doc": {
  "name": "essai",
  "global": {
   "risk_trade_pct": 50
  },
  "overrides": {}
 }
}
```

Réponse 422 :

```json
{
 "error": "Réglages refusés",
 "errors": [
  {
   "key": "risk_trade_pct",
   "scope": "global",
   "label": "Risque par trade",
   "message": "Risque par trade (global) : 50.0 hors bornes [0.01 ; 5.0] % des fonds propres de début de séance"
  }
 ]
}
```

### GET /macro/events/DEMO-IPC/reaction?anchor=official

Réaction des trois actifs, ici avant la publication.

Réponse 200 :

```json
{
 "event": {
  "event_id": "DEMO-IPC",
  "family": "CPI",
  "title": "IPC mensuel (fictif)",
  "kind": "major",
  "country": "US",
  "source": "Calendrier fictif MACROFLOW",
  "link": "",
  "provider_id": "",
  "period": "février 2026",
  "unit": "%",
  "transform": "variation mensuelle CVS",
  "scheduled": 1773757800000000,
  "precision": "minute",
  "tz": "America/New_York",
  "…": "28 autres champs"
 },
 "anchor": "official",
 "t0": null,
 "insts": {
  "MES": {
   "available": false,
   "reason": "heure de publication non vérifiée"
  },
  "MNQ": {
   "available": false,
   "reason": "heure de publication non vérifiée"
  },
  "MGC": {
   "available": false,
   "reason": "heure de publication non vérifiée"
  }
 },
 "concurrent": [
  "Stocks des grossistes (fictif)"
 ],
 "note": "Observation descriptive. Simultanéité ne vaut pas causalité.",
 "hypothesis": null
}
```

### GET /feeds/status

Réponse 200 :

```json
{
 "market": [
  {
   "mode": "demo",
   "inst": "MES",
   "contract": "MES-DEMO",
   "provider": "Générateur MACROFLOW",
   "status": "DÉMO",
   "depth": "transactions signées + meilleures cotations",
   "feed": "ok",
   "last": 1773756240021000,
   "…": "8 autres champs"
  },
  "… 2 autres"
 ],
 "imports": [
  {
   "what": "Données de marché",
   "source": "petit jeu · Exemple MACROFLOW",
   "status": "DÉMO",
   "detail": "niveau B, droits déclarés",
   "received": 1798124292.6966
  }
 ],
 "macro": [
  {
   "optional": false,
   "id": "bls_api",
   "verified": null,
   "check": "Limites annoncées par le BLS (25 requêtes, 25 séries, 10 ans) retrouvées par recherche le 23/12/2026. Page off…",
   "name": "BLS · API publique v1",
   "url": "https://api.bls.gov/publicAPI/v1/timeseries/data/",
   "mode": "JSON sans inscription",
   "cost": 0,
   "…": "17 autres champs"
  },
  "… 12 autres"
 ],
 "contact": "",
 "sync": {
  "running": false,
  "report": null,
  "at": null,
  "auto_min": 0
 },
 "allowed_domains": [
  "api.bls.gov",
  "… 9 autres"
 ],
 "contacted": [],
 "datasets": [
  {
   "id": "petit-jeu-bd6eb5",
   "name": "petit jeu",
   "created": 1798124292.6966,
   "files": {
    "trades": [
     {
      "file": "trades-1.parquet",
      "report": {
       "kind": "trades",
       "rows": 12,
       "valid": 12,
       "errors": 0,
       "warnings": {},
       "first": "2026-03-17T13:30:01Z",
       "last": "2026-03-17T13:32:30Z",
       "contracts": [
        "MES-DEMO"
       ],
       "…": "5 autres champs"
      }
     }
    ]
   },
   "version": 1,
   "source": "Exemple MACROFLOW",
   "rights": true,
   "signed_by_source": true,
   "…": "5 autres champs"
  }
 ],
 "real_time": "Aucune source gratuite, officielle et autorisée de transactions CME ou COMEX en temps réel n'a été identifiée.…"
}
```

### GET /chart?inst=MES&tf=7

Erreur 400 : valeur non admise.

Réponse 400 :

```json
{
 "error": "Unité de temps : 1, 5, 15 ou 60 minutes"
}
```

### GET /analyses/inconnue

Erreur 404.

Réponse 404 :

```json
{
 "error": "Analyse inconnue"
}
```

### POST /bot/start

Page ouverte hors de MACROFLOW (origine `null`) : refusée.

Requête :

```json
{}
```

Réponse 403 :

```json
{
 "error": "Origine non autorisée"
}
```
