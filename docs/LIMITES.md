# Limites et résultats négatifs

Ce qui n'est pas prouvé, ce qui a échoué et ce qui a été corrigé. Rien n'est retiré de cette page parce que c'est défavorable.

## Ce que la démo ne valide pas

- **Aucun gain.** Les prix, les volumes et les annonces sont fabriqués, et certains scénarios sont construits pour montrer un signal réussi.
- **Aucune qualité de prévision.** Les scores sur 100 sont des appuis techniques. Le mode probabilités est refusé sur données fictives.
- **Aucune vitesse de marché.** Les latences mesurent ce poste, pas une bourse.
- **Aucun effet du GEX.** La chaîne d'options de démonstration est inventée.

## Résultats défavorables sur données fictives

Stratégie A, réglages initiaux, 45 séances fictives à graine fixe, quatre contrats par trade en étude isolée :

| Variante | Trades | Net | R moyen | Profit factor |
|---|---|---|---|---|
| Isolée, scalping | 20 | −23,00 $ | +0,06 | 0,97 |
| Isolée, day trading | 20 | +418,00 $ | +0,20 | 1,37 |
| Isolée, hybride | 20 | −45,25 $ | +0,03 | 0,94 |
| Portefeuille, scalping | 20 | +64,75 $ | +0,06 | 1,12 |
| Portefeuille, day trading | 19 | +433,75 $ | +0,26 | 1,49 |
| Portefeuille, hybride | 20 | +43,50 $ | +0,03 | 1,08 |

- **L'étude proposée par défaut (12 séances) est trompeuse** : elle affiche des résultats bien plus flatteurs avec 7 ou 8 trades seulement. Le laboratoire signale maintenant tout échantillon de moins de 30 trades.
- **Vingt trades ne permettent aucune conclusion**, dans un sens ou dans l'autre.
- **Filtre macro** : sur les mêmes 45 séances et 18 annonces fictives, un seul trade écarté, une perte de 58 $ évitée. Échantillon trop faible pour parler d'un apport.
- La stratégie A produit peu de signaux, moins d'un par deux séances. Le journal montre où les candidats s'arrêtent, surtout sur la pente du VWAP et le niveau de la veille.

## Sources publiques essayées depuis l'environnement de développement

