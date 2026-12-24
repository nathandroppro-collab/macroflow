# Inventaire des sources gratuites

> Page écrite par `python scripts/generer_docs.py` à partir du code. Ne la modifiez pas à la main.

Aucune source ne demande de compte, de clé ou de moyen de paiement. Aucune n'est contactée sans votre action : bouton « Synchroniser les sources gratuites », « Tester » ou rafraîchissement automatique que vous activez.

Domaines autorisés dans le code, et aucun autre : `api.bls.gov`, `data-api.ecb.europa.eu`, `home.treasury.gov`, `markets.newyorkfed.org`, `www.bankofengland.co.uk`, `www.bls.gov`, `www.boj.or.jp`, `www.census.gov`, `www.ecb.europa.eu`, `www.federalreserve.gov`.

## Sources interrogeables

### BLS · API publique v1

- Adresse : `https://api.bls.gov/publicAPI/v1/timeseries/data/`
- Accès : JSON sans inscription. Coût : 0 €
- Limites : 25 requêtes par jour, 25 séries et 10 ans par requête. Quota appliqué ici : 20 requêtes par jour, 60 minutes au moins entre deux requêtes identiques
- Fréquence officielle : mensuelle, à la publication officielle. Statut affiché : PUBLICATION OFFICIELLE
- Droits : Domaine public américain ; citer le BLS. Calcul, stockage et replay locaux.
- Vérification des conditions : NON RELUE directement. Limites annoncées par le BLS (25 requêtes, 25 séries, 10 ans) retrouvées par recherche le 23/12/2026. Page officielle non relue directement : consultez-la avant un usage régulier.
- Conditions : https://www.bls.gov/developers/api_faqs.htm

### BLS · flux RSS des publications

- Adresse : `https://www.bls.gov/feed/bls_latest.rss`
- Accès : RSS. Coût : 0 €
- Limites : aucune limite chiffrée ; une requête par quart d'heure ici. Quota appliqué ici : 48 requêtes par jour, 15 minutes au moins entre deux requêtes identiques
- Fréquence officielle : à la publication. Statut affiché : PUBLICATION OFFICIELLE
- Droits : Domaine public américain ; citer le BLS.
- Vérification des conditions : NON RELUE directement. Essai réel du 24/12/2026 : le site du BLS a refusé la requête (HTTP 403) et rappelle que les programmes doivent respecter ses règles, dont un moyen de joindre leur propriétaire. Contact facultatif à saisir ci-dessous, ou import du fichier à la main.
- Conditions : https://www.bls.gov/feed/

### BLS · calendrier des publications (ICS)

- Adresse : `https://www.bls.gov/schedule/news_release/bls.ics`
- Accès : ICS. Coût : 0 €
- Limites : une requête par 12 heures ici. Quota appliqué ici : 4 requêtes par jour, 720 minutes au moins entre deux requêtes identiques
- Fréquence officielle : annuelle, avec révisions. Statut affiché : PUBLICATION OFFICIELLE
- Droits : Domaine public américain ; citer le BLS.
- Vérification des conditions : NON RELUE directement. Essai réel du 24/12/2026 : le site du BLS a refusé la requête (HTTP 403) et rappelle que les programmes doivent respecter ses règles, dont un moyen de joindre leur propriétaire. Contact facultatif à saisir ci-dessous, ou import du fichier à la main.
- Conditions : https://www.bls.gov/schedule/news_release/

### Réserve fédérale · politique monétaire

- Adresse : `https://www.federalreserve.gov/feeds/press_monetary.xml`
- Accès : RSS. Coût : 0 €
- Limites : aucune limite chiffrée ; une requête par 5 minutes ici. Quota appliqué ici : 200 requêtes par jour, 5 minutes au moins entre deux requêtes identiques
- Fréquence officielle : à la publication. Statut affiché : PUBLICATION OFFICIELLE
- Droits : Domaine public ; citer le Board of Governors.
- Vérification des conditions : 2026-12-23. Page de la Réserve fédérale relue : contenu du domaine public, citation du Board demandée, logos et sceaux exclus.
- Conditions : https://www.federalreserve.gov/feeds/feeds.htm

