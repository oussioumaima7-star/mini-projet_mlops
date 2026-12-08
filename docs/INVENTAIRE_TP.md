# Inventaire des TP 1 à 11 (jalon J0)

Ce document recense ce que contient `C:\Users\ASUS\tp-mlops\` : le travail du binôme pendant les TP, sur le jeu de détection de fraude. Pour chaque TP, il indique ce qu'on réutilise dans le projet 21 (prévision des ventes) et comment on l'adapte.

- Lecture faite le 2026-12-08, fichier par fichier. `C:\Users\ASUS\tp-mlops\` n'a pas été modifié.
- Méthode retenue pour le projet : **copier puis adapter**, avec en tête de chaque fichier repris un commentaire `# adapte de tp-mlops/... (TPn)`.
- Légende de la colonne « Réutilisation » :
  - **R** : on reprend la structure et on adapte.
  - **I** : on s'en inspire seulement.
  - **—** : le fichier ne sert pas au projet.

---

## 0. Vue d'ensemble de `C:\Users\ASUS\tp-mlops\`

| Élément | Contenu |
|---|---|
| Racine | Scripts des TP 1 à 4 et 7 (`train.py` est dans `src/`), `dvc.yaml`, `params.yaml`, `MLproject`, `MODEL_CARD.md`, `demo.ps1` |
| `src/` | 24 scripts : pipeline (TP2/TP4), MLflow (TP1/TP3), AutoML (TP6), explicabilité et équité (TP8) |
| `data/` | `transactions.csv` (5 000 lignes synthétiques), `.dvc`, `prepare/train.csv` et `prepare/test.csv`, `benali.csv` (le cas test), `transactions_fuite.csv` |
| `reports/` | `metrics.json`, `importances.json`, graphiques SHAP/PDP/monotonie, synthèses des TP 6, 7 et 8, `alertes.log` (Node-RED) |
| `fraude-api/` | TP9 : API minimale, Dockerfile, manifestes Kubernetes, client de test du rolling update |
| `tp10-api/` | TP10 : API sécurisée, brouillon vulnérable, tests, script de charge, attaques, captures, compte rendu |
| `tp11-projet/` | TP11 : API avec CORS, site Flask, site Django, application React Native, gabarit Flutter, captures, compte rendu |
| `nodered/flows.json` | TP7 : flux Node-RED exporté |
| `workflows/*.ows` | TP5 et TP8 : workflows Orange |
| `mlflow.db` | Base MLflow des TP : 6 expériences, 40 exécutions, modèles `fraude`, `fraude-tp1`, `fraude-tp2`, `fraude-flaml`, `fraude-h2o` (alias `production` / `staging`) |

**Présents mais hors code** (ni lus ni repris) : `.venv` (Python 3.12), `.git`, `mlartifacts/`, deux `.env` (`tp10-api/`, `tp11-projet/api/`), `tp10-api/certs/` (certificats trustme, dont `server.key`), les modèles `.pkl` et `models/fraude-gb.pkcls` (modèle Orange du TP5). **Absent** : un `requirements.txt` figé à la racine. Le dossier `docs/tp/` (sujets des TP) n'existe pas non plus (voir §13).

---

## TP1 — MLflow : tracking, registre, alias, premier `dvc add`

| Fichier | Ce qu'il fait | Réutilisation |
|---|---|---|
| `donnees.py` | Génère `data/transactions.csv` (synthétique, graine 7) | — (nos données sont réelles : Favorita) |
| `src/train.py` | Entraîne une forêt avec `n_estimators` et `max_depth` passés en arguments, `mlflow.sklearn.autolog()`, journalise `f1_test` dans l'expérience `tp1-decouverte` | I : modèle d'une exécution paramétrée |
| `run_tp1.ps1` | Boucle PowerShell qui lance 5 entraînements | **R** : boucle pour produire les ≥ 15 exécutions MLflow (J2) |
| `register.py` | Cherche la meilleure exécution (`search_runs` trié par métrique), l'enregistre et pose l'alias `production` | **R** : `order_by metrics.wmape ASC`, alias `champion`, modèle `ventes` |
| `predict.py` | Charge `models:/fraude-tp1@production` et prédit | **R** : modèle de chargement par alias pour l'API (`models:/ventes@champion`) |
| `data/transactions.csv.dvc` | Trace du premier `dvc add` | I : même geste sur `data/raw/` (J1) |

