# Fichiers d'exemple

Tout est **fictif** et reproductible avec `python scripts/generer_exemples.py --long`. À l'import, cochez « Ce sont des données fictives ».

| Fichier | Contenu | Où l'importer |
|---|---|---|
| `petit/transactions.csv` | 12 transactions MES, recalculables à la main | Imports |
| `petit/cotations.csv` | cotations du même extrait | Imports, « Ajouter à » |
| `petit/bougies.csv` | les 3 mêmes minutes en bougies (niveau C) | Imports |
| `long/transactions-fictives.parquet` | 13 séances, trois actifs, environ 810 000 transactions signées | Imports |
| `long/cotations-fictives.parquet` | cotations de la dernière séance (17/03/2026) | Imports, « Ajouter à » |
| `macro/calendrier-historique-fictif.csv` | deux annonces avec heures de réception | Imports, « Attacher un calendrier historique » |
| `macro/serie-fictive.csv` | série au modèle CSV | Conjoncture, « Importer une série » |
| `macro/tableau-bea-fictif.csv` | tableau construit au format des tableaux du BEA | Conjoncture, « Importer une série » |
| `plateformes/MES 06-26.Last.txt` | trois débuts de séance fictifs, dans la forme d'un export NinjaTrader 8, à l'heure de New York | Imports |
| `plateformes/MNQM26_FUT_CME.scid` | la même chose pour MNQ, dans la forme d'un fichier Sierra Chart | Imports |
| `options/chaine-MES-fictive.csv` | 210 options avec positions nettes supposées | Options · GEX |
| `flux/flux-fictif.csv` | lignes au format du fichier continu | Imports, « Fichier mis à jour en continu » |

## Vérifier le petit jeu à la main

**Minute 09:30.** 100 contrats à 6 900,00 (achat), 200 à 6 900,25 (vente), 700 à 6 900,50 (achat).

- VWAP = (100 × 6 900,00 + 200 × 6 900,25 + 700 × 6 900,50) / 1 000 = **6 900,40**
- Variance = (100 × 0,40² + 200 × 0,15² + 700 × 0,10²) / 1 000 = 0,0275, soit un sigma de **0,1658** point
- Delta = 800 − 200 = **+600**

**Minute 09:31.** 70 achetés, 30 vendus, 20 sans agresseur connu, tous à 6 900,50.

- Delta **+40**, delta relatif 40 / 100 = **0,40**, couverture 100 / 120 = **83,3 %**
- Sous le seuil de 90 %, D3 devient N/D et le mode strict refuse toute entrée
- VWAP = (1 000 × 6 900,40 + 120 × 6 900,50) / 1 120 = **6 900,4107**

**Minute 09:32.** Trois déséquilibres diagonaux acheteurs de suite, donc un empilement.

| Prix | Ventes au bid | Achats à l'ask | Achats / ventes juste en dessous |
|---|---|---|---|
| 6 901,50 | 0 | 120 | 120 / 40 = 3 |
| 6 901,25 | 40 | 90 | 90 / 30 = 3 |
| 6 901,00 | 30 | 60 | 60 / 20 = 3 |
| 6 900,75 | 20 | 0 | bord de grille |

Le CVD termine à 600 + 40 + 180 = **820**. Ces résultats sont contrôlés par `tests/test_70_exemples.py`.
