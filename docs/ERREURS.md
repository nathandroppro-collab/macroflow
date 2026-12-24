# Guide des erreurs

## Installation et démarrage

| Message ou symptôme | Cause | Que faire |
|---|---|---|
| « Python 3.12 est introuvable » | Python absent, trop ancien, ou hors du PATH | Installez Python 3.12 ou plus récent depuis python.org, rouvrez le terminal, relancez |
| Une page du Microsoft Store s'ouvre | Windows redirige `python` vers son magasin | Installez Python depuis python.org ; le lanceur `py` sera alors trouvé en premier |
| « L'installation des dépendances a échoué » | Connexion coupée ou pare-feu d'entreprise | Vérifiez l'accès à pypi.org et relancez : l'installation reprend de zéro |
| `No matching distribution found for pyarrow` | Python ARM64 ou 32 bits | Installez la version Windows 64-bit (x64) de Python, supprimez `.venv`, relancez |
| « l'exécution de scripts est désactivée sur ce système » | Stratégie PowerShell de votre poste | Ne la modifiez pas. Utilisez `MACROFLOW.cmd` ou les commandes manuelles |
| « Le port 8230 est occupé par un autre programme » | Port déjà pris | Rien à faire : MACROFLOW prend le port suivant et l'affiche |
| « MACROFLOW tourne déjà » | Une instance utilise ce dossier de données | Utilisez l'adresse affichée, ou `MACROFLOW.cmd --stop` |
| Page blanche | Dossier `web/dist` absent | Reprenez l'archive complète, ou reconstruisez l'interface (voir README) |
| « Profil du dossier config/ ignoré » | Fichier JSON de `config/` modifié avec une erreur | Corrigez la valeur citée. En attendant, les valeurs initiales sont utilisées |

## Dans l'application

| Message ou symptôme | Cause | Que faire |
|---|---|---|
| « Serveur local injoignable » | Fenêtre du serveur fermée | Relancez `MACROFLOW.cmd`. La page se reconnecte et retrouve votre état |
| « Préparation » pendant quelques secondes | Premier démarrage, calcul des séances de référence | Attendez : le résultat est ensuite gardé en cache |
| Bot « BLOQUÉ » | Une condition obligatoire manque | Lisez la colonne « Pourquoi le bot attend-il ? » : valeur, seuil et action |
| « Trop de volume sans agresseur connu » | Moins de 90 % du volume est classé achat ou vente | Normal en mode strict. Importez des transactions signées |
| « Préchauffage (ATR, RVOL) » non rempli | Moins de 10 séances antérieures du même contrat | Ajoutez des séances au jeu |
| Scores « N/D » | Une entrée requise manque | La fiche cite l'information manquante. Aucune valeur n'est inventée |
| « Actualisation impossible » | Flux coupé ou donnée périmée | L'ancien résultat reste affiché avec sa date |
| « Mode indisponible » pour les probabilités | Aucun modèle validé, ou données fictives | Attendu avec la démo. Les scores techniques restent utilisables |
| « Aucune chaîne d'options pour cet actif » | GEX demandé sans données | Chargez l'exemple fictif ou importez une chaîne |
| « Arrêt d'urgence actif » | Commande utilisée ou incohérence détectée | Ouvrez **Ordres et journal**, vérifiez les positions, puis réconciliez pour réarmer |
| « Sortie en attente de prix fiable » | Aucune cotation fraîche | La position reste visible et protégée. La sortie part à la prochaine cotation |
| Étude « interrompu » | MACROFLOW a été fermé pendant le calcul | Relancez l'étude. Un test final déjà ouvert reprend tout seul, avec le même réglage |
| « Coûts supposés » sur une étude | Frais et marge encore fictifs | Saisissez les vôtres dans l'atelier, famille **Exécution**, puis passez « Frais et marge vérifiés » à Oui |
| « Trou de … message(s) » | Des numéros de séquence manquent | Les entrées reprennent quand les messages arrivent, après une resynchronisation, ou à la séance suivante |
| « RVOL cumulé : séance incomplète » | Une minute de la séance a perdu des messages | Normal : un cumul incomplet ne se compare à rien. L'horizon court reste lisible |
| « Actif calme » | Cet actif ne reçoit rien, les autres si | Attendez son prochain message |
| « blocage apparu » sur une intention annulée | Un contrôle obligatoire a été perdu pendant l'attente de l'ordre | Rien : l'ordre est annulé par prudence et ne revient pas |
| « Aucune séance dans cette période » | Dates hors des séances disponibles | La plage disponible est affichée sous les dates |
| « Position non soldée : test incomplet » | Le fichier s'arrête avant la sortie | Ajoutez la fin de séance au jeu |

