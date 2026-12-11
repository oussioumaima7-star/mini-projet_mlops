# Fiche modèle : `ventes` (champion du registre MLflow)

*Plan repris de `tp-mlops/MODEL_CARD.md` (TP8). Cette fiche est journalisée dans MLflow (expérience `explicabilite`) avec les graphiques d'explication.*

## Identité
- **Registre** : modèle `ventes`, alias `champion`. Il s'agit de la version 18, promue par le flow hebdomadaire du 2017-08-13. Elle est identique à la version 7 : même exécution MLflow `7ae75918`, car DVC a restauré l'entraînement depuis son cache, les entrées étant les mêmes.
- **Algorithme** : LightGBM (perte Tweedie, 1 200 arbres, 63 feuilles). Il apprend le rapport ventes / (moyenne des 4 dernières semaines + 1) : voir `src/modeles.py`.
- **Règle de commande** : commande = prévision × (1 + k), avec k = 0 pour les rayons périssables et k = +0,17 pour les autres. Ces valeurs ont été choisies sur la validation pour minimiser le coût.
- **Code et données** : commit Git et empreinte des données DVC dans les tags de l'exécution ; pipeline `dvc.yaml`.

## Usage prévu
Aider le chef de rayon à passer la commande hebdomadaire d'un magasin, rayon par rayon, pour la semaine qui suit les dernières ventes connues. Le site Django affiche la commande conseillée à côté de la règle actuelle (la moyenne des 4 dernières semaines) : **le chef de rayon décide**.

## Usages exclus
- Commander sans revue humaine, en particulier lors d'événements que le modèle n'a pas vus : ouverture d'un magasin, nouveau rayon, catastrophe (le séisme d'avril 2016 n'apparaît qu'une fois dans l'historique).
- Prévoir à plus d'une semaine : l'API n'accepte que la semaine à prévoir.
- Juger la performance d'un magasin ou de son personnel : le modèle prévoit une demande, il ne l'évalue pas.