---

## TP2 — Pipeline en 3 étapes, `params.yaml`, seuil, `MLproject`

| Fichier | Ce qu'il fait | Réutilisation |
|---|---|---|
| `src/preparer.py` | Lit `params.yaml`, découpe le jeu **au hasard** (`train_test_split`) et écrit `data/prepare/` | **R** pour la structure (lecture des params, sorties fixes). Le contenu change : nettoyage Favorita, agrégation à la semaine, découpage **temporel** |
| `src/entrainer.py` | Entraîne la forêt et écrit `models/model.pkl` | **R** : régression (`RandomForestRegressor` / LightGBM), cible = ventes de la semaine |
| `src/evaluer.py` | Calcule F1, précision et rappel, écrit `reports/metrics.json` et la matrice de confusion | **R** : WMAPE, biais, coût en MAD, comparaison avec la règle des 4 semaines ; graphique prévision/réel au lieu de la matrice |
| `params.yaml` | `preparation`, `entrainement`, `validation.seuil_f1` | **R** : ajouter les dates de découpage, les hyperparamètres, `validation.seuil_wmape`, les coûts (2 / 3 / 0,3 MAD), la liste des rayons périssables |
| `pipeline.py` | Exécution MLflow parente et enfants. **Refuse le modèle sous le seuil**, sinon l'enregistre au registre | **R** : la règle de refus va dans l'étape `train`/`evaluate`, lancée par `dvc repro` (et non par `pipeline.py`) |
| `MLproject` | Point d'entrée `python pipeline.py` | — (DVC suffit ; on peut le garder pour montrer `mlflow run`, mais ce n'est pas exigé) |

> À noter : `pipeline.py` lance les scripts avec `subprocess`, en dehors de DVC. Dans le projet, la règle est « toujours `dvc repro` ». On garde donc la logique de validation, mais pas ce lanceur.

---

## TP3 — Registre, alias, retour arrière, service HTTP

| Fichier | Ce qu'il fait | Réutilisation |
|---|---|---|
| `src/train_complet.py` | Une exécution complète : paramètres, 4 métriques, tags (`auteur`, `commit` Git, `jeu_de_donnees`), artefacts (confusion, importances), `log_model` avec signature (`input_example`) | **R** : sert de gabarit à `train.py` (tag `commit`, tag version des données DVC, signature) |
| `register3.py` | Enregistre les 3 meilleures exécutions comme versions | I |
| `alias3.py` | Pose `staging` sur v2 et `production` sur v1, ajoute une description de version | **R** : alias `champion` (et éventuellement `challenger`) |
| `rollback3.py` | Promeut v2, prédit, **revient à v1** par alias, prédit à nouveau | **R** : démonstration du retour arrière MLflow (J2/J4) |
| Service HTTP | Pas de script dédié : `mlflow models serve` se trouve dans `demo.ps1` (TP6) | I |

---

## TP4 — DVC : `dvc.yaml`, `dvc exp`, remote, clone et pull

| Fichier | Ce qu'il fait | Réutilisation |
|---|---|---|
| `dvc.yaml` | 3 étapes `preparer → entrainer → evaluer` avec `deps`, `params`, `outs`, `metrics` (`cache: false`) | **R** : étapes `prepare → baseline` (J1), puis `features → train → evaluate` (J2) |
| `dvc.lock` | Empreintes de la dernière exécution | — (régénéré) |
| `.dvc/config` | Remote `local` → `C:\dvcstore` | **R** avec `C:\dvcstore-ventes` |
| `.dvcignore`, `.dvc/.gitignore`, `data/.gitignore`, `models/.gitignore` | Ignorés générés par DVC | **R** |
| `v2.py` | Modifie les données (+30 % sur `montant`) pour créer une nouvelle version | I : pour la démo du cache et de la dérive, on simulera plutôt une semaine atypique |
| `.gitignore` | `.venv`, `mlflow.db`, `mlruns/`, `mlartifacts/`, `*.tar`… | **R**, en ajoutant `.env`, `certs/`, `data/`, `models/`, `db.sqlite3` |

