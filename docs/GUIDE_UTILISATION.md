# Guide d'utilisation

## La démo en cinq minutes

L'onglet **Guide** (code `AID`) contient un bouton pour chaque étape. Voici ce que vous devez voir.

| # | Où cliquer | Ce qui se passe |
|---|---|---|
| 1 | **Explorer la démo** à l'ouverture, ou **Analyser maintenant** en haut à gauche | Trois actifs, deux horizons, trois scores sur 100 chacun. Il est 10:00 à New York, l'annonce fictive tombe dans 30 minutes |
| 2 | Une ligne **5 min** ou **30 min** dans une fiche | « Pourquoi ce résultat ? » : les six indicateurs, leur règle, leur rôle dans le score |
| 3 | Guide, **Activer sur l'exemple** | Le GEX d'une chaîne fictive s'ajoute, marqué « GEX informatif ». Il ne change aucun score : ses données sont inventées et aucun modèle enrichi n'est validé |
| 4 | L'interrupteur **Inclure le GEX dans l'analyse** | Retour immédiat aux six indicateurs, chiffres identiques |
| 5 | **Démarrer le bot** | La colonne de droite dit ce qu'il attend : « Attendre le retour du prix sur le VWAP » |
| 6 | **Prochain signal** | 10:04 : signal confirmé sur MES, stop d'achat en attente, risque et quantité affichés |
| 7 | **100×** puis **Lecture** | Objectifs partiels à 10:07 et 10:10. À 10:20, les entrées sont suspendues. À 10:30, l'annonce tombe et le stop suiveur solde le trade |
| 8 | Guide, **Aller à 10:31** | Surprise de +0,1 point, réaction des trois marchés côte à côte, entrées suspendues |
| 9 | **+ 1 bougie** jusqu'à 10:41 | La suspension se lève. Le bot exige un spread stable et une barre entièrement postérieure |
| 10 | Guide, **Voir le refus** | Autre scénario : MES et MNQ confirment à la même minute, le second est refusé par la limite de groupe |
| | *Variante :* Atelier de stratégie, **Risque**, risque par trade à 0,01 %, **Enregistrer et activer**, **Recommencer**, **Démarrer le bot**, **Prochain refus** | Entrée trop risquée pour le budget : « Quantité admissible : 0 ». **Profil initial** rétablit les réglages |
| 11 | Guide, **Ouvrir le laboratoire**, puis **Lancer l'étude** | Scalping, day trading et hybride à partir des mêmes entrées |

**Ce que la démo ne prouve pas :** ni gain, ni qualité de prévision, ni vitesse de marché réel. Ses données sont fabriquées pour montrer chaque situation.

## Se repérer

- **À gauche**, les fonctions, toujours visibles. `Ctrl K` cherche une fonction par nom ou par code.
- **En haut**, l'analyse, les horloges, l'âge des données, le bot, l'arrêt d'urgence.
- **Dessous**, la lecture du scénario. Un clic sur la barre de temps déplace le replay. La suite n'est jamais montrée.
- `1` `2` `3` changent d'actif, `Espace` lance ou met en pause, `→` avance d'une bougie, `A` analyse. Aucun raccourci ne passe d'ordre.
- Les panneaux se redimensionnent à la souris. Dispositions et calques sont mémorisés.

## Lire une analyse

![Pourquoi ce résultat](images/pourquoi.png)

Les trois nombres se partagent 100 points. Ce sont des **appuis techniques**, pas des chances. « Indécis » : les deux premiers scénarios se valent. « Contradictoire » : le prix et le flux d'ordres s'opposent. « Range » : un vrai scénario de marché latéral, pas une absence de réponse.

La ligne du bas donne le nombre d'indicateurs exploitables, la qualité des données, l'heure de fin de la projection et le statut du GEX. Une analyse n'ouvre, ne modifie et n'annule jamais un ordre.

Pendant le calcul, le bouton devient **Annuler** et montre l'étape et le temps écoulé. Les durées projetées, 5 et 30 minutes au départ, se changent dans l'atelier, famille **Analyse**.

Après l'échéance, l'onglet **Analyse** compare la prévision figée au résultat observé.

## Le bot de simulation

| Politique | Effet |
|---|---|
| Observation | Explique les signaux, n'ouvre rien |
| Assisté | Vous confirmez chaque ordre simulé. Une proposition périmée est annulée |
| Automatique | Place chaque ordre simulé conforme |

Les trois passent par le même contrôle du risque. **Pause** bloque les entrées et continue de gérer les positions. **Arrêt d'urgence** demande en plus la clôture de tout : la position reste affichée tant que la sortie n'est pas exécutée.

Tout se règle dans l'**Atelier de stratégie** : réglage global, exception par actif, valeur effective, aide et formule. Cloner, comparer, exporter et revenir au profil initial y sont possibles. Le panneau **Simuler un incident** provoque une coupure, des messages perdus, un spread élargi, des cotations figées ou un saut de prix.

**Trois listes à ne pas confondre.** *Ordres et journal* sépare les ordres du bot de ses exécutions, chacune avec son identifiant. Les transactions du marché défilent dans l'onglet **Footprint**, avec un filtre de taille.

## Macro

![Réaction des trois marchés](images/reaction.png)