| Source | Résultat |
|---|---|
| Trésor US, courbes nominale et réelle | reçues et décodées, six années (5 976 valeurs, jusqu'au 23/12/2026) |
| Réserve fédérale, politique monétaire et discours | reçus et décodés |
| BLS, API v1 | **reçue le 24/12/2026** : neuf séries, 633 valeurs, en une seule requête. Auparavant, un appel par série épuisait le quota de l'adresse partagée (une série sur neuf reçue le 23/12) |
| Réserve fédérale, fichiers XML H.15, G.17 et H.10 | téléchargés à la main et importés le 24/12/2026 : sept séries, valeurs jusqu'au 22/12/2026. Le site annonce ce téléchargement comme manuel, donc MACROFLOW ne l'automatise pas |
| Fed de New York, fourchette cible et taux effectif | **reçus le 24/12/2026** sans clé : 1 498 jours depuis janvier 2021. Fourchette de 4,00 à 4,25 % en vigueur depuis le 10/12/2026, taux effectif 4,14 % |
| Census, ventes au détail | **reçues le 24/12/2026** : 83 mois, quatre séries. Novembre 2026 : 748,7 milliards de dollars, 0,0 % sur un mois. Les variations recalculées retrouvent celles que le Census publie |
| BCE, taux de dépôt et communiqués ; Banque d'Angleterre et Banque du Japon, actualités | **reçus le 24/12/2026** : 2 184 jours, puis 15, 50 et 50 messages. Taux de dépôt 2,75 %. La réponse chiffrée de la BCE peut prendre plus de dix secondes |
| Ministère du Travail, allocations chômage | **refusé** le 24/12/2026 (HTTP 403) : son site bloque les programmes. MACROFLOW ne contourne pas ce refus ; lien et import CSV proposés |
| BLS, flux RSS et calendrier ICS | **refusés** le 24/12/2026 (HTTP 403) : le site du BLS bloque les programmes qui n'indiquent aucun contact. MACROFLOW n'en transmet aucun par défaut et n'essaie pas de contourner ce refus. Décodeurs testés sur des exemples locaux |
| BEA, fichiers complets mensuel et trimestriel, tableaux 1.1.1 et 2.8.4 en CSV | téléchargés sur leur site et importés le 24/12/2026 : PCE jusqu'en novembre 2026, PIB du 3e trimestre à +4,3 %. Les deux formats donnent les mêmes valeurs. Leur site interdit la collecte automatique de ces fichiers : l'import reste manuel |

Contrôles croisés : le rendement à 10 ans du 22/12/2026 vaut 5,02 % dans le flux du Trésor comme dans le fichier H.15 de la Réserve fédérale. Le taux effectif des Fed Funds est identique dans le flux de la Fed de New York et dans ce même fichier, sur les 1 498 jours communs.

Particularité relevée : le fichier H.10 déclare l'indice dollar en base janvier 1997, alors que ses valeurs moyennes valent 100 en janvier 2006. MACROFLOW affiche la base vérifiée sur les données.

Caractéristiques des contrats : MES, MNQ et MGC (10 onces, 0,10 = 1 USD) retrouvées par recherche dans les pages officielles du CME, conformes au cahier des charges. Le site du CME refuse toute lecture automatique et l'interdit dans ses conditions : MACROFLOW n'en extrait donc rien, et les pages n'ont pas été relues directement.

## Non essayé

- Un PC personnel sous Windows 10 ou 11. La vérification a porté sur une vraie machine Windows Server 2025, qui partage la version de Windows 11 24H2. Voir [INSTALLATION_WINDOWS.md](INSTALLATION_WINDOWS.md).
- De vraies transactions MES, MNQ ou MGC : aucune source gratuite autorisée n'était disponible. Les imports ont été testés avec des fichiers fictifs au format demandé.
- Une vraie chaîne d'options.
- Le mode probabilités sur données réelles. Les calculs ont été testés sur des données artificielles isolées.

## Défauts trouvés par les tests, puis corrigés

| Défaut | Correction |
|---|---|
| Un modèle sans information battait parfois la référence par chance | Critère supplémentaire : gain positif à 95 % sur journées rééchantillonnées |
| Un entier finissant par zéro perdait ce zéro à l'écran (`6 910` affiché `691`) | Corrigé. 304 valeurs affichées sont maintenant comparées au moteur à chaque test |
| Lecture d'une étude pendant son calcul : erreur intermittente | Copie figée renvoyée, test de concurrence ajouté |
| Deux ouvertures simultanées du test final scellé | Verrou, et ouverture enregistrée avant le calcul |
| Script PowerShell bloqué quand Python porte un nom simple | Corrigé après exécution réelle du script |
| « Prochain refus » allait jusqu'à la fin de séance s'il n'y en avait plus | Retour exact à l'instant de départ, avec un message |
| Le guide partait de l'heure de l'ancien scénario | Corrigé, chaque bouton du guide est testé dans un navigateur |
| Neuf appels au BLS par synchronisation, quota vite atteint | Une seule requête pour toutes les séries |
| Laboratoire sans choix des actifs, de la version ni des dates sur données fictives | Sélecteurs ajoutés, trouvés manquants à la relecture du cahier des charges |
| Un vrai tableau trimestriel du BEA aurait eu tous ses trimestres datés de décembre. L'exemple construit pour les tests ne montrait pas l'erreur | En-tête réel reconnu, extraits réels ajoutés aux tests, et refus de toute période en double |
| Variation annuelle du taux de chômage présentée en % | Un taux varie désormais en points |
| Fermer MACROFLOW pendant une étude : arrêt en plus de 10 s, ou quatre processus de calcul oubliés après une fermeture brutale | Arrêt en moins d'une seconde, aucun processus orphelin, étude marquée « interrompu ». Trouvé en observant la machine, testé depuis |
| Deux copies de MACROFLOW sur le même PC : la seconde pouvait se croire déjà lancée | Chaque copie vérifie que le serveur qui répond est bien le sien |
| Vue « 5 ans » avec deux années de taux seulement | Six années synchronisées |
| Calendrier et positions coupés à droite en 1366 px | Colonnes regroupées, tout tient |
| Étude isolée des sorties : la perte journalière pouvait encore couper un trade ou annuler une entrée. Sans effet sur les études déjà publiées, dont les entrées étaient identiques | Ces limites ne s'appliquent plus à l'étude isolée. Test dédié |
| Perte journalière franchie par la clôture d'un trade : un ordre en attente sur un autre actif survivait jusqu'à la minute suivante | Contrôle immédiat à chaque clôture |
| Spread élargi ou cotation figée pendant l'attente d'une entrée : l'ordre restait armé | Tout contrôle obligatoire perdu annule l'intention |
| Capacité quotidienne calculée avec un double comptage du latent | Pire cas compté depuis le prix actuel |
| Un trou dans un historique importé bloquait les entrées jusqu'à la fin du jeu, et une minute incomplète faussait la moyenne du RVOL | Blocage limité à la séance, minute écartée des références |
| Compte rendu du FOMC pris pour une décision de taux | Trois annonces distinctes : décision, conférence, compte rendu |
| « Seuils par actif ou communs » comparait aussi des coûts différents | Coûts et séances identiques dans les deux variantes |
| Annonce connue à la date seulement : ignorée par la simulation continue | Actif suspendu ce jour-là, jusqu'à vérification |
| Messages d'import techniques en anglais | Messages français avec le champ, la valeur et le format attendu |

## Exports de plateformes

- Les formats de NinjaTrader et de Sierra Chart sont lus d'après leur description publique et vérifiés sur des fichiers **fabriqués** par le générateur fictif. Aucun export réel n'a encore été essayé.
- Formats non essayés sur un vrai fichier non plus : transactions normalisées avec `ts_event` et sens A ou B, export texte de Sierra Chart, bougies sans colonne de contrat.

## Version navigateur

- Premier démarrage d'une vingtaine de secondes, réouverture en moins de dix, environ 200 Mo de mémoire. Une étude du Laboratoire y prend trois à cinq fois plus de temps que sur la version installée.
- Réglages, journal et imports restent dans le stockage de ce navigateur. Une fenêtre privée, ou l'effacement des données du site, les perd.
- Aucun appel vers un autre site : les séries publiques sont celles livrées avec la page, à la date affichée.
- Les nombres sont identiques à ceux de la version installée, à un milliardième près pour le gamma des options : l'arrondi de `exp` et `log` dépend du processeur.

## Hypothèses à garder en tête

- L'épuisement du Footprint, les horizons modifiés et la liste personnelle d'annonces sont des outils de lecture et d'étude. Leur apport n'est pas démontré.
- En filtre strict, une annonce du calendrier public suspend les entrées du mode simulé jusqu'à la saisie du chiffre ou une levée manuelle : aucune source gratuite ne garantit une réception immédiate.
- La file d'attente d'un ordre limité n'est pas connue sans profondeur de carnet. L'exécution passive est une estimation prudente.
- Les jours fériés et fermetures anticipées des données importées sont calculés à partir des règles américaines habituelles. Vérifiez-les pour vos dates, ou fournissez un calendrier.
- L'heure d'une publication reçue par flux dépend de la fréquence d'interrogation. Elle ne vaut pas l'heure exacte de diffusion.
- Un modèle validé un jour peut cesser de l'être. Il expire après 30 séances.