> Il n'y a aucune trace de `dvc exp run` / `dvc exp show` dans `C:\Users\ASUS\tp-mlops\` : les commandes devront être redémontrées (J2).

---

## TP5 — KNIME (facultatif)

| Fichier | Ce qu'il fait | Réutilisation |
|---|---|---|
| `workflows/fraude-tp5.ows` | Workflow **Orange** (et non KNIME) : File, Preprocess, Data Sampler, 5 modèles, Test & Score, ROC, matrice de confusion, Save Model | — (facultatif ; éventuellement une exploration visuelle des ventes) |

> **Écart** : `CLAUDE.md` annonce KNIME, mais aucun fichier KNIME (`.knwf`) n'est présent. Seuls des workflows Orange existent.

---

## TP6 — H2O AutoML et FLAML, services de modèles

| Fichier | Ce qu'il fait | Réutilisation |
|---|---|---|
| `src/flaml_automl.py` | FLAML `task='classification'`, `max_iter=25`, graine fixe ; journalise dans MLflow et enregistre `fraude-flaml` (`cloudpickle`, car skops refuse LightGBM) | **R** : `task='regression'`, métrique `mae` (proche du WMAPE : WMAPE = Σ\|e\| / Σy), découpage temporel, modèle `ventes-flaml` |
| `src/h2o_automl.py` | H2O AutoML `max_models=10`, DeepLearning exclu, leaderboard, journal MLflow `mlflow.h2o` | **R** : régression (pas de `asfactor`), `sort_metric='MAE'`, découpage temporel |
| `src/client.py` | Appelle `/invocations` (`mlflow models serve`), médiane et p95 sur 50 appels | I : remplacé par le script de charge du TP10 |
| `src/promouvoir.py` | Pose l'alias sur la dernière version d'un modèle | **R** (alias `champion`) |
| `demo.ps1` | Lance MLflow, H2O, Prefect, Node-RED, worker et services dans des fenêtres séparées | **R** : script de démarrage de la soutenance. **Le chemin `C:\Users\ASUS\tp-mlops` est écrit en dur** : à corriger |
| `reports/tp6_comparaison.md` | Tableau manuel / H2O / FLAML : F1, latence, taille, dépendances | **R** : même grille avec règle des 4 semaines / modèle manuel / FLAML / H2O, en WMAPE et MAD. Remarque : le fichier contient encore des cases non remplies (`F1_FLAML`, `TAILLE_H2O`) |

> **À retenir** :
> - XGBoost est absent d'H2O sous Windows : on prend le meilleur GBM, comme déjà fait dans `h2o_xai.py`.
> - H2O perd ses modèles à son redémarrage. Pour la production, FLAML (LightGBM) est plus autonome.

---

## TP7 — Prefect et Node-RED

| Fichier | Ce qu'il fait | Réutilisation |
|---|---|---|
| `flow_mlops.py` | Flow `reentrainement-fraude` : `dvc repro` (lancé via `sys.executable -m dvc`, avec 2 réessais), lecture des métriques, validation par seuil, notification | **R** : base du flow hebdomadaire. Il faut ajouter le calcul PSI/WMAPE, la promotion `champion` conditionnelle et le POST vers Node-RED |
| `nodered/flows.json` | (1) bouton → `POST` Prefect `create_flow_run` ; (2) toutes les 10 s, appel du modèle sur 8101, puis alerte ou catch → horodatage → `reports/alertes.log` | **R** pour le motif catch → fichier d'alerte. **Le nœud `http in` qui reçoit un POST d'alerte de dérive n'existe pas** : à créer. L'identifiant de déploiement Prefect est écrit en dur |
| `reports/alertes.log` | Alertes « service indisponible » produites par Node-RED | — |
| `reports/tp7_synthese.md` | Comparaison Prefect / Node-RED / CI | I (rapport) |

