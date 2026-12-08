# Cadrage — Projet 21 : prévision des ventes par magasin et par rayon

Jalon J1. Tous les chiffres de ce document sont produits par du code versionné :
- `analyses/exploration.py` → `reports/exploration.json` ;
- le pipeline `dvc repro` → `reports/baseline.json` et `reports/baseline_par_rayon.csv`.

Données : version `v1-donnees` (tag Git, empreinte DVC `53330c00`).

## 1. Problème métier

Une enseigne de distribution passe ses commandes **chaque semaine**, pour chaque magasin et chaque rayon.

- **Règle actuelle** : commander la moyenne des ventes des 4 dernières semaines.
- **Ce que coûte l'écart** :
  - une prévision **trop basse** provoque des **ruptures** (ventes perdues, clients mécontents) ;
  - une prévision **trop haute** provoque des **invendus**, qui sont perdus sur les rayons périssables et stockés sur les autres.
- **Décision outillée** : la quantité de la commande de la semaine S+1, par magasin × rayon. L'utilisateur est le **chef de rayon** : il voit la prévision à côté de la règle actuelle et garde la décision finale.
- **Livrable attendu en plus du socle** : un **réentraînement hebdomadaire automatisé et démontré**, et le **gain chiffré en dirhams** par rapport à la règle actuelle.

## 2. Données

Source : Kaggle, « Store Sales — Time Series Forecasting » (Corporación Favorita, Équateur). Ce sont des données réelles et publiques, **sans donnée personnelle** : la loi 09-08 ne s'applique pas aux données d'entraînement.