### Réserve fédérale · discours

- Adresse : `https://www.federalreserve.gov/feeds/speeches.xml`
- Accès : RSS. Coût : 0 €
- Limites : une requête par quart d'heure ici. Quota appliqué ici : 96 requêtes par jour, 15 minutes au moins entre deux requêtes identiques
- Fréquence officielle : à la publication. Statut affiché : PUBLICATION OFFICIELLE
- Droits : Domaine public ; citer le Board of Governors.
- Vérification des conditions : 2026-12-23. Page de la Réserve fédérale relue : contenu du domaine public, citation du Board demandée, logos et sceaux exclus.
- Conditions : https://www.federalreserve.gov/feeds/feeds.htm

### Trésor US · courbe nominale

- Adresse : `https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value={year}`
- Accès : XML. Coût : 0 €
- Limites : une requête par heure et par année ici. Quota appliqué ici : 40 requêtes par jour, 60 minutes au moins entre deux requêtes identiques
- Fréquence officielle : quotidienne, après la clôture. Statut affiché : QUOTIDIEN
- Droits : Domaine public américain.
- Vérification des conditions : 2026-12-23. Documentation du flux XML du Trésor relue : adresse et paramètres conformes.
- Conditions : https://home.treasury.gov/treasury-daily-interest-rate-xml-feed

### Trésor US · courbe réelle

- Adresse : `https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_real_yield_curve&field_tdr_date_value={year}`
- Accès : XML. Coût : 0 €
- Limites : une requête par heure et par année ici. Quota appliqué ici : 40 requêtes par jour, 60 minutes au moins entre deux requêtes identiques
- Fréquence officielle : quotidienne, après la clôture. Statut affiché : QUOTIDIEN
- Droits : Domaine public américain.
- Vérification des conditions : 2026-12-23. Documentation du flux XML du Trésor relue : adresse et paramètres conformes.
- Conditions : https://home.treasury.gov/treasury-daily-interest-rate-xml-feed

### Fed de New York · fourchette cible et taux effectif

- Adresse : `https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json?startDate={start}&endDate={end}`
- Accès : JSON sans inscription. Coût : 0 €
- Limites : aucune limite chiffrée ; une requête par heure ici. Quota appliqué ici : 24 requêtes par jour, 60 minutes au moins entre deux requêtes identiques
- Fréquence officielle : chaque jour ouvré, pour la veille. Statut affiché : QUOTIDIEN
- Droits : Usage gratuit ; mention de la Fed de New York exigée.
- Vérification des conditions : 2026-12-24. Conditions de la Fed de New York relues : accès automatisé, téléchargement, conservation et usage permis. La mention qu'elle impose est affichée sous la courbe, mot pour mot.
- Conditions : https://www.newyorkfed.org/privacy/termsofuse

### BCE · communiqués, discours, entretiens

- **En option, éteinte par défaut** : à activer dans « Sources et latence ».
- Adresse : `https://www.ecb.europa.eu/rss/press.html`
- Accès : RSS. Coût : 0 €
- Limites : une requête par quart d'heure ici. Quota appliqué ici : 96 requêtes par jour, 15 minutes au moins entre deux requêtes identiques
- Fréquence officielle : à la publication. Statut affiché : PUBLICATION OFFICIELLE
- Droits : Usage libre ; citer la BCE.
- Vérification des conditions : 2026-12-24. Page de la BCE relue : informations du site utilisables librement si elles restent exactes et si la BCE est citée.
- Conditions : https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html

### BCE · taux de la facilité de dépôt