> **Manque** : la synthèse évoque un « cron du lundi 6 h », mais aucun fichier de déploiement (`prefect.yaml`, `flow.serve(cron=...)`, `flow.deploy`) n'est dans `C:\Users\ASUS\tp-mlops\`. Le pool `pool-tp` apparaît seulement dans `demo.ps1`. Le déploiement planifié est donc à écrire.

---

## TP8 — Explicabilité (SHAP, LIME, PDP, EBM), équité (Fairlearn), fiche modèle, Orange

| Fichier | Ce qu'il fait | Réutilisation |
|---|---|---|
| `src/xai_commun.py` | Charge le modèle, le même découpage et le cas « Mme Benali » | **R** : cas test = un couple magasin × rayon × semaine fixé (par exemple un rayon périssable avec promotion) |
| `src/xai_global.py` | SHAP `TreeExplainer` sur 400 lignes : beeswarm et dépendance d'une variable | **R** (régression : pas d'indice `[:, :, 1]`) |
| `src/xai_local.py` | SHAP waterfall d'un cas, vérification que la somme est égale à la prédiction | **R** |
| `src/xai_lime.py` | LIME sur un cas, stabilité testée sur 5 graines et 2 tailles de voisinage | **R** (`mode='regression'`) |
| `src/xai_pdp.py` | PDP et ICE sur 2 variables | **R** (promo, lag 1 semaine) |
| `src/xai_importance.py` | Importance MDI et par permutation | **R** (`scoring` = erreur absolue) |
| `src/equite.py` | Fairlearn `MetricFrame` sur un groupe A/B **fictif** | **R** : groupes réels = rayons périssables / non périssables, et types de magasins (A–E) ou villes ; métriques WMAPE et biais par groupe |
| `src/ebm_monotonie.py` | EBM, boosting avec et sans contrainte de monotonie, arbre substitut | I (option : la monotonie sur `onpromotion` est un bon argument) |
| `src/lisibles.py` | Logistique et arbres courts comparés à la forêt | I : référence interprétable (régression linéaire) |
| `src/contrefactuel.py` | Contrefactuels simples | — |
| `src/fuite.py` | Démontre une fuite de données par l'importance par permutation | I : argument « pas de fuite » (lags ≥ 1 semaine) |
| `src/flow_xai.py` | Flow Prefect de contrôle : variables autorisées, aucune variable > 60 % de l'importance | **R** : garde-fou ajouté au flow hebdomadaire |
| `src/h2o_xai.py` | Contributions SHAP du meilleur GBM H2O (XGBoost repris par le GBM sous Windows) | **R** |
| `src/journaliser.py` | Journalise les graphiques, une métrique d'équité et `MODEL_CARD.md` dans MLflow | **R** |
| `MODEL_CARD.md` | Usage prévu ou exclu, données, performances, explicabilité, équité, limites, revue | **R** : même plan, pour les ventes (usage = aide à la commande, revue par le chef de rayon) |
| `reports/tp8_synthese.md` | Mêmes cas, 5 outils | I. Le fichier contient encore des valeurs non mesurées (`A_MESURER`) |
| `workflows/untitled.ows` | Orange : Explain Model, Explain Prediction, ICE, Permutation Importance | — |

---

## TP9 — Docker, Kubernetes kind, rolling update, `rollout undo`

