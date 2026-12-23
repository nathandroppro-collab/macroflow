# Rapport de charge local

Mesures locales sur données fictives. Aucun flux de marché réel n'a été testé : la vitesse d'un marché n'est pas mesurée ici.

MACROFLOW 2.3.0 · 4 cœurs, x86_64, Linux, Python 3.12.3 · dérive entre horloge murale et horloge monotone : 0,001 ms

## Réception locale → indicateurs à jour

Trois actifs en parallèle. Débit de référence : 1000 événements/s. Objectif : p99 ≤ 5 ms. L'attente en file est comprise.

| Débit | Événements/s réels | p50 ms | p95 ms | p99 ms | Max ms | File max | Rattrapage ms | Pertes | Objectif |
|---|---|---|---|---|---|---|---|---|---|
| 1× | 1000 | 0,016 | 0,093 | 0,130 | 1,841 | 0 | 0,000 | 0 | atteint |
| 5× | 5000 | 0,008 | 0,060 | 0,291 | 2,929 | 14 | 0,000 | 0 | atteint |
| 10× | 10000 | 0,005 | 0,048 | 0,383 | 5,175 | 50 | 0,000 | 0 | atteint |

Par actif, à 10× :

| Actif | n | p50 | p95 | p99 | Max |
|---|---|---|---|---|---|
| MES | 19973 | 0,005 | 0,051 | 0,407 | 5,065 |
| MNQ | 20846 | 0,004 | 0,046 | 0,378 | 5,175 |
| MGC | 19181 | 0,005 | 0,048 | 0,377 | 4,881 |

## « Analyser maintenant »

Préparation à froid des séances de référence : 0,130 s. Première analyse ensuite : 16,500 ms.

30 lancements à chaud, trois actifs et deux horizons, cache vidé à chaque fois (6 lignes complètes sur 6) :

| Mesure | p50 ms | p95 ms | Max ms |
|---|---|---|---|
| Clic → premier résultat (serveur) | 2,161 | 4,718 | 7,588 |
| Clic → vue complète (serveur) | 13,917 | 15,704 | 16,124 |

Dépassements de 10 s : 0. Dépassements de 20 s : 0.