- **Macro et calendrier** : annonces du jeu, unité, source, effet sur chaque actif, filtres, saisie d'une estimation ou d'une publication, report, annulation. Pour qu'une annonce secondaire suspende un actif, ajoutez son nom dans l'atelier, **Filtre macro**. Heure inconnue : l'actif reste suspendu ce jour-là jusqu'à la réception du chiffre ou à une levée après vérification. Heure approximative : quinze minutes de marge de chaque côté.
- **Réaction des marchés** : les trois actifs autour de l'annonce, depuis l'heure officielle ou depuis la réception.
- **Conjoncture** : séries, taux, fourchette cible de la Fed, synchronisation gratuite, et **Établir le résumé** pour préparer la séance.

![Conjoncture, données officielles](images/conjoncture.png)

Quelques séries s'importent en deux gestes, puis **Choisir un fichier** :

- **PCE et PIB** : site du BEA, rubrique « Flat Files », fichiers mensuel et trimestriel.
- **Production industrielle, dollar, taux d'escompte** : lien **XML** des pages H.15, G.17 et H.10 de la Réserve fédérale.

Les liens sont dans le panneau **Importer une série**.

Le calendrier d'un replay appartient à son jeu de données. Le calendrier public du jour ne s'y mélange jamais.

## Importer un historique

1. **Imports**, déposez `samples/petit/transactions.csv` pour essayer.
2. Vérifiez les colonnes proposées et le fuseau, cochez ce qui est vrai, puis **Contrôler et importer**.
3. Ajoutez les cotations au même jeu avec **Ajouter à**.
4. Attachez si besoin un calendrier historique, puis **Rejouer cette séance**.

**Vous avez NinjaTrader ou Sierra Chart ?** Déposez leur fichier tel quel.

| Plateforme | Quel fichier | Ce que MACROFLOW en tire |
|---|---|---|
| NinjaTrader 8 | *Historical Data*, *Export*, type *Tick*, *Last* : un `.txt` par contrat | Transactions, bid et ask de chaque transaction, sens déduit |
| Sierra Chart | Le `.scid` du contrat, dans le dossier *Data*, en stockage « 1 Tick » | Transactions, bid et ask, sens lu dans les volumes au bid et à l'ask |

Gardez le nom d'origine : il donne le contrat. Le format reconnu et chaque hypothèse s'affichent avant l'import. La date de dernière négociation est proposée pour MES et MNQ (troisième vendredi) ; comparez-la à la fiche du CME. Pour MGC, saisissez-la.

Tant que vous ne cochez pas « Le sens de l'agresseur vient du fournisseur », le CVD et le footprint portent la mention « estimé » et le bot n'entre pas. Le réglage expérimental `allow_estimated` lève ce blocage.

Un mauvais fuseau est repéré avant tout enregistrement : MACROFLOW cherche la pause de 17 h à 18 h de New York, ou l'ouverture de 9 h 30, et propose le bon. **Depuis le** permet de ne garder que la fin d'un gros fichier.

Essayez avec les deux fichiers fictifs de `samples/plateformes`.

Votre source numérote chaque transaction sans saut ? Cochez-le : un numéro absent prouve alors un trou. Les minutes touchées sortent des références du RVOL et les entrées restent bloquées jusqu'à la séance suivante. Sans cette garantie, les sauts sont seulement comptés.

Chaque ligne refusée est citée avec son motif. `samples/LISEZMOI.md` donne les résultats attendus, recalculables à la main.

La fiche du jeu liste aussi les échéances, leurs jours restants et la décision prise. Le référentiel complet des trois contrats est dans **Sources et latence**, panneau **Contrats suivis**.

**Fichier mis à jour en continu** lit un CSV que votre propre outil complète. L'application reprend au bon endroit après une coupure. Si vos données ont un retard, indiquez-le : la source est alors dite différée.

## Laboratoire

![Laboratoire](images/laboratoire.png)

| Étude | Question |
|---|---|
| Comparer les sorties | Quelle gestion donne quoi, à entrées égales ? |
| Apport du filtre macro | Qu'évite-t-il, que fait-il manquer ? |
| Apport de chaque filtre | Que se passe-t-il si on en retire un ? |
| Coûts et délais | Le résultat résiste-t-il à des frais doublés ou triplés ? |
| Optimisation limitée, validation glissante | Un réglage tient-il hors de la période où il a été choisi ? |

Chaque étude se limite aux **actifs**, à la **version des réglages** et à la **période** choisis. Les résultats montrent le net cumulé, le drawdown, les gains et pertes moyens, et s'exportent en CSV ou JSON. Avec vos données, la mention « Coûts supposés » reste affichée tant que vous n'avez pas déclaré vos frais et votre marge réels.

L'optimisation choisit sur les données de développement et de validation. Le test final est **scellé** : vous l'ouvrez une seule fois, et cette ouverture est datée. Aucun résultat fictif ne porte de mention « rentable ».

**Préparer les probabilités** entraîne un modèle local. Les diagrammes de fiabilité comparent probabilité prévue et fréquence observée. Sur données fictives, le calcul est montré mais le modèle est toujours refusé.

## Sauvegarder et reprendre

L'état est enregistré en continu dans `var`. Fermez et rouvrez : l'heure du scénario, les positions, le journal et la dernière analyse reviennent. Exports CSV et JSON dans **Ordres et journal** et **Analyse**.

Besoin d'aide sur un message : [ERREURS.md](ERREURS.md). Formules : [METHODES.md](METHODES.md). Réglages : [PARAMETRES.md](PARAMETRES.md).