- **En option, éteinte par défaut** : à activer dans « Sources et latence ».
- Adresse : `https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV?startPeriod={start}&format=csvdata&detail=dataonly`
- Accès : CSV sans inscription. Coût : 0 €
- Limites : une requête par heure ici. Quota appliqué ici : 24 requêtes par jour, 60 minutes au moins entre deux requêtes identiques
- Fréquence officielle : quotidienne. Statut affiché : QUOTIDIEN
- Droits : Usage libre ; citer la BCE.
- Vérification des conditions : 2026-12-24. Page de la BCE relue : informations du site utilisables librement si elles restent exactes et si la BCE est citée.
- Conditions : https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html

### Banque d'Angleterre · actualités et comptes rendus

- **En option, éteinte par défaut** : à activer dans « Sources et latence ».
- Adresse : `https://www.bankofengland.co.uk/rss/news`
- Accès : RSS. Coût : 0 €
- Limites : une requête par heure ici, rythme indiqué par le flux. Quota appliqué ici : 24 requêtes par jour, 60 minutes au moins entre deux requêtes identiques
- Fréquence officielle : à la publication. Statut affiché : PUBLICATION OFFICIELLE
- Droits : Usage personnel non commercial ; citer la Banque d'Angleterre.
- Vérification des conditions : 2026-12-24. Page de la Banque d'Angleterre relue : téléchargement et affichage permis pour un usage personnel ou interne, non commercial.
- Conditions : https://www.bankofengland.co.uk/legal

### Banque du Japon · publications, comptes rendus, discours

- **En option, éteinte par défaut** : à activer dans « Sources et latence ».
- Adresse : `https://www.boj.or.jp/en/rss/whatsnew.xml`
- Accès : RSS. Coût : 0 €
- Limites : aucune limite chiffrée ; une requête par heure ici. Quota appliqué ici : 24 requêtes par jour, 60 minutes au moins entre deux requêtes identiques
- Fréquence officielle : à la publication. Statut affiché : PUBLICATION OFFICIELLE
- Droits : Usage non commercial ; citer la Banque du Japon.
- Vérification des conditions : 2026-12-24. Page de la Banque du Japon relue : reproduction permise hors usage commercial, en la citant.
- Conditions : https://www.boj.or.jp/en/about/copyright.htm

### Census · ventes au détail, estimation avancée

- Adresse : `https://www.census.gov/econ_getzippedfile/?programCode=MARTS`
- Accès : CSV zippé, sans inscription. Coût : 0 €
- Limites : aucune limite chiffrée ; deux requêtes par jour ici. Quota appliqué ici : 4 requêtes par jour, 720 minutes au moins entre deux requêtes identiques
- Fréquence officielle : mensuelle, vers le milieu du mois suivant. Statut affiché : PUBLICATION OFFICIELLE
- Droits : Domaine public américain ; citer le Census.
- Vérification des conditions : 2026-12-24. Pages du Census relues : données ouvertes, librement utilisables et réutilisables ; citation demandée. Fichier proposé en téléchargement direct, sans clé.
- Conditions : https://www.census.gov/about/policies/open-gov.html

## Séries récupérées