## Imports

| Message | Cause | Que faire |
|---|---|---|
| « Colonnes à associer » | Un champ obligatoire n'est relié à aucune colonne | Choisissez la colonne dans la liste, ou partez du modèle CSV |
| « Fuseau à vérifier » | Des transactions tombent pendant la pause de 17 h à 18 h, New York, ou aucune ouverture n'est trouvée à 9 h 30 | Rien n'est enregistré. Choisissez le fuseau proposé, ou gardez le vôtre si vous en êtes sûr |
| « Le nom du fichier ne donne pas le contrat » | Export renommé | Saisissez le contrat, par exemple `MESH26` ou `MES 03-26` |
| « Version de fichier .scid inconnue » | Fichier Sierra Chart d'une autre version, ou abîmé | Exportez-le en texte depuis Sierra Chart, puis importez le texte |
| « date … illisible » | Format ou fuseau non reconnu | Utilisez `2026-03-17T14:30:00Z`, ou indiquez le fuseau des heures sans décalage |
| « hors incrément de 0.25 » | Prix non multiple du tick | Vérifiez l'actif, la colonne et le séparateur décimal |
| « instrument … non pris en charge » | Symbole autre que MES, MNQ ou MGC | ES, NQ, GC et XAU/USD ne sont pas acceptés comme substituts |
| « agresseur … inconnu » | Code propre au fournisseur, par exemple A ou B | Vérifiez son sens dans la documentation du fournisseur, puis traduisez-le en BUY, SELL ou UNKNOWN |
| « Fichier expiré » | Aperçu trop ancien | Sélectionnez de nouveau le fichier |
| « fichier ZIP non reconnu » | Ce n'est pas un fichier XML des pages H.15, G.17 ou H.10 | Reprenez le lien « XML » de la page de la Réserve fédérale, sans décompresser le fichier |
| « périodes du tableau non reconnues » | Tableau du BEA dont l'en-tête des mois ou des trimestres a changé | Rien n'est importé plutôt que mal daté. Utilisez le fichier complet du BEA |
| « fichier annuel du BEA » | Fichier `NipaDataA.txt` | Prenez le fichier mensuel (PCE) ou trimestriel (PIB) |
| « Numérotation continue déclarée, mais aucun numéro… » | La case est cochée sans colonne `sequence` | Associez la colonne, ou décochez la case |
| « … sauts de numérotation : cette source ne numérote sans doute pas… » | Numéros partagés entre plusieurs contrats ou canaux | Importez sans cette déclaration |
| « precision … inconnue » | Colonne `precision` d'un calendrier | Écrivez `minute`, `approximatif` ou `jour` |
| « Jeu de bougies seules » | Niveau C | La stratégie stricte est désactivée. Choisissez la variante OHLCV du laboratoire |

## Sources macroéconomiques

| Message | Cause | Que faire |
|---|---|---|
| « Quota quotidien du BLS atteint » | Limite gratuite de votre adresse Internet | Attendez la date de prochain essai. Les données en cache restent affichées, marquées « ancien » |
| « Quota local de … requêtes atteint » | MACROFLOW s'arrête avant la limite de la source | Même réponse. Aucune bascule payante n'existe |
| « Le site du BLS refuse les programmes sans contact identifiable » | Règle du BLS contre les robots anonymes | Importez le calendrier ICS à la main, ou saisissez un contact facultatif dans **Sources et latence** |
| « l'accès gratuit sans clé n'est plus accordé. Source arrêtée » | La source a répondu 401, 402, 403 ou 451. Un proxy d'entreprise peut aussi causer un 403 | Vérifiez la page de la source, puis **Réactiver**, ou passez par un import |
| « Source en option : activez-la d'abord » | BCE, Banque d'Angleterre et Banque du Japon sont éteintes au départ | Cochez **Activer** dans **Sources et latence** |
| « heure de publication inconnue » | Seule la date de l'annonce est connue | Vérifiez l'heure sur le site officiel, puis **Lever après vérification**, ou attendez la réception |
| « fourchette incohérente », « variations incohérentes » ou « structure du fichier modifiée » | Réponse de la Fed de New York ou du Census contradictoire, ou format changé | Rien n'est enregistré. Réessayez plus tard. Si cela dure, importez la série en CSV |
| Source « HORS LIGNE » | Réseau coupé ou site indisponible | Le reste de l'application continue. L'attente entre deux essais s'allonge |

## Signaler un problème

Joignez la version (`GET /health`), le texte exact du message et l'export JSON du journal. Le serveur écrit ses erreurs dans sa fenêtre. Aucune donnée n'est envoyée automatiquement.
