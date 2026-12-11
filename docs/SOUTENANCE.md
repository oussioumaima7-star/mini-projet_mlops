# Déroulé de la soutenance (20 minutes, annexe C du sujet)

Toutes les commandes se lancent depuis la racine du projet, en PowerShell.

## Avant d'entrer dans la salle
1. Lancer Docker Desktop, puis `.\demarrer.ps1`. Il ouvre MLflow (5000), Prefect (4200) et le déploiement hebdomadaire, Node-RED (1880), l'API dans Docker (8001) et le site Django (8010).
   - **Durée** : environ 1 min 30 depuis zéro, d'après l'essai du 2026-12-11. Le déploiement `hebdo` passe à *Ready* environ 1 min plus tard.
   - **Relance** : le script peut être relancé sans risque. Un service déjà lancé n'est pas lancé une deuxième fois. Seul le conteneur de l'API est recréé.
   - **Onglet Prefect** : la page *Deployments* montre aussi `hebdomadaire`, qui est le flow fraude du TP7, car le serveur Prefect est partagé avec les TP. Il ne fait pas partie du projet.
2. Vérifier que tout répond :
   - `cd api ; python appel.py GET https://127.0.0.1:8001/health ; cd ..` doit renvoyer 200 et `modele_charge: true` ;
   - `dvc status` doit afficher « Data and pipelines are up to date ».
3. Ouvrir dans des onglets : le README, `MODEL_CARD.md`, `reports/xai/shap_cas.png` et `reports/sensibilite.png`.
4. Pour la question sur kind, vérifier que le cluster `ventes` est là : `kind get clusters`.

## 1. Problème métier, métrique, critère de succès (3 min, sans code)
- **L'enjeu** : la commande hebdomadaire. Une commande trop basse crée des **ruptures** (2 MAD par unité), une commande trop haute des **invendus** (3 MAD par unité pour les périssables, 0,3 MAD pour les autres).
- **La règle actuelle** : commander la moyenne des 4 dernières semaines (WMAPE 8,63 %, 5,86 M MAD sur 8 semaines de test).
- **La métrique** : le WMAPE plutôt que le MAPE, parce que les ventes nulles ou faibles rendent le MAPE instable et que le WMAPE pèse comme le chiffre d'affaires. On mesure aussi le biais (son signe dit si l'on commande trop ou pas assez) et le **coût en MAD** (la décision).
- **Le critère de succès** (CADRAGE.md) : WMAPE ≤ 7,3 %, coût réduit d'au moins 10 %, et pas pire que la règle sur les périssables.
- **Le résultat** : WMAPE 6,89 %, coût −33,6 %, soit **12,8 M MAD par an**, qui restent positifs quelles que soient les hypothèses de coût (de −25 % à −51 %).
- **Le piège du sujet** :
  - les jours de fermeture sont retirés, et le nombre de jours ouverts est gardé comme variable ;
  - les rayons non tenus (56 jours à zéro) sont retirés ;
  - les promotions sont des variables explicites ;
  - la période d'avant avril 2014, sans promotions enregistrées, est écartée.

## 2. Pipeline, expériences, promotion (4 min)
```powershell
dvc repro                       # tout est en cache : rien ne se relance
dvc dag                         # prepare -> baseline / features -> train -> evaluate -> sensibilite
dvc metrics show
python src/promouvoir.py --voir # classement des modeles acceptes (sur la validation, pas le test)
```
- Dans MLflow, expérience `ventes` : sélectionner les exécutions et cliquer sur **Compare**. Montrer `test_wmape`, `test_cout_mad` et les tags `statut`, `commit` et `donnees`.
- Dans le registre `ventes` : montrer l'alias `champion` (v18) et la description de la promotion.
- **Promotion en direct** : `python src/retour_arriere.py`, puis montrer l'alias déplacé, puis `python src/promouvoir.py` le remet.

## 3. L'application vue par l'utilisateur (4 min)
- Ouvrir http://127.0.0.1:8010 :
  - magasin 44, DAIRY, promo vide : la commande conseillée s'affiche **à côté de la règle des 4 semaines**, avec la version du modèle et la référence ;
  - magasin 44, « tous les rayons » : 32 lignes, avec le total et l'écart à la règle.