| Fichier | Contenu | Usage |
|---|---|---|
| `train.csv` | 3 000 888 lignes journalières, 54 magasins × 33 rayons, du 2013-01-01 au 2017-08-15 | Cible (`sales`) et promotions (`onpromotion`) |
| `stores.csv` | Ville, région, type (A–E) et groupe de chaque magasin | Jours fériés locaux et régionaux, groupes pour l'équité |
| `holidays_events.csv` | 350 événements (fériés, transferts, ponts, séisme) | Variables de calendrier (J2) |
| `oil.csv` | Prix du pétrole (l'Équateur dépend du pétrole), 43 valeurs manquantes | Variable économique (J2) |
| `transactions.csv` | Tickets par magasin et par jour | Non utilisé pour l'instant (inconnu au moment de la commande) |
| `test.csv`, `sample_submission.csv` | Fichiers du concours Kaggle, sans ventes réelles | Non utilisés |

## 3. Maille, horizon, découpage

- **Maille** : semaine du **lundi au dimanche**, par **magasin × rayon**. Cela donne **259 394 lignes**, **1 729 séries** et **175 semaines**.
- **Horizon** : 1 semaine (la commande de la semaine suivante).
- **Période** : du lundi **2014-04-07** au dimanche **2017-08-13** (voir les pièges 1 et 2).
- **Découpage temporel uniquement**, jamais aléatoire, pour ne pas utiliser le futur afin de prédire le passé :

| Jeu | Période | Lignes |
|---|---|---|
| Entraînement | 2014-04-07 → 2017-04-23 | 232 555 |
| Validation | 2017-04-24 → 2017-06-18 (8 semaines) | 13 428 |
| Test | 2017-06-19 → 2017-08-13 (8 semaines) | 13 411 |

- **Pas de fuite** : toutes les variables construites à partir des ventes (lags, moyennes mobiles) utilisent uniquement les semaines **S-1 et avant**. La règle actuelle suit la même contrainte.

## 4. Les pièges et leur traitement

Le sujet prévient que les jours de fermeture et les promotions faussent tout. Chaque piège ci-dessous a été **mesuré**, puis traité dans `src/prepare.py`. Les seuils sont dans `params.yaml`.

| # | Piège constaté | Mesure | Traitement |
|---|---|---|---|
| 1 | `onpromotion` n'est pas enregistré avant avril 2014 | 0 promotion non nulle avant le 2014-04-01 ; premier mois avec promotions : 2014-04 | On démarre au **lundi 2014-04-07** |
| 2 | Dernière semaine incomplète | `train.csv` finit le **mardi** 2017-08-15 | On s'arrête au **dimanche 2017-08-13** |
| 3 | **Jours de fermeture** : tous les rayons d'un magasin à 0 le même jour | **3 869 jours-magasin** sur la période d'étude (7 330 depuis 2013) : **8 magasins** ouverts en cours de route (20, 21, 22, 29, 36, 42, 52, 53), les 1er janvier, des fermetures temporaires (magasin 18 du 2016-08-15 au 2016-12-02 ; magasins 24, 25, 12, 14) | Jours **retirés** (241 890 lignes journalières). Le nombre de **jours ouverts** de la semaine est **gardé comme variable** : une semaine avec un jour fermé vend moins, sans que la demande ait baissé |
| 4 | 25 décembre absent | Absent les 4 années (2013 à 2016) | Rien à retirer. La semaine de Noël a 6 jours ouverts, ce que `jours_ouverts` capte |
| 5 | **Rayons non tenus** : zéros pendant des semaines dans un magasin ouvert | **248 843 lignes** (12,1 % de la période d'étude) dans des séries d'au moins **56 zéros d'affilée**, surtout BOOKS, BABY CARE, LADIESWEAR, SCHOOL AND OFFICE SUPPLIES. PRODUCE est à 0 dans **68 %** des lignes de 2013 | **Retirés** : ce n'est pas une demande nulle, mais un rayon absent ou non enregistré. Le seuil est robuste : 28 jours → 274 994 lignes, 56 → 248 843, 90 → 237 093. Les zéros courts (< 56 jours) sont gardés, car ce sont de vraies semaines sans vente |
| 6 | **Promotions** : elles gonflent les ventes de la semaine | Variable `promo` = nombre d'articles en promotion sur la semaine | Variable explicative du modèle (J2), connue au moment de la commande, puisque les promotions sont planifiées. La règle des 4 semaines l'ignore : c'est une de ses faiblesses |
| 7 | **Jours fériés** à rattacher au bon magasin | 221 Holiday, 56 Event, 51 Additional, 12 Transfer, 5 Bridge, 5 Work Day ; 12 fériés `transferred=True` ; 31 événements « Terremoto » (séisme d'avril 2016). Toutes les villes et régions citées existent dans `stores.csv` | (J2) `Local` → `stores.city`, `Regional` → `stores.state`, `National` → tous les magasins. Avec `transferred=True`, le jour n'est pas chômé. `Transfer`, `Bridge` et `Additional` sont chômés ou fériés. `Work Day` est un jour travaillé. Le séisme devient une variable dédiée |
| 8 | Pétrole troué | 43 valeurs manquantes, pas de prix le week-end | (J2) On complète avec la valeur de la veille, puis on prend la moyenne de la semaine précédente |

## 5. Métriques

| Métrique | Définition | Pourquoi |
|---|---|---|
| **WMAPE** (principale) | Σ\|ventes − prévision\| / Σ ventes | L'erreur est mesurée **en unités commandées à tort**, donc pondérée par le volume. Un rayon qui vend 10 unités ne pèse pas autant qu'un rayon qui en vend 10 000. Le MAPE classique explose sur les petites séries proches de 0 |
| **Biais** | Σ(prévision − ventes) / Σ ventes | Les deux erreurs n'ont pas le même coût : il faut savoir **dans quel sens** le modèle se trompe (> 0 : invendus, < 0 : ruptures) |
| **Coût en MAD** | Rupture : 2 MAD par unité manquante ; invendu périssable : 3 MAD par unité ; invendu non périssable : 0,3 MAD par unité | C'est la mesure qui parle au métier, et c'est celle que le sujet demande de chiffrer |

- **Rayons périssables** : PRODUCE, DAIRY, MEATS, POULTRY, SEAFOOD, BREAD/BAKERY, DELI, EGGS, PREPARED FOODS.
- Les métriques sont calculées par `src/metriques.py`, **le même code** pour la règle actuelle et pour le modèle. Elles sont données au global et par groupe (périssable / non périssable).
- **Hypothèses de coût** (`params.yaml`) : ce sont des coûts moyens par unité, **forfaitaires**. Les données ne contiennent ni prix ni marges. Une analyse de sensibilité sur ces trois coûts est prévue au J4.
- **Conséquence à exploiter au J2** : les coûts sont asymétriques, donc la meilleure commande n'est pas la prévision moyenne.
  - Sur un rayon périssable, un invendu (3 MAD) coûte plus qu'une rupture (2 MAD) : il vaut mieux commander un peu **sous** la moyenne (quantile 2 / (2 + 3) = 0,4).
  - Sur un rayon non périssable, c'est l'inverse : il vaut mieux commander **au-dessus** (quantile 2 / 2,3 ≈ 0,87).
  - La **prévision** et la **règle de commande** seront donc séparées dans le code.

## 6. Référence : la règle actuelle (moyenne des 4 dernières semaines)

Elle est calculée par l'étape DVC `baseline` : pour la semaine S, c'est la moyenne des semaines S-1 à S-4 observées. Les séries sans aucune semaine observée dans la fenêtre reçoivent une commande de 0 (18 lignes en test, 9 en validation).

| Jeu | WMAPE | Biais | Coût (8 semaines) | WMAPE périssable | WMAPE non périssable | Coût périssable | Coût non périssable |
|---|---|---|---|---|---|---|---|
| Validation (2017-04-24 → 06-18) | 9,69 % | −0,83 % | 7 066 389 MAD | 6,95 % | 11,06 % | 2 733 993 MAD | 4 332 396 MAD |
| **Test (2017-06-19 → 08-13)** | **8,63 %** | **+1,46 %** | **5 857 726 MAD** | **6,01 %** | **9,93 %** | **2 525 248 MAD** | **3 332 478 MAD** |

Sur le test, la règle commande légèrement trop (biais +1,46 %). Elle rate surtout les **pics de ventes** (`reports/baseline.png`), par construction en retard d'au moins une semaine. Hypothèse à vérifier au J2 : ces pics sont liés à la paie du secteur public (le 15 et le dernier jour du mois, d'après la description Kaggle), aux promotions et aux fêtes. Les rayons qui coûtent le plus sont GROCERY I, PRODUCE, BEVERAGES et CLEANING (`reports/baseline_par_rayon.csv`).

Extrapolé sur un an (× 52/8), le coût de l'écart de la règle actuelle vaut environ **38 millions de MAD** pour les 54 magasins, sous les hypothèses de coût ci-dessus.

## 7. Critère de succès (sur le jeu de test)

Le modèle est retenu (alias `champion`) **seulement si les trois conditions sont réunies** :

| Condition | Seuil | Valeur de la règle actuelle |
|---|---|---|
| WMAPE global | **≤ 7,3 %** (15 % de mieux) | 8,63 % |
| Coût total | **≤ 5 271 953 MAD** (au moins −10 %, soit ≥ 585 773 MAD économisés sur 8 semaines, environ 3,8 M MAD par an) | 5 857 726 MAD |
| Rayons périssables | **Pas pire que la règle** : WMAPE ≤ 6,01 % **et** coût ≤ 2 525 248 MAD | 6,01 % ; 2 525 248 MAD |

- Le seuil de WMAPE est dans `params.yaml` (`validation.seuil_wmape`). Un modèle au-dessus est **refusé** par le pipeline, sur le principe du seuil F1 du TP2.
- Les choix (hyperparamètres, variables) se font sur la **validation**. Le test n'est utilisé qu'une fois, pour la décision finale.

## 8. Surveillance et réentraînement (prévus au J4)

- **Chaque semaine**, un flow Prefect planifié (cron) rejoue `dvc repro` avec la semaine nouvellement arrivée. Il calcule :
  - le **WMAPE de la semaine écoulée**, en comparant les commandes conseillées gardées dans l'historique Django aux ventes réelles ;
  - le **PSI** des variables d'entrée.
- Si un seuil est dépassé, une **alerte** est envoyée à Node-RED (POST HTTP).
- Le nouveau modèle n'est promu `champion` que s'il respecte le critère du §7. Sinon, l'alias reste sur la version précédente, ce qui permet un **retour arrière** immédiat.

## 9. Limites connues dès le cadrage

- Données d'**Équateur** (2014–2017), en unités et pas en dirhams. Les coûts en MAD sont des **hypothèses**, à recaler avec les prix réels d'une enseigne marocaine.
- `sales` mélange des unités et des kilogrammes selon le rayon : le WMAPE global additionne des grandeurs différentes. On regarde donc aussi le WMAPE par rayon.
- On prévoit les **ventes**, pas la **demande** : une rupture passée fait baisser les ventes observées sans que la demande ait baissé. Les données ne contiennent pas les stocks, ce biais ne peut donc pas être corrigé.
- Le seuil des 56 jours qui définit un rayon non tenu est une convention. Il est stable (§4), mais il retire 12 % des lignes.