| Série | Libellé | Thème | Unité publiée | Rythme | Corrigée des variations saisonnières |
|---|---|---|---|---|---|
| `CUSR0000SA0` | CPI, indice global CVS | inflation | indice 1982-84=100 | mensuel | oui |
| `CUSR0000SA0L1E` | CPI sous-jacent, indice CVS | inflation | indice 1982-84=100 | mensuel | oui |
| `CUUR0000SA0` | CPI, indice global non CVS | inflation | indice 1982-84=100 | mensuel | non |
| `CUUR0000SA0L1E` | CPI sous-jacent, indice non CVS | inflation | indice 1982-84=100 | mensuel | non |
| `WPSFD4` | PPI demande finale, indice CVS | inflation | indice nov. 2009=100 | mensuel | oui |
| `CES0000000001` | Emploi non agricole, niveau | emploi | milliers d'emplois | mensuel | oui |
| `LNS14000000` | Taux de chômage | emploi | % | mensuel | oui |
| `CES0500000003` | Salaire horaire moyen | emploi | USD | mensuel | oui |
| `JTS000000000000000JOL` | Offres d'emploi JOLTS | emploi | milliers | mensuel | oui |
| `UST2Y` | Rendement US 2 ans | taux nominaux | % | quotidien | sans objet |
| `UST10Y` | Rendement US 10 ans | taux nominaux | % | quotidien | sans objet |
| `UST30Y` | Rendement US 30 ans | taux nominaux | % | quotidien | sans objet |
| `TIPS10Y` | Rendement réel US 10 ans | taux réels | % | quotidien | sans objet |
| `NYF_TARGET_LOW` | Fourchette cible des Fed Funds, borne basse | Fed | % | quotidien | sans objet |
| `NYF_TARGET_HIGH` | Fourchette cible des Fed Funds, borne haute | Fed | % | quotidien | sans objet |
| `NYF_EFFR` | Taux effectif des Fed Funds | Fed | % | quotidien | sans objet |
| `CEN_RS` | Ventes au détail et restauration CVS | activité | millions USD | mensuel | oui |
| `CEN_RSXA` | Ventes au détail hors automobile CVS | activité | millions USD | mensuel | oui |
| `CEN_RSXAG` | Ventes au détail hors automobile et carburants CVS | activité | millions USD | mensuel | oui |
| `CEN_RSN` | Ventes au détail et restauration, non CVS | activité | millions USD | mensuel | non |
| `ECB_DFR` | BCE, taux de la facilité de dépôt (option) | autres banques centrales | % | quotidien | sans objet |

Mention demandée par la Fed de New York, affichée sous ses courbes : « The Effective Federal Funds Rate and target range data is subject to the Terms of Use posted at newyorkfed.org. The New York Fed is not responsible for publication of the Effective Federal Funds Rate and target range data by MACROFLOW, does not sanction or endorse any particular republication, and has no liability for your use. »

Un indice de niveau n'est jamais présenté comme un taux : les variations mensuelle et annuelle sont calculées à la demande et étiquetées. Grandeurs dérivées : écart 10 ans moins 2 ans en points de base, compensation d'inflation approchée (10 ans nominal moins 10 ans réel, à même date).

## Séries sans accès automatique gratuit

| Série | Solution prévue | Lien |
|---|---|---|
| PCE et Core PCE | Import gratuit : fichier mensuel complet du BEA, ou son tableau 2.8.4 en CSV | https://apps.bea.gov/iTable/?reqid=19&step=4&isuri=1&nipa_table_list=1&categories=flatfiles |
| PIB réel annualisé | Import gratuit : fichier trimestriel complet du BEA, ou son tableau 1.1.1 en CSV | https://apps.bea.gov/iTable/?reqid=19&step=4&isuri=1&nipa_table_list=1&categories=flatfiles |
| Production industrielle | Téléchargez le fichier XML de la page G.17, puis importez-le ici | https://www.federalreserve.gov/releases/g17/ |
| ISM et PMI | Données sous licence : aucun accès gratuit automatisé | — |
| Demandes d'allocations chômage | Le site du ministère du Travail refuse les programmes. Sur FRED, enregistrez le CSV de la série ICSA, puis importez-le ici | https://fred.stlouisfed.org/series/ICSA |
| Projections et dot plot du FOMC | Publiés en PDF et HTML : consultation par le lien | https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm |
| Dollar, indice large de la Fed | Téléchargez le fichier XML de la page H.10, puis importez-le ici | https://www.federalreserve.gov/releases/h10/current/ |
| Taux directeur de la Banque d'Angleterre | Sa base de données refuse les robots : consultation par le lien, ou import CSV | https://www.bankofengland.co.uk/monetary-policy/the-interest-rate-bank-rate |
| Consensus des analystes | Aucune source gratuite vérifiée ; saisie « estimation personnelle » possible | — |

