# Méthodes de calcul

Toutes les formules du moteur, leurs conventions et leurs limites. Les noms entre `accents graves` sont des paramètres décrits dans [PARAMETRES.md](PARAMETRES.md). Un résultat impossible à calculer vaut **N/D**, jamais zéro.

## Temps et données

- Heures stockées en microsecondes UTC, affichées à New York et à Paris avec les fuseaux IANA. Prix en ticks entiers, argent en cents entiers.
- Une barre couvre [début, fin[. Une transaction horodatée exactement à la fin appartient à la barre suivante.
- Une minute est close 100 ms après sa fin, pour laisser arriver les messages horodatés avant elle. Une transaction plus tardive est comptée comme anomalie. Elle ne modifie aucune décision passée.
- À heure de réception égale, l'ordre est : cotation, transaction, commande de flux, bougie importée. À égalité parfaite : l'actif, l'heure de l'événement, puis le numéro de séquence.
- **Gros fichiers.** Au-delà de 8 Mo, les transactions et cotations sont contrôlées par blocs. Une ligne qui sort de l'ordinaire repasse par le contrôle unitaire : mêmes données, même rapport.
- **Cotations jointes.** Quand un fichier note le bid et l'ask de chaque transaction, ils servent de cotations : une à chaque changement, sinon une par quart de seconde. Taille inconnue : un contrat est supposé disponible, donc un ordre de quatre contrats s'exécute en plusieurs fois.
- **Sens déduit.** Achat si le prix atteint l'ask, vente s'il atteint le bid, inconnu entre les deux. Étiqueté « estimé » tant que vous n'avez pas confirmé qu'il vient de la source.
- Un seul moteur traite démo, replay, backtest et simulation continue. Il ne reçoit que des événements déjà arrivés.
- **Trou.** Un numéro de séquence absent bloque les nouvelles entrées. Le blocage cesse quand tous les messages manquants sont arrivés, après une resynchronisation, ou à la séance suivante. Une minute dont il manque une partie garde ses mesures passées, mais son RVOL vaut N/D, et le RVOL cumulé vaut N/D jusqu'à la fin de la séance.
- **Silence.** Un actif sans message depuis 5 s est « calme » si un autre reçoit encore, sinon c'est la source qui est muette. Les deux bloquent les entrées, avec un motif différent.

**Niveaux de qualité**

| Niveau | Contenu | Conséquence |
|---|---|---|
| A | transactions signées par la source et cotations | six indicateurs exacts, stratégie stricte |
| B | transactions sans agresseur et cotations antérieures | côté estimé : achat à l'ask ou au-dessus, vente au bid ou en dessous, sinon inconnu. Étiqueté « estimé », refusé par le mode strict |
| C | bougies OHLCV | VWAP approché, ATR et RVOL. Ni CVD, ni Footprint, ni stratégie stricte |

Le volume inconnu entre dans le volume total et le VWAP, jamais dans le delta. Dans un même jeu, la couverture mesurée peut réduire un niveau A à des mesures partielles.

## Les six indicateurs

**VWAP.** `VWAP = Σ(p·q) / Σq`. Variance de population pondérée, calculée en nombres entiers exacts : `(W·Σp²q − (Σpq)²) / W²`. Bandes à ±1, 2 et 3 sigma. En bougies, source HLC3 avec avertissement. Pente `S = (VWAP5[t] − VWAP5[t−3]) / ATR5[t]`, sur trois intervalles de 5 minutes de la même séance. Le VWAP hebdomadaire repart le lundi (semaine ISO des jours de marché). Un ancrage « pivot » n'existe qu'après sa confirmation par deux barres.

**Volume Profile.** Rangées de k ticks, origine fixe à zéro. POC : rangée de volume maximal ; à égalité, centre le plus proche du VWAP du profil, puis la plus basse. Zone de valeur : on part du POC et on ajoute la rangée voisine la plus volumineuse, les deux à égalité, jusqu'à 70 % du volume. Rangées vides incluses. VAL est le premier tick inclus, VAH le dernier. Les niveaux de la veille sont figés toute la séance.
*Écarts avec d'autres plateformes :* elles peuvent aligner les rangées sur le plus bas du jour, comparer deux rangées à la fois, départager les égalités autrement ou inclure la séance de nuit. Quelques ticks de différence sont normaux.

**CVD.** Delta = achats agressifs − ventes agressives. `D = delta / volume classé`. D3 agrège les trois dernières minutes closes et exige 90 % de couverture sur chacune. Divergences : pivots confirmés par deux barres de chaque côté, 30 barres au plus d'écart, datées de la confirmation du second. Elles restent une annotation.

**Footprint.** Ventes au bid à gauche, achats à l'ask à droite. Déséquilibre acheteur : achats au prix p divisés par ventes à la rangée juste en dessous ≥ 3. Vendeur : l'inverse avec la rangée au-dessus. Dénominateurs nuls et bords de grille ignorés. Empilement : trois rangées de suite. Absorption possible : delta relatif opposé d'au moins 0,25, volume classé au-dessus du 80e percentile des 30 barres précédentes, clôture dans le tiers opposé, près d'un niveau connu. Confirmée seulement par la clôture suivante.
*Épuisement possible :* à la rangée la plus haute d'une barre close, achats agressifs inférieurs ou égaux à 25 % (`exhaust_pct`) de la moyenne des trois rangées juste en dessous, et clôture sous cette rangée. Symétrique au creux avec les ventes. Cette lecture est une information : elle n'entre ni dans le score, ni dans les règles d'entrée.

**RVOL.** Volume du créneau divisé par la moyenne du même créneau sur 20 séances antérieures du même contrat, 10 au minimum. Séances écourtées exclues. La version cumulée compare les cumuls au même instant. Un créneau incomplet sort de la moyenne, et la séance sort des cumuls à partir de lui.

**ATR.** `TR = max(haut − bas, |haut − clôture préc.|, |bas − clôture préc.|)`. Départ par la moyenne des 14 premiers TR, puis lissage de Wilder. Le lissage continue d'une séance à l'autre sur le même contrat : l'écart d'ouverture compte dans le premier TR. Une minute sans transaction et une barre tronquée en fin de séance n'entrent pas dans l'ATR. Après un changement d'échéance, l'historique propre au nouveau contrat est utilisé ; sinon l'actif attend le préchauffage.
*Écarts avec d'autres plateformes :* beaucoup utilisent une moyenne simple, ou les heures de nuit.

**Double calcul.** `tests/test_92_double_calcul.py` recalcule ces indicateurs et les scores depuis les transactions brutes, par une écriture séparée qui n'emploie aucune fonction du moteur. Les deux résultats sont identiques sur trois actifs, deux horizons et sept heures.

## Scores techniques sur 100

`V = 0,5·clip((p0 − VWAP)/ATR) + 0,5·clip(S/seuil)`. P vaut ±1 après deux clôtures hors de la zone de valeur figée, sinon il mesure la distance au POC. `Flux = (C + F)/2` réunit CVD et Footprint, qui partagent les mêmes transactions. Chaque composante reste entre −1 et +1.

- `DIRECTION = w1·V + w2·P + w3·Flux`, poids 0,30 / 0,20 / 0,50 à 5 min et 0,45 / 0,30 / 0,25 à 30 min.
- `IMPULSION = clip(DIRECTION × (0,75 + 0,25 × ACTIVITÉ))`.
- `R` : moyenne de quatre critères de range (pente plate, prix dans la zone, flux faible, activité et volatilité ordinaires).
- `B = (2·I, −2·I, 3·(R − 0,5) − |I|)`, puis exponentielle normalisée. Un point est réservé à chaque scénario, les 97 autres sont répartis au plus fort reste.

**Durée projetée.** Les profils de lecture restent court (ATR 5 min, Footprint sur 3 minutes) et long (ATR 15 min, Footprint sur 15 minutes). La période à prévoir se règle à part : 5 et 30 minutes au départ (`horizon_scalp`, `horizon_day`). Elle fixe l'heure de fin, le résultat observé et la cadence des exemples statistiques. Les scores au clic n'en dépendent pas.

« Indécis » : moins de 0,10 d'écart entre les deux premières parts. « Contradictoire » : V et Flux opposés, 0,50 chacun au moins. **Ces points sont des appuis relatifs, pas des chances.**

## Probabilités estimées

Régression logistique multinomiale à trois classes (hausse, baisse, range), écrite avec NumPy, sans service externe.

1. Un exemple par fenêtre non chevauchante, avec ou sans trade.
2. Journées séparées dans l'ordre : 60 % développement, 20 % validation, 20 % test. Les fenêtres à cheval sur une frontière sont retirées.
3. Standardisation et régularisation (0,1, 1, 10 ou 100) apprises sur le développement seul, température ajustée sur la validation.
4. Publication seulement si le test final compte 60 séances, 300 observations, 30 cas par classe, un Brier et une perte logarithmique meilleurs que la fréquence de base, et une erreur de calibration de 0,08 au plus par classe.
5. **Critère ajouté pendant le développement** : le gain doit rester positif à 95 % quand on rééchantillonne les journées. Sans lui, un modèle sans information passait parfois par chance.

Les seuils du point 4 se règlent dans l'atelier (`model_min_sessions`, `model_min_obs`, `model_min_class`, `model_max_ece`, `model_min_bin`), **avant** d'examiner un test final. Ils sont copiés dans la fiche du modèle, et toute modification invalide les modèles existants.

Un modèle est refusé si les données sont fictives, estimées ou sans droits confirmés, si les réglages ont changé, si la date est antérieure à sa validation, après 30 séances, ou si les entrées dérivent. Coefficients, moyennes, écarts-types, température et version de NumPy sont conservés avec chaque modèle.

## Gamma Exposure

`Brut = |gamma| × positions ouvertes × multiplicateur × F² × 0,01`, en USD de couverture pour 1 % du sous-jacent. Le net remplace les positions ouvertes par la position nette signée des teneurs de marché. Sans cette donnée : net, régime et Gamma Flip valent N/D. Le signe n'est jamais déduit du type call ou put.

Gamma par Black-76 pour les options européennes sur futures : delta par rapport au future, taux constant importé, volatilité de chaque série, temps restant en années de 365 jours à l'heure exacte d'échéance. Option américaine : gamma de la source si son unité est « par point », sinon exclue. Gamma Flip : gamma net recalculé sur ±5 % du prix, volatilité et temps constants, racines affinées au tick.

Le bac à sable applique une hypothèse manuelle à une copie de la chaîne. Rien d'autre ne lit son résultat.

## Stratégies

**A, retour sur le VWAP (active).** Pente et clôtures 5 et 15 min du bon côté ; niveau de la veille à moins de 0,50 ATR 5 min du VWAP (borne exclue) ; retour dans la zone `V ± T`, avec `T = max(2 ticks, 0,15 × ATR5)` ; confirmation en trois minutes au plus : clôture, sens de la barre, D3, RVOL et Footprint. Ordre stop un tick au-delà de la barre, valable deux minutes. Pendant cette attente, tout contrôle obligatoire perdu (spread, cotation, flux, annonce, limite) annule l'ordre, qui ne revient jamais.

**B, cassure et nouveau test (désactivée).** Plage des 15 premières minutes, clôture 5 min au-delà avec RVOL ≥ 1,50, retour sur le niveau dans les cinq minutes, puis mêmes confirmations que A. Un essai par niveau et par séance.

**Variante intrabougie (désactivée).** Mêmes règles que A, évaluées à chaque transaction. Réservée aux données signées transaction par transaction et comptée à part.

Stop initial : extrême de la séquence plus marge, 0,50 ATR 1 min au moins, refus au-delà de 1,50 ATR 5 min. Refus si un niveau connu se trouve à moins de 1 R.

## Sorties

| Gestion | Objectifs | Suivi |
|---|---|---|
| Scalping | tout à +1 R | 8 minutes au plus ; sortie si clôture opposée au VWAP avec D3 contraire |
| Day trading | tout à +3 R | stop suiveur dès +1,5 R, à 1,5 ATR 5 min du sommet, relevé à chaque clôture 5 min |
| Hybride | 50 % à +1 R, 25 % à +2 R, reste à +5 R | continuation exigée après le premier objectif |

R est la distance entre prix moyen et stop initial. Le R net divise le résultat net par le risque initial budgété, frais et glissement compris. Ces deux dénominateurs ne changent jamais ensuite. Le stop ne recule jamais.

## Risque

`Risque par contrat = (distance + glissements) × valeur du tick + frais aller-retour`. `Quantité = min(budget ÷ risque unitaire, plafond, marge)`, arrondie vers le bas. Le budget est le plus petit de trois montants : par trade, risque global restant, perte journalière restante, réservations déduites. La perte journalière restante suppose que tous les stops sont touchés depuis le prix actuel : le latent n'est compté qu'une fois. MES et MNQ partagent un seul emplacement. Journée de risque de minuit à minuit, heure de New York. La limite est contrôlée à chaque prix et à chaque clôture de trade. L'étude isolée des sorties l'ignore, pour garder les mêmes entrées dans les trois styles.

Deux signaux simultanés : le coût aller-retour le plus faible par rapport au risque l'emporte, puis l'ordre MES, MNQ, MGC.

## Exécution simulée

- Achat agressif : meilleur ask après 150 ms, plus le glissement. Vente : meilleur bid. Le spread n'est pas compté deux fois.
- Stop déclenché par une transaction, exécuté sur la cotation disponible après le délai. Un écart de prix dégrade l'exécution.
- Limite passive : une transaction doit **dépasser** le prix, et la quantité est limitée à cette transaction. La file d'attente réelle n'est pas connue : c'est une estimation prudente.
- Sans cotation de moins de 2 secondes : aucune exécution, « Sortie en attente de prix fiable ».
- États d'un ordre : soumis, accepté, déclenché, partiel, exécuté, annulé, expiré, rejeté.
- Variante OHLCV : exécution possible dès la barre suivante. Stop et objectif dans la même barre : scénario défavorable retenu, trade marqué ambigu. Un stop touché dans la barre même de l'entrée est aussi ambigu. Peu représentatif du scalping.

Chaque exécution porte un identifiant unique, `ordre:Fn`, rattaché à son ordre, à son signal et à son trade. Les transactions du marché, les ordres du bot et ses exécutions s'affichent dans trois vues séparées.

Frais de 1 USD par côté et marge de 3 000 USD par contrat sont des hypothèses fictives, pas des tarifs. Tant que vous n'avez pas déclaré vos propres valeurs (`costs_confirmed`), un test sur données importées porte la mention « Coûts supposés ».

## Changement d'échéance

À plat, en début de séance. L'échéance la plus échangée sur la séance précédente est choisie après deux séances de domination. Un contrat est exclu cinq jours de marché avant sa première date limite, même sans domination. Aucun retour en arrière, aucune série ajustée. Sans échéance admissible, l'actif est bloqué. L'onglet **Imports** liste chaque échéance du jeu avec ses jours de marché restants et le motif de la décision.

## Annonces macroéconomiques

Le consensus retenu est le dernier reçu avant la publication et avant la réception du chiffre. `Surprise = première valeur − consensus`, figée. Une révision ne la change pas. Standardisation facultative sur 12 à 24 surprises antérieures.

Suspension : CPI, Core PCE et emploi de T−10 à 10 minutes après réception ; FOMC de T−15 à 20 minutes après réception, ou 15 minutes après la fin confirmée de la conférence ; autres annonces élevées de T−5 à T+5. Un retard, un programme incertain ou une fin de conférence inconnue maintient la suspension. Décision, conférence de presse et compte rendu du FOMC sont trois annonces distinctes.

Précision de l'horaire : « approximatif » ajoute une marge de 15 minutes de chaque côté (`macro_approx`) ; « jour » suspend toute la journée, jusqu'à la réception ou une levée manuelle motivée. Si l'heure officielle de publication manque, le consensus retenu est celui d'avant l'horaire prévu, et l'incertitude est affichée.

Liste personnelle : `macro_add` fait d'une annonce secondaire une annonce élevée, `macro_skip` retire une annonce du filtre, globalement ou pour un seul actif. Les marges avant et après se règlent aussi par actif. Le calendrier affiche la suspension propre à MES, MNQ et MGC.

Étude de l'apport du filtre : sans filtre, calendrier seul, strict, clôture préventive, réception retardée de 3 minutes (l'heure officielle ne bouge pas) et publication retardée de 2 minutes (les deux glissent). Aucun chiffre n'est connu du bot avant sa réception.

Séries économiques : un indice peut s'afficher en variation mensuelle ou annuelle, en %. Un taux, comme le chômage, varie en **points**. Une série trimestrielle n'a pas de variation mensuelle : elle reste à son niveau. Un trimestre est daté de son premier mois. Deux bases d'indice différentes ne sont jamais raccordées.

Fourchette cible des Fed Funds : publiée chaque jour ouvré par la Fed de New York avec le taux effectif de la veille. Les quinze derniers jours sont relus à chaque synchronisation, pour recevoir une éventuelle correction. Une fourchette incohérente fait refuser toute la réponse.

Ventes au détail : estimation avancée du Census, révisée les mois suivants ; chaque version reçue est gardée avec sa date. La variation mensuelle est calculée depuis les niveaux, et doit retrouver à l'arrondi près celle que le Census publie dans le même fichier. Sinon, rien n'est importé.

Résumé du matin : il lit le calendrier public, les dernières valeurs, les révisions des 35 derniers jours et les messages officiels des trois derniers jours. Ce qui n'a pas été reçu est nommé, jamais supposé.

Réaction : référence au dernier milieu bid/ask valide avant l'heure officielle. Deuxième lecture depuis la réception locale, seule utilisable par un bot. À 1 seconde, N/D si les données n'ont pas cette résolution.