| Fichier | Ce qu'il fait | Réutilisation |
|---|---|---|
| `fraude-api/Dockerfile` | Image ordonnée pour le cache : les dépendances d'abord, le code et le modèle ensuite. **Tourne en root** | I : on prend celui du TP10, qui est non root |
| `fraude-api/api/main.py` | API minimale avec `VERSION` et `hote` (nom du pod) dans la réponse | I : renvoyer le pod aide à montrer le rolling update |
| `fraude-api/api/client.py` | Interroge le Service en boucle et compte versions, pods et erreurs toutes les 2 s | **R** : démontrer la bascule v1 → v2, puis le `rollout undo`, sans erreur |
| `fraude-api/k8s/deployment.yaml` | 2 répliques, `readinessProbe /health`, `preStop sleep 5`, ressources | **R** (port 8000 dans le conteneur, image `ventes-api:x.y`) |
| `fraude-api/k8s/service.yaml` | Service 80 → 8000 | **R** |
| `creer_fraude_api.ps1` | Crée tout `fraude-api/` d'un coup (here-strings PowerShell) | I |
| `fraude-api/requirements.txt` | Versions figées (fastapi 0.162, uvicorn 0.54, scikit-learn 1.9.1, pandas 3.1) | I (à recaler avec notre `.venv`) |

> **Manques** :
> - pas de configuration kind (`kind-config.yaml`) ;
> - pas de capture des commandes `kind load docker-image`, `kubectl set image`, `kubectl rollout status/undo`.
>
> La démonstration du retour arrière Kubernetes est à refaire et à documenter.

---

## TP10 — API FastAPI sécurisée, tests, charge

| Fichier | Ce qu'il fait | Réutilisation |
|---|---|---|
| `api/main_securisee.py` | **Référence** : clé `X-API-Key` lue dans l'environnement, `compare_digest`, limite de débit glissante par clé (`LIMITE_PAR_MINUTE`, 429), Pydantic `extra="forbid"` avec bornes, sortie `version_modele` + `id_requete`, journal sans les données d'entrée, modèle chargé une seule fois | **R** : base de `api/main.py` du projet |
| `api/main.py` | Même API sans sécurité (routes `/v1/predict`, `/v1/model-info`, `/health`) | I |
| `api/main_lent.py` | Version qui recharge le modèle à chaque appel (démonstration de la latence) | — |
| `api/brouillon.py` | Version volontairement vulnérable (8 failles numérotées) | — (à ne pas recopier) |
| `fastapi_app.py`, `flask_app.py` | Comparaison Flask (500) et FastAPI (422) | — |
| `appel.py` | Client en ligne de commande : `champ=valeur`, `--cle`, `verify="certs/client.pem"` | **R** : corps par défaut = notre cas test |
| `tests/test_api.py` | 5 tests pytest : health, cas nominal, 422 (borne, champ manquant, champ inconnu). **Ils testent `api.main`, la version non sécurisée** | **R**, avec des ajouts : **401, 429**, magasin fermé → 0, test de `/v1/predict_magasin` |
| `tests/charge.py` | N requêtes avec C clients : débit, médiane, p95 | **R** tel quel (corps adapté). Mesures avec 1 et 20 clients, `--workers 1` puis `2` |
| `attaques/*.py` | Dictionnaire, entrées piégées, espion HTTP, inondation, erreur provoquée | I : `entrees_piegees.py` et `inonder.py` sont utiles pour démontrer le 422 et le 429 |
| `Dockerfile` | Image non root (`useradd app`, `USER app`), aucune clé dans l'image, lancement avec `--env-file` | **R** (port 8000 dans le conteneur, publié sur **8001**) |
| `Dockerfile.mauvais` | Contre-exemple : clé en `ENV`, root | — |
| `.dockerignore`, `.gitignore` | Excluent `.env`, `certs`, `tests`, `attaques`, `captures` | **R** |
| `requirements.txt` | fastapi 0.150, uvicorn 0.54, scikit-learn 1.9.1, pandas 3.1, joblib 1.6 | I (ajouter `mlflow`, `lightgbm` selon le modèle retenu) |
| `bilan-tp10.md`, `compte-rendu-tp10.md`, `captures/` | Mesures : 57,8 ms (modèle chargé une fois) contre 188 ms (rechargé) ; 21 req/s avec 1 processus contre 35 req/s avec 2 ; tableau des 8 pratiques | I : format du compte rendu de latence pour le README |