- **Erreur provoquée n° 1, saisie invalide** : magasin 99, ou une date qui n'est pas un lundi. Le formulaire refuse la saisie et l'API n'est pas appelée (son journal ne bouge pas).
- **Erreur provoquée n° 2, panne de l'API** : `docker stop ventes-api`, puis renvoyer le formulaire. Le site affiche « Service de prévision indisponible » et la **dernière commande conseillée, avec sa date** (mode hors ligne). Relancer avec `docker start ventes-api`.
- **Traçabilité** : la référence affichée se retrouve dans `docker logs ventes-api` (`prediction id=… version=18 … duree_ms=…`), sans les données saisies.
- Historique : http://127.0.0.1:8010/historique/ et l'administration.

## 4. Surveillance, dérive simulée, réentraînement (3 min)
```powershell
python flows/reentrainement.py 2017-08-13 --derive    # 40 s
Get-Content reports/alertes_derive.log -Tail 1
```
- **Dérive simulée** : les promotions de la semaine reçue sont multipliées par 4. Le PSI vaut 0,38 sur la promo et 2,08 sur la promo relative, au-dessus du seuil de 0,2, et le WMAPE passe de 8,5 % à 13,5 %. L'alerte apparaît dans la barre de debug de Node-RED (1880) et dans le journal. Le service n'est pas modifié : ni promotion ni export.
- **Réentraînement** : dans Prefect, ouvrir le déploiement `reentrainement-ventes/hebdo` (cron `0 6 * * 1`) et les exécutions des 4 cycles. Montrer `reports/surveillance.csv` :
  - 3 promotions ;
  - le candidat v16, gardé hors service parce qu'il coûtait plus cher ;
  - la vraie alerte de la semaine du 24 juillet.
- **Retour arrière** à deux niveaux : l'alias `champion` (`src/retour_arriere.py`) et l'image (`kubectl rollout undo` : 137 requêtes, aucune erreur, voir le README).

## 5. Une décision expliquée, la fiche modèle (2 min)
- `reports/xai/shap_cas.png` (magasin 44, DAIRY, semaine du 2017-08-07) :
  - la règle prévoit 18 081 unités, le modèle 16 993, et les ventes réelles sont de 15 996 ;
  - « les ventes de la semaine passée poussent vers le haut (×1,33), mais la moyenne et S−4 ramènent vers le bas (×0,73 et ×0,80) » ;
  - la somme SHAP redonne exactement la prévision.
- `MODEL_CARD.md` : usages exclus, équité (le modèle fait mieux que la règle dans chaque type de magasin), limites et loi 09-08.

## 6. Questions probables du jury (4 min)
| Question | Réponse courte, et où la montrer |
|---|---|
| Pourquoi prévoir un ratio plutôt que les ventes ? | Un arbre n'extrapole pas : sur les ventes brutes, le biais était de −2 à −4,5 % (`src/modeles.py`, exécutions MLflow du J2). |
| D'où vient le gain ? | Environ 1,05 M MAD viennent de la règle de commande (marge k), et environ 0,92 M MAD de la prévision. La règle corrigée de la même marge k est battue de 16 à 20 % dans tous les scénarios. |
| Y a-t-il une fuite de données ? | Les lags sont tous d'au moins 1 semaine, le découpage est temporel, k est choisi sur la validation, et le champion est choisi sur la validation (`src/promouvoir.py`). |
| Pourquoi FLAML et H2O ont-ils été refusés ? | Leur WMAPE test est au-dessus de 7,3 % (8,95 % et 7,75 %) ; H2O dépend en plus d'un serveur Java (`reports/comparaison_automl.md`). |
| Pourquoi 2 workers n'aident pas ? | LightGBM utilise déjà tous les cœurs et libère le GIL : un seul processus sature le CPU (README, section latence). |
| Pourquoi la v18 est-elle identique à la v7 ? | Les entrées étaient identiques, donc DVC a restauré `train` depuis son cache au lieu de réentraîner. |
| Et si les coûts sont faux ? | Le gain reste positif dans les 11 scénarios (`reports/sensibilite.png`). |
| Que se passe-t-il si la promo n'est pas saisie ? | L'API reprend la promotion de la semaine passée. Avec 0 à la place, DAIRY passerait de 18 600 à 11 087 unités. |
| Pourquoi une alerte sans dérive le 24 juillet ? | C'est une alerte de performance. Le PSI de la promo relative (0,169) était dans la zone « à surveiller », sous le seuil : un seuil à 0,15 aurait prévenu. |
