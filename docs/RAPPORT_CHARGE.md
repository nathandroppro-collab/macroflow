# Rapport de charge local

> Écrit par `python scripts/charge.py`. Mesures locales sur données fictives. Aucun flux de marché réel n'a été testé : la vitesse d'un marché n'est pas mesurée ici.

MACROFLOW 2.3.0 · 4 cœurs, x86_64, Linux, Python 3.12.3 · mesuré le 24/12/2026 00:37 · dérive entre horloge murale et horloge monotone : 0,001 ms

## Réception locale → indicateurs à jour

Trois actifs en parallèle. Débit de référence : 1000 événements/s, soit une trentaine de fois le débit moyen de la démo. Objectif : p99 ≤ 5 ms. L'attente en file est comprise.

| Débit | Événements/s réels | p50 ms | p95 ms | p99 ms | Max ms | File max | Rattrapage ms | Pertes | Objectif |
|---|---|---|---|---|---|---|---|---|---|
| 1× | 1000 | 0,013 | 0,055 | 0,063 | 1,988 | 1 | 0,000 | 0 | atteint |
| 5× | 5000 | 0,006 | 0,050 | 0,089 | 0,963 | 3 | 0,000 | 0 | atteint |
| 10× | 10000 | 0,004 | 0,044 | 0,353 | 2,157 | 20 | 0,000 | 0 | atteint |

Par actif, à 10× :

| Actif | n | p50 | p95 | p99 | Max |
|---|---|---|---|---|---|
| MES | 19973 | 0,004 | 0,044 | 0,337 | 1,885 |
| MNQ | 20846 | 0,004 | 0,044 | 0,351 | 2,157 |
| MGC | 19181 | 0,005 | 0,044 | 0,364 | 2,073 |

## « Analyser maintenant »

Démarrage à froid, sans aucun cache : 5,72 s pour préparer les séances de référence. Première analyse ensuite : 15,7 ms.

30 lancements à chaud, trois actifs et deux horizons, cache vidé à chaque fois (6 lignes complètes sur 6) :

| Mesure | p50 ms | p95 ms | Max ms |
|---|---|---|---|
| Clic → premier résultat (serveur) | 1,8 | 5,8 | 144,3 |
| Clic → vue complète (serveur) | 8,2 | 15,6 | 151,4 |

Dépassements de 10 s : 0. Dépassements de 20 s : 0.

## Mode fluide contre mode économe

Démo lue à 20×, écran Marchés en 1920×1080, moyenne de deux passages en ordre alterné. 100 % représente un cœur entièrement occupé.

| Rythme | Processeur, serveur | Processeur, navigateur | Messages/s | Débit Ko/s |
|---|---|---|---|---|
| Fluide 50 ms | 4,9 % | 35,5 % | 37,2 | 25,7 |
| Économe 250 ms | 3,1 % | 16,7 % | 8,3 | 6,8 |

Le mode économe consomme 51 % de processeur en moins sur cette machine. Le navigateur mesuré dessine sans carte graphique : sur un PC équipé, sa part est plus faible.

Le rythme ne change que l'affichage : le moteur traite chaque événement dans les deux cas.

## Historique des mesures

À comparer seulement sur la même machine. Pour juger une optimisation : une mesure avec `--note avant`, le changement, puis une mesure avec `--note après`.

| Date | Note | p99 à 1× / 5× / 10× ms | Analyse p95 ms | À froid s |
|---|---|---|---|---|
| 23/12/2026 23:35 | première mesure ; démarrage à froid mal mesuré ce jour-là (cache disque présent), donc retiré | 0,130 / 0,291 / 0,383 | 15,7 | N/D |
| 24/12/2026 00:37 | version livrée | 0,063 / 0,089 / 0,353 | 15,6 | 5,72 |
