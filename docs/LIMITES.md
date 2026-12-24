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
| Trésor US, courbes nominale et réelle | reçues et décodées |
| Réserve fédérale, politique monétaire et discours | reçus et décodés |
| BLS, API v1 | le 23/12, une série reçue et décodée sur neuf, puis **refus pour quota** ; nouveau refus le 24/12. L'adresse Internet de l'environnement est partagée et sa limite quotidienne déjà consommée |
| BLS, flux RSS et calendrier ICS | **refusés** le 24/12/2026 (HTTP 403) : le site du BLS bloque les programmes qui n'indiquent aucun contact. MACROFLOW n'en transmet aucun par défaut et n'essaie pas de contourner ce refus. Décodeurs testés sur des exemples locaux |
| BEA | import testé sur un tableau construit au même format, **pas sur un vrai fichier téléchargé** |

Caractéristiques des contrats : MES, MNQ et MGC (10 onces, 0,10 = 1 USD) retrouvées par recherche dans les pages officielles du CME, conformes au cahier des charges. Le site du CME refuse toute lecture automatique et l'interdit dans ses conditions : MACROFLOW n'en extrait donc rien, et les pages n'ont pas été relues directement.

## Non essayé

- Un PC Windows réel et Windows PowerShell 5.1. L'équivalent essayé est décrit dans [INSTALLATION_WINDOWS.md](INSTALLATION_WINDOWS.md).
- macOS.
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
| Messages d'import techniques en anglais | Messages français avec le champ, la valeur et le format attendu |

## Hypothèses à garder en tête

- La file d'attente d'un ordre limité n'est pas connue sans profondeur de carnet. L'exécution passive est une estimation prudente.
- Les jours fériés et fermetures anticipées des données importées sont calculés à partir des règles américaines habituelles. Vérifiez-les pour vos dates, ou fournissez un calendrier.
- L'heure d'une publication reçue par flux dépend de la fréquence d'interrogation. Elle ne vaut pas l'heure exacte de diffusion.
- Un modèle validé un jour peut cesser de l'être. Il expire après 30 séances.