> **Points d'attention à reporter dans le projet** :
> - **trustme** : aucun script de génération des certificats n'est présent (dossier `certs/` exclu, sans le script qui l'a produit). Il faut l'écrire, par exemple `api/generer_certs.py`, et générer de **nouveaux** certificats.
> - Le **limiteur de débit** est en mémoire et propre à chaque processus. Avec `--workers 2`, la limite réelle double (le compte rendu le note déjà). À dire au jury.
> - `VERSION_MODELE = "1.0.0"` est **écrit en dur** et le modèle est lu par `joblib`. Dans le projet, la version vient du registre MLflow (`models:/ventes@champion`, numéro de version de l'alias).
> - Il n'y a pas de gestionnaire global d'exceptions : la discrétion des erreurs repose sur `debug=False` (500 → « Internal Server Error »). On en ajoutera un qui journalise l'`id_requete`.
> - L'API du TP10 tournait sur **8010** (8443 en HTTPS). Le projet utilise **8001** pour l'API et **8010** pour Django.

---

## TP11 — CORS, sites Flask et Django, application mobile

| Fichier | Ce qu'il fait | Réutilisation |
|---|---|---|
| `api/api/main.py` | API du TP10 avec `CORSMiddleware`, origines lues dans `ORIGINES_WEB` (`.env`) | **R** : on fusionne avec `main_securisee.py`. C'est la base de l'API du projet |
| `api/verifier_cors.py` | Pré-vérification `OPTIONS` pour 3 origines (autorisée ou refusée) | **R** (port 8001) |
| `api/Dockerfile` | Identique à celui du TP10 (non root) | **R** |
| `web_django/banque/settings.py` | Ajouts du TP11 : app `fraude`, `fr`, `Africa/Casablanca`, `load_dotenv(../api/.env)`, `API_URL`, `API_KEY` lus dans l'environnement | **R**. **`SECRET_KEY` est écrit en dur et `DEBUG = True`** : on lira les deux dans `.env` et on générera une nouvelle clé |
| `web_django/banque/urls.py` | `/` → vue, `/admin/` | **R** |
| `web_django/fraude/models.py` | `Verification` : entrées, résultat, `id_requete`, date | **R** : `CommandeConseillee` (magasin, semaine, rayon, prévision, règle des 4 semaines, version du modèle, `id_requete`, date) |
| `web_django/fraude/forms.py` | Formulaire avec bornes (`min_value`, `max_value`) | **R** : magasin 1–54, rayon parmi les 33 (`ChoiceField`), semaine future (lundi) |
| `web_django/fraude/views.py` | Appelle l'API avec `timeout=5`, clé côté serveur, enregistre l'historique, message d'erreur si l'API est indisponible | **R**. **Le mode hors ligne manque** (afficher la dernière commande conseillée et sa date) : à ajouter |
| `web_django/fraude/templates/fraude/verifier.html` | Gabarit : formulaire, verdict, version, référence | **R** : prévision, règle des 4 semaines à côté, version du modèle, `id_requete` |
| `web_django/fraude/admin.py` | Liste de l'historique avec filtre | **R** |
| `web_django/fraude/tests.py` | **Vide** | À écrire : formulaire invalide → aucun appel à l'API, API arrêtée → mode hors ligne |
| `web_django/historique.py` | Affiche l'historique dans le terminal | **R** |
| `web_django/db.sqlite3` | Base des TP | — (jamais versionnée) |
| `web_flask/` | Site Flask avec le modèle chargé dans le site | — (le projet utilise Django) |
| `essai_web.py` | Remplit le formulaire Django (jeton CSRF) et extrait le message | **R** : traces texte des tests de l'interface |
| `muet.py` | Faux serveur qui ne répond jamais (test du délai d'attente) | **R** : démontrer `timeout=5` et le mode hors ligne |
| `app_mobile/` (React Native, Expo) | `App.js` (4 états : saisie, chargement, résultat, erreur), `src/service.js` (délai 8 s, messages selon 401/422/429), `src/config.js` | **R** si on prend l'option mobile. **`config.js` contient la clé `cle-app-mobile-tp11` en clair** : ne pas la recopier |
| `app_fraude/` (Flutter) | **Gabarit par défaut (compteur)**, jamais adapté | — |
| `README.md`, `bilan-tp11.md`, `compte-rendu-tp11.md`, `captures/` | Ports, contrat, plan de tests en 8 cas, traçabilité de l'`id_requete` (site → journal de l'API) | **R** : le plan de tests sert de modèle pour J3 |

---

## 12. Correspondance fraude → ventes (ce qui change partout)

| Élément | TP (fraude) | Projet 21 (ventes) |
|---|---|---|
| Tâche | Classification binaire | **Régression** (ventes d'une semaine, par magasin × rayon) |
| Données | `transactions.csv`, 5 000 lignes synthétiques | Favorita : `train.csv` (3 M lignes journalières) → environ 260 000 lignes hebdomadaires |
| Découpage | `train_test_split` au hasard, `random_state=42` | **Temporel** : 8 semaines de test, 8 de validation, aucun mélange |
| Métriques | F1, précision, rappel, AUC | **WMAPE** (principale), biais, **coût en MAD** |
| Référence | Aucune (forêt manuelle) | **Règle des 4 semaines** (WMAPE ≈ 8,6 %, à recalculer) |
| Seuil de validation | `seuil_f1: 0.82` | `seuil_wmape` (critère : ≤ 7,3 %), coût −10 %, pas pire sur les rayons périssables |
| Cas test | Mme Benali (1800, 30, 4, 1) | Un magasin × rayon × semaine fixé |
| Nom au registre | `fraude`, `fraude-flaml`, `fraude-h2o` | `ventes`, `ventes-flaml`, `ventes-h2o` |
| Alias | `production`, `staging` | **`champion`** (et `challenger`) |
| Remote DVC | `C:\dvcstore` | `C:\dvcstore-ventes` |
| Routes de l'API | `/v1/predict`, `/v1/model-info` | Les mêmes, plus **`/v1/predict_magasin`** (les 33 rayons d'un magasin) |
| Ports | API 8010 / 8443, Django 8080 | **API 8001, Django 8010** |
| Surveillance | Aucune (Node-RED surveille seulement la disponibilité) | **PSI + WMAPE hebdomadaire** dans Prefect, alerte POST vers Node-RED |
| Équité | Groupe A/B fictif | Groupes réels : périssable / non périssable, type de magasin |

---

## 13. Ce qui manque ou pose problème

### Documents
1. **`docs/tp/` n'existe pas** : les sujets des TP ne sont pas dans le dépôt. `CLAUDE.md` cite `docs/TP10-...pdf` et `docs/TP11-...pdf`, absents eux aussi. Seul `docs/40-mini-projets-MLOps.docx` est présent. Les conventions sont donc reprises du **code** des TP, pas des énoncés. → *Ajouter les PDF si vous les avez.*
2. **TP5** : `CLAUDE.md` parle de KNIME, les fichiers sont des workflows **Orange**.

### À écrire de zéro (aucun équivalent dans `C:\Users\ASUS\tp-mlops\`)
3. Le **calcul de dérive PSI** et le **WMAPE hebdomadaire** (surveillance).
4. Le **déploiement Prefect planifié** (cron hebdomadaire) et la preuve d'au moins 3 cycles.
5. Le **nœud Node-RED `http in`** qui reçoit le POST d'alerte de dérive.
6. La **génération des certificats trustme**.
7. La **configuration kind** et le script du rolling update et du `rollout undo`.
8. Le **mode hors ligne** de Django, ainsi que ses **tests** (`tests.py` est vide).
9. Les **tests 401 et 429** (absents de `tests/test_api.py`), le test « magasin fermé → 0 » et la route `/v1/predict_magasin`.
10. Un **`requirements.txt` figé à la racine** (exigé par le socle) : les TP n'ont que des `requirements.txt` partiels pour les API.
11. Les **traces de `dvc exp run` / `dvc exp show`**.
12. Le **calcul du gain en MAD** et son analyse de sensibilité : il n'y a aucune notion de coût dans les TP.

### Incomplet dans les TP
13. `reports/tp6_comparaison.md` (`F1_FLAML`, `TAILLE_H2O`) et `reports/tp8_synthese.md` (`A_MESURER`) contiennent des valeurs non remplies.
14. L'application **Flutter** n'est que le gabarit par défaut. Seule l'application **React Native** est faite (option mobile).
15. Plusieurs chemins sont écrits en dur (`C:\Users\ASUS\tp-mlops` dans `demo.ps1`), ainsi que l'identifiant du déploiement Prefect dans `flows.json`, un nom d'auteur dans `train_complet.py` et dans `MODEL_CARD.md`, et la version `1.0.0` dans l'API. Tout cela est à paramétrer.

### Secrets présents dans `C:\Users\ASUS\tp-mlops\` (à ne jamais recopier ; on générera de nouvelles valeurs)
| Où | Quoi |
|---|---|
| `tp11-projet/web_django/banque/settings.py` | `SECRET_KEY = 'django-insecure-…'` écrit en dur, `DEBUG = True` |
| `tp11-projet/app_mobile/src/config.js`, `tp11-projet/README.md` | Clé d'API `cle-app-mobile-tp11` en clair |
| `tp10-api/Dockerfile.mauvais`, `tp10-api/captures/` | Clé `k3y-ex3mple-2026` (contre-exemple pédagogique) |
| `tp10-api/api/brouillon.py` | Clé `admin` (contre-exemple) |
| `tp10-api/.env`, `tp11-projet/api/.env` | Clés d'API des TP (contenu non lu) |
| `tp10-api/certs/` | `server.key`, `server.pem`, `client.pem` (certificats trustme) |

Aucun de ces fichiers n'est recopié : le projet génère sa propre clé d'API, sa propre `SECRET_KEY` Django et ses propres certificats.

---

## 14. Plan de reprise par jalon

| Jalon | Fichiers de `C:\Users\ASUS\tp-mlops\` repris (copier puis adapter) |
|---|---|
| **J1** | `.gitignore`, `.dvc/config` (remote `C:\dvcstore-ventes`), `params.yaml`, `dvc.yaml` (étapes `prepare`, `baseline`), `src/preparer.py` → `src/prepare.py`, `src/evaluer.py` → `src/baseline.py` (WMAPE, biais, MAD) |
| **J2** | `src/entrainer.py` + `src/train_complet.py` → `src/train.py` ; `src/evaluer.py` → `src/evaluate.py` ; seuil de `pipeline.py` ; `run_tp1.ps1` (≥ 15 exécutions) ; `src/flaml_automl.py`, `src/h2o_automl.py` ; `register.py`, `src/promouvoir.py`, `rollback3.py` (alias `champion`) ; `reports/tp6_comparaison.md` (grille) |
| **J3** | `tp11-projet/api/api/main.py` (+ `tp10-api/api/main_securisee.py`) → `api/api/main.py` ; `tp10-api/tests/test_api.py`, `tests/charge.py`, `appel.py` ; `tp10-api/Dockerfile`, `.dockerignore` ; `verifier_cors.py` ; `web_django/` en entier (renommé) ; `essai_web.py`, `muet.py` |
| **J4** | `flow_mlops.py` + `src/flow_xai.py` → flow hebdomadaire ; `nodered/flows.json` (motif catch → journal) ; `src/xai_*.py`, `src/equite.py`, `src/journaliser.py`, `MODEL_CARD.md` ; `fraude-api/k8s/*`, `fraude-api/api/client.py` (kind, `rollout undo`) ; `demo.ps1` |