## Données
- Kaggle *Store Sales — Favorita*, Équateur : 54 magasins, 33 rayons. La période va du 2014-04-07 au 2017-08-13, en semaines du lundi au dimanche. Le jeu contient 259 394 lignes, soit environ 1 730 séries magasin × rayon.
- Traitements explicites (voir CADRAGE.md) :
  - jours de fermeture retirés (le nombre de jours ouverts est gardé comme variable) ;
  - rayons non tenus retirés (au moins 56 jours d'affilée à zéro) ;
  - jours fériés locaux, régionaux et nationaux rattachés au bon magasin ;
  - prix du pétrole complété avec la valeur de la veille ;
  - période d'avant avril 2014 écartée, car les promotions n'y étaient pas enregistrées.
- Découpage **temporel** uniquement : entraînement, puis 8 semaines de validation, puis 8 semaines de test. Tous les décalages (lags) sont d'au moins 1 semaine : il n'y a pas de fuite.

## Performances (test, du 2017-06-19 au 2017-08-13, 13 411 lignes)
| | Règle des 4 semaines | Modèle |
|---|---|---|
| WMAPE | 8,63 % | **6,89 %** |
| Biais de la prévision | +1,46 % | −2,02 % |
| Coût des commandes (rupture 2 MAD, invendu périssable 3 MAD, non périssable 0,3 MAD) | 5 857 726 MAD | **3 891 714 MAD** (−33,6 %) |
| WMAPE, rayons périssables | 6,01 % | **4,46 %** |

La règle actuelle, corrigée par la même marge k, coûte 4 809 967 MAD. Le gain se décompose donc ainsi : environ 1,05 M MAD viennent de la règle de commande, et environ 0,92 M MAD de la prévision elle-même.

Surveillance hebdomadaire (5 cycles, `reports/surveillance.csv`) : sur la semaine reçue, le WMAPE va de 6,5 % à 8,8 %. Le modèle a été moins bon que la règle une semaine sur cinq (celle du 24 juillet 2017), et une alerte a été envoyée.

## Explicabilité (`src/expliquer.py`, graphiques dans `reports/xai/`)
- **Lecture** : prévision = niveau récent × facteur moyen × produit des facteurs SHAP. Chaque variable **multiplie** la moyenne des 4 dernières semaines.
- **Variables les plus influentes** (SHAP moyen, 2 000 lignes du test) : ventes de la semaine passée, moyenne des 4 semaines, ventes de S−4, rayon, moyenne des 13 semaines, puis la promotion relative. Garde-fou du TP8 : la variable principale ne pèse que 23 % de l'importance (seuil : 60 %).
- **Promotions** : l'effet est croissant et plausible. Sans la promotion habituelle, le facteur est de ×0,85 à ×0,97 ; avec la promotion habituelle, d'environ ×1,05 ; avec 3 à 5 fois la promotion habituelle, de ×1,2 à ×1,4 (`shap_promo.png`).
- **Cas test** (magasin 44, DAIRY, semaine du 2017-08-07) : la règle prévoit 18 081 unités, le modèle 16 993, et les ventes réelles sont de 15 996. Les ventes de la semaine passée remontent la prévision (×1,33), mais la moyenne des 4 semaines (×0,73) et S−4 (×0,80) la ramènent vers le bas. La somme SHAP redonne exactement la prévision.
- **LIME** (prévision en unités) : la règle principale (`moy_4s` élevée) est la même pour les 5 graines et les 2 tailles de voisinage (1 000 et 5 000). Les valeurs manquantes sont remplacées par la médiane pour LIME seulement.

## Équité (Fairlearn `MetricFrame`, test)
Il n'y a pas de personnes dans ces données. Les groupes à protéger sont donc les **magasins et les rayons** : un modèle bon en moyenne mais mauvais pour les petits magasins (types B, C, E) ou pour les périssables désavantagerait leurs clients.

| Groupe | WMAPE modèle | WMAPE règle | Biais modèle |
|---|---|---|---|
| Périssables | 4,46 % | 6,01 % | −0,3 % |
| Non périssables | 8,09 % | 9,93 % | −2,9 % |
| Magasins A / B / C / D / E | 5,6 / 8,6 / 10,3 / 5,6 / 7,9 % | 7,1 / 11,4 / 11,8 / 7,3 / 9,2 % | −1,7 / −3,7 / −3,9 / −0,2 / −4,3 % |

Le modèle fait mieux que la règle **dans chaque groupe**. L'écart de WMAPE entre types de magasin est de 4,7 points pour le modèle comme pour la règle : le modèle ne crée pas d'inégalité. Point de vigilance : le biais est négatif dans les magasins B, C et E, qui sont donc légèrement sous-prévus. C'est la marge k = +0,17 des rayons non périssables qui compense ce biais dans la commande.

## Limites connues
- **Horizon** : une seule semaine. L'historique s'arrête au 2017-08-13, donc l'API ne prévoit que la semaine du 2017-08-14.
- **Fraîcheur** : le modèle n'est entraîné que jusqu'à 16 semaines avant la date de fin, puisque la validation et le test sont tenus à l'écart. Un réentraînement final sur toutes les données n'est pas fait, par choix : chaque modèle servi a été évalué sur des semaines qu'il n'a pas vues.
- **Promotions** : l'API demande le nombre d'articles en promotion pour la semaine à venir. Si on ne le fournit pas, elle reprend celui de la semaine passée. Un plan promotionnel inhabituel, s'il n'est pas saisi, sera mal prévu.
- **Coûts** : les coûts unitaires (2, 3 et 0,3 MAD) sont des hypothèses du cadrage. Le gain en MAD en dépend (voir l'analyse de sensibilité dans le README).
- **Données** : elles viennent d'une enseigne équatorienne. Le transfert à une enseigne marocaine exigerait un réentraînement sur ses propres ventes, son calendrier (Ramadan, Aïd) et ses jours fériés.
- **Biais négatif** de la prévision (−2 %) : il est corrigé par la règle de commande, pas par le modèle.

## Conformité à la loi 09-08 (protection des données personnelles)
La loi 09-08 protège les **personnes physiques**. Voici où se trouvent, ou non, des données personnelles dans le projet :
- **Données d'apprentissage** : ventes agrégées par magasin, rayon et jour. Elles ne contiennent ni client, ni ticket, ni carte de fidélité, ni employé. Elles ne se rapportent à aucune personne identifiable et sortent donc du champ de la loi.
- **API** : son journal ne contient que l'identifiant de requête, la version du modèle et la durée. Il ne contient **pas les données d'entrée** (pratique du TP10). Le journal d'accès d'uvicorn note l'adresse IP de l'appelant, mais c'est le serveur Django : le navigateur du chef de rayon n'appelle jamais l'API.
- **Site Django** :
  - l'historique `CommandeConseillee` ne contient que le magasin, le rayon, la semaine, les chiffres et la référence, sans aucun champ qui identifie l'utilisateur ;
  - seuls les comptes de l'administration (nom d'utilisateur, mot de passe haché) sont des données personnelles d'employés. Ils restent dans `db.sqlite3`, qui n'est pas versionné.
- **Dépôt** : aucune donnée personnelle n'est versionnée (annexe B du sujet). Les secrets (`.env`, `certs/`) sont exclus de Git et de l'image Docker.
- **Si le projet allait plus loin** : rattacher l'historique au chef de rayon qui a commandé ferait de chaque ligne une donnée personnelle. Il faudrait alors une finalité déclarée, une information des employés, une durée de conservation et une déclaration à la CNDP. Utiliser cet historique pour évaluer le personnel est un usage exclu (voir plus haut).

## Surveillance et retour arrière
- **Chaque lundi** (Prefect, cron `0 6 * * 1`) : réentraînement, WMAPE et PSI de la semaine reçue, alerte Node-RED si le PSI dépasse 0,2 ou si le modèle fait pire que la règle, puis promotion si le candidat n'est pas plus cher que le champion (tolérance de 1 %).
- **Retour arrière** : `python src/retour_arriere.py` (alias `champion` du registre), et `kubectl rollout undo` pour l'image déployée.

## Revue
- **Auteurs** : le binôme du projet 21 (EMSI, 2026-2027).
- **Revue métier** : le chef de rayon, à valider. Prochaine revue de la fiche à chaque changement de configuration du modèle, et au plus tard dans 6 mois.
