# Utiliser MACROFLOW à 0 €

## Coûts vérifiés

| Poste | Au départ | Par mois | À l'usage |
|---|---|---|---|
| Logiciel MACROFLOW | 0 € | 0 € | 0 € |
| Python et dépendances (licences libres) | 0 € | 0 € | 0 € |
| Données fictives, scénarios, exemples | 0 € | 0 € | 0 € |
| Import de vos propres fichiers | 0 € | 0 € | 0 € |
| Sources macro publiques (BLS, Census, Fed, Fed de New York, Trésor US, BCE, Banque d'Angleterre, Banque du Japon) | 0 € | 0 € | 0 € |
| Hébergement : votre PC | 0 € | 0 € | 0 € |
| Intelligence artificielle : aucune, textes produits par des règles locales | 0 € | 0 € | 0 € |

Aucun compte, aucune clé, aucune carte bancaire, aucun essai. Le test 27 échoue si un service payant, une clé obligatoire ou un domaine non prévu apparaît dans le code. Restent à votre charge : le PC, l'électricité et votre accès Internet habituel.

Les 50 000 USD de capital, les frais et la marge affichés sont des hypothèses de calcul, pas une somme à verser.

## Hors ligne

Internet sert une seule fois, pour installer les dépendances. Ensuite tout fonctionne sans réseau : démo, analyse, GEX fictif, bot, replay, laboratoire, imports et exports. Polices et graphiques sont dans le projet.

## Importer vos données

Onglet **Imports** : CSV, Parquet, exports de NinjaTrader (`.txt`) et de Sierra Chart (`.scid`), jusqu'à 8 Go. Le fichier ne quitte pas votre PC.

| Votre fichier contient | Ce qui fonctionne |
|---|---|
| Transactions signées et cotations | Tout : six indicateurs, stratégie stricte, replay |
| Transactions sans sens, et cotations | Côtés estimés, étiquetés. Stratégie stricte refusée, expérience séparée possible |
| Bougies 1 minute | VWAP approché, ATR, RVOL, variante OHLCV du laboratoire |

Il faut aussi au moins 10 séances antérieures pour le RVOL, et le droit d'utiliser ces données. **MACROFLOW ne fournit pas d'historique réel MES, MNQ ou MGC** : il n'a trouvé aucune source gratuite, officielle et autorisée à vous proposer.

## Actualiser la macro gratuitement

Onglet **Conjoncture**, bouton **Synchroniser les sources gratuites**. Rien n'est téléchargé avant ce clic, sauf si vous activez le rafraîchissement automatique.

| Source | Données | Rythme |
|---|---|---|
| BLS, API publique v1 | CPI et Core CPI (corrigés ou non), PPI, emploi non agricole, chômage, salaire horaire, JOLTS | mensuel |
| Census | ventes au détail : total, hors automobile, hors automobile et carburants | mensuel |
| Réserve fédérale, RSS | communiqués de politique monétaire, discours | à la publication |
| Fed de New York, API publique | fourchette cible des Fed Funds et taux effectif, sur six ans | chaque jour ouvré, pour la veille |
| Trésor américain, XML | taux 2, 10 et 30 ans, taux réel 10 ans, écart 10 − 2 ans, compensation d'inflation approchée | quotidien |
| En option : BCE | taux de la facilité de dépôt, communiqués et discours | quotidien, à la publication |
| En option : Banque d'Angleterre, Banque du Japon | actualités, comptes rendus, discours | à la publication |

Les options sont éteintes au départ. Cochez **Activer** dans **Sources et latence** : une source éteinte n'est jamais contactée.

Les neuf séries du BLS tiennent en **une seule requête**, sur sept ans, pour 25 requêtes gratuites par jour. Les taux du Trésor remontent aussi à six ans : la vue « 5 ans » est complète dès la première synchronisation.

Chaque source a un quota local plus strict que sa limite publiée et un cache daté. Quota atteint : les appels cessent, la date du prochain essai s'affiche, les données en cache restent visibles et marquées « ancien ».

**Calendrier et flux RSS du BLS.** Son site refuse les programmes qui n'indiquent aucun contact. Deux solutions gratuites : télécharger le fichier ICS avec votre navigateur puis l'importer, ou saisir un contact facultatif dans **Sources et latence**. Ce contact reste sur votre PC et n'est envoyé qu'au BLS. Son API de données (CPI, emploi, PPI) n'est pas concernée.

À importer vous-même, gratuitement : production industrielle, dollar et taux d'escompte depuis les fichiers XML de la Réserve fédérale, PCE et PIB depuis les fichiers complets du BEA (rubrique « Flat Files », données mensuelles puis trimestrielles) ou ses tableaux en CSV, calendriers ICS ou CSV. Pour les demandes d'allocations chômage, enregistrez avec votre navigateur le CSV de la série ICSA sur FRED, puis importez-le : le site du ministère du Travail refuse les programmes, et FRED interdit les robots. MACROFLOW respecte ces deux règles. Le détail est dans [SOURCES.md](SOURCES.md).

## Ce que les données gratuites ne permettent pas

- **Le marché en direct.** Aucun flux gratuit et autorisé de transactions CME ou COMEX. MACROFLOW ne montre jamais une donnée différée comme du temps réel.
- **Les cotations différées du CME.** À consulter sur leur site. Elles ne sont ni extraites, ni utilisées pour le scalping.
- **Le consensus des analystes.** Pas de source gratuite vérifiée. Vous pouvez saisir votre propre estimation : elle porte l'étiquette « estimation personnelle » et reste séparée d'un consensus.
- **La seconde exacte d'une publication.** Un flux RSS ou une API interrogée ne garantit pas une diffusion immédiate. L'heure de réception affichée est celle de votre PC.
- **ISM et PMI.** Données sous licence.
- **Les positions des teneurs de marché.** Sans elles, le GEX net et le Gamma Flip valent N/D. Le bac à sable permet d'essayer une hypothèse, à part.
- **Des probabilités de marché.** Il faut des centaines de séances réelles, signées et autorisées. Sans elles, MACROFLOW affiche des scores sur 100, jamais de pourcentage de réussite.