## Fichiers officiels lus par import

La Réserve fédérale met ces fichiers XML zippés à disposition pour un téléchargement manuel, gratuitement et sans compte. MACROFLOW ne les télécharge pas lui-même : vous les récupérez avec votre navigateur (lien « XML » de chaque page), puis vous les importez dans **Conjoncture**. Leur outil « Data Download Program » ferme en 2027 et n'est pas utilisé.

| Série du fichier | Libellé | Unité | Rythme | Page |
|---|---|---|---|---|
| `RIFSPFF_N.B` | Taux effectif des Fed Funds | % | quotidien | https://www.federalreserve.gov/releases/h15/ |
| `RIFSRP_F02_N.B` | Taux d'escompte, crédit primaire | % | quotidien | https://www.federalreserve.gov/releases/h15/ |
| `IP.B50001.S` | Production industrielle, indice total CVS | indice 2022=100 | mensuel | https://www.federalreserve.gov/releases/g17/ |
| `IP.GMF.S` | Production manufacturière, indice CVS | indice 2022=100 | mensuel | https://www.federalreserve.gov/releases/g17/ |
| `CAPUTL.B50001.S` | Taux d'utilisation des capacités CVS | % | mensuel | https://www.federalreserve.gov/releases/g17/ |
| `JRXWTFB_N.B` | Dollar, indice large nominal | indice janv. 2006=100 | quotidien | https://www.federalreserve.gov/releases/h10/ |
| `JRXWTFN_N.B` | Dollar, indice des économies avancées | indice janv. 2006=100 | quotidien | https://www.federalreserve.gov/releases/h10/ |

Le BEA publie ses comptes nationaux complets, gratuitement et sans compte, dans la rubrique « Flat Files » de ses données interactives : https://apps.bea.gov/iTable/?reqid=19&step=4&isuri=1&nipa_table_list=1&categories=flatfiles. Son site interdit la collecte automatique de ces fichiers : téléchargez-les vous-même (données mensuelles pour le PCE, trimestrielles pour le PIB), puis importez-les. Ses tableaux interactifs exportés en CSV sont acceptés aussi.

| Série du BEA | Libellé | Unité | Rythme |
|---|---|---|---|
| `DPCERG` | PCE, indice des prix CVS | indice 2017=100 | mensuel |
| `DPCCRG` | PCE sous-jacent, indice des prix CVS | indice 2017=100 | mensuel |
| `A191RL` | PIB réel, variation trimestrielle annualisée | % en rythme annuel | trimestriel |
| `DPCERL` | Consommation réelle, variation trimestrielle annualisée | % en rythme annuel | trimestriel |
| `DPCERC` | Consommation des ménages, valeur CVS | millions USD, rythme annuel | mensuel |
| `A191RX` | PIB réel, niveau CVS | millions USD chaînés 2017, rythme annuel | trimestriel |

## Pages de consultation manuelle

- Calendrier BLS : https://www.bls.gov/schedule/news_release/
- Calendrier BEA : https://www.bea.gov/news/schedule
- Calendrier et communiqués du FOMC : https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
- Fourchette cible et opérations de la Fed : https://www.federalreserve.gov/monetarypolicy/openmarket.htm
- Cotations différées CME, consultation manuelle : https://www.cmegroup.com/trading/about-all-delayed-quotes.html
- Horaires CME : https://www.cmegroup.com/trading-hours.html

## Données de marché

Aucune interface officielle, durablement gratuite et autorisée de transactions CME ou COMEX en temps réel n'a été identifiée. Aucune n'est donc branchée. Les cotations différées du CME restent une page à consulter soi-même : MACROFLOW n'en extrait rien.

Les trois actifs restent complets avec les données synthétiques, vos fichiers importés et le replay.
