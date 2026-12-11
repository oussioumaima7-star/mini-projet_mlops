# Projet 21 — Prévision des ventes par magasin et par rayon

Projet MLOps du module « Déploiement d'applications intelligentes » (EMSI, 2026-2027), réalisé en binôme.
Une enseigne passe ses commandes chaque semaine. Si la prévision est trop basse, le rayon est en rupture ; si elle est trop haute, les produits périssables finissent invendus.
Le projet remplace la règle actuelle (« commander la moyenne des 4 dernières semaines ») par un modèle. Ce modèle est versionné, servi par une API, utilisé depuis un site web, puis réentraîné et surveillé chaque semaine.

Données : Kaggle *Store Sales — Time Series Forecasting* (Favorita), 54 magasins × 33 rayons, maille hebdomadaire.
Le cadrage chiffré est dans [CADRAGE.md](CADRAGE.md), et la réutilisation des TP dans [docs/INVENTAIRE_TP.md](docs/INVENTAIRE_TP.md).

## Résultats (test : 8 semaines, du 2017-06-19 au 2017-08-13)

| | Règle des 4 semaines | Champion (v7) |
|---|---|---|
| WMAPE (prévision) | 8,63 % | **6,89 %** (objectif ≤ 7,3 %) |
| Biais | +1,46 % | −2,02 % |
| Coût des commandes | 5 857 726 MAD | **3 891 714 MAD** (−33,6 %, soit 1 966 012 MAD) |
| WMAPE, rayons périssables | 6,01 % | **4,46 %** |

Le champion est un modèle LightGBM. Il prévoit le rapport ventes / (moyenne des 4 dernières semaines + 1) avec une perte Tweedie. La commande conseillée vaut prévision × (1 + k) :
- k = 0 pour les rayons périssables ;
- k = +0,17 pour les autres.

Les deux valeurs de k ont été choisies sur la validation pour minimiser le coût. Le détail, avec FLAML et H2O AutoML, est dans [reports/comparaison_automl.md](reports/comparaison_automl.md).

## Organisation du dépôt

| Dossier | Contenu | Jalon |
|---|---|---|
| `src/`, `dvc.yaml`, `params.yaml` | Pipeline DVC `prepare → baseline → features → train → evaluate`, journalisé dans MLflow | J1, J2 |
| `src/flaml_automl.py`, `src/h2o_automl.py`, `src/promouvoir.py`, `src/retour_arriere.py` | AutoML, promotion de l'alias `champion`, retour arrière | J2 |
| `api/` | API FastAPI sécurisée, tests, image Docker | J3 |
| `web/` | Site Django du chef de rayon, avec l'historique des commandes conseillées | J3 |
| `mobile/app_ventes/` | Application Flutter (option du TP11) : un écran à quatre états | J3, option |
| `render.yaml`, `docs/MISE_EN_LIGNE.md` | Préparation de la mise en ligne de l'API et du tableau de bord | bonus |

## Lancer le projet (PowerShell)

Sur le poste du binôme, les données et les sorties du pipeline sont dans le remote DVC local :

```powershell
.venv\Scripts\Activate.ps1
mlflow server --host 127.0.0.1 --port 5000 --workers 1 --backend-store-uri sqlite:///mlflow.db --default-artifact-root ./mlartifacts
dvc pull                       # donnees et sorties du pipeline, depuis C:\dvcstore-ventes
dvc repro                      # rejoue uniquement les etapes dont les entrees ont change
```

### Rejouer depuis zéro (poste de l'enseignant)

Le remote DVC est un dossier local (`C:\dvcstore-ventes`), donc `dvc pull` ne marche que sur le poste du binôme. Ailleurs, on retélécharge les données brutes. `data/raw.dvc` garde leur empreinte md5, ce qui permet à DVC de vérifier qu'il s'agit exactement des mêmes fichiers.

```powershell
git clone https://github.com/oussioumaima7-star/mini-projet_mlops.git ; cd mini-projet_mlops
py -3.12 -m venv .venv ; .venv\Scripts\Activate.ps1
pip install -r requirements-lock.txt          # environnement fige (Python 3.12)
# donnees Kaggle "Store Sales - Time Series Forecasting" (compte Kaggle et regles de la competition acceptees)
kaggle competitions download -c store-sales-time-series-forecasting -p data/raw
Expand-Archive data/raw/store-sales-time-series-forecasting.zip data/raw ; Remove-Item data/raw/*.zip
dvc status data/raw.dvc                      # "up to date" : ce sont bien les memes fichiers que ceux du projet
mlflow server --host 127.0.0.1 --port 5000 --workers 1 --backend-store-uri sqlite:///mlflow.db --default-artifact-root ./mlartifacts
dvc repro                                    # prepare -> baseline -> features -> train -> evaluate -> sensibilite
dvc metrics show                             # WMAPE test 6,89 % ; cout 3 891 714 MAD contre 5 857 726 pour la regle
```

Sans serveur MLflow, on peut aussi rediriger les exécutions vers un simple fichier SQLite :
`$env:MLFLOW_TRACKING_URI = "sqlite:///$($PWD.Path.Replace('\','/'))/mlflow.db"` avant `dvc repro`.

**Vérifié le 2026-12-11** sur un clone neuf du dépôt, avec un environnement neuf créé depuis `requirements-lock.txt`, les données Kaggle et MLflow en SQLite :
- `dvc status data/raw.dvc` confirme que les données sont les mêmes ;
- `dvc repro` passe en entier, en **2 minutes** ;
- on retrouve **exactement** les chiffres du dépôt : WMAPE test 6,89 %, coût 3 891 714 MAD contre 5 857 726 MAD, gain de 1 966 012 MAD, modèle accepté, et la même analyse de sensibilité.

Cet essai a révélé que des fins de ligne différentes (CRLF/LF) faisaient passer les scripts pour modifiés dans un clone. C'est corrigé par `.gitattributes`. Un second `dvc repro`, sans changement, ne relance rien : c'est le cache.

## J3 — Service

### API FastAPI (`api/`, d'après le TP10)

Les six étapes du TP10 :
1. Le modèle `models:/ventes@champion` est chargé une seule fois, au démarrage.
2. Le schéma d'entrée a des bornes : magasin de 1 à 54, un des 33 rayons, promo ≥ 0, jours d'ouverture de 0 à 7. Il n'accepte que la semaine à prévoir (horizon d'une semaine).
3. La sortie contient la prévision, la commande conseillée, la règle des 4 semaines, la promo utilisée, `version_modele` et `id_requete`.
4. Les routes sont versionnées : `POST /v1/predict` (un rayon), `POST /v1/predict_magasin` (tous les rayons d'un magasin), `GET /v1/model-info` et `GET /health`.
5. Chaque prédiction est journalisée avec son identifiant, la version et la durée, **sans les données d'entrée**.
6. 24 tests pytest : cas valide, 422, 401, 429, magasin fermé → 0, rayon non tenu → 404, erreur discrète 500 et CORS.

Sécurité :
- HTTPS avec des certificats trustme ;
- clé `X-API-Key` lue dans `api/.env`, jamais dans le code ;
- limite de débit par clé, avec une réponse 429 ;
- erreurs 500 sans trace Python ;
- CORS limité à `ORIGINES_WEB`.

Deux choix propres aux ventes :
- **Promo absente** : si `promo` n'est pas fourni, l'API reprend la promotion de la semaine passée. Sans ce défaut, un rayon souvent en promotion serait prévu trop bas. Par exemple, pour DAIRY au magasin 44, on obtient 11 087 unités avec `promo=0`, contre 18 600 avec la promotion habituelle ; la règle des 4 semaines donne 17 623.
- **Magasin fermé** : avec `jours_ouverts=0`, la prévision vaut 0. Les jours de fermeture ont été retirés de l'apprentissage (voir CADRAGE.md) : le modèle n'a jamais vu de semaine fermée et ne doit donc pas l'extrapoler.

```powershell
cd api
Copy-Item .env.exemple .env      # puis y mettre de nouvelles cles (secrets.token_urlsafe(32))
python generer_certs.py          # certs/ : autorite de test, certificat et cle du serveur
python exporter_modele.py        # copie du champion dans models/ (pour Docker et les tests)
python -m pytest -q              # 24 tests
uvicorn api.main:app --host 127.0.0.1 --port 8001 --env-file .env --ssl-keyfile certs/server.key --ssl-certfile certs/server.pem
python appel.py                  # un appel HTTPS avec la cle
python verifier_cors.py          # 8081 et 8082 autorisees, une origine inconnue refusee
```

### Latence (`api/mesurer_latence.ps1`, script de charge du TP10)

Mesures en HTTPS sur le poste de développement, après une série de chauffe non comptée.

| Configuration | Débit | Médiane | p95 |
|---|---|---|---|
| 1 processus, 1 client, `/v1/predict` | 54 req/s | 16,4 ms | 26,4 ms |
| 1 processus, 20 clients, `/v1/predict` | 94 req/s | 219,6 ms | 264,4 ms |
| 1 processus, 1 client, `/v1/predict_magasin` (32 rayons) | 46 req/s | 19,1 ms | 31,5 ms |
| 2 processus, 1 client, `/v1/predict` | 52 req/s | 16,7 ms | 27,1 ms |
| 2 processus, 20 clients, `/v1/predict` | 92 req/s | 219,0 ms | 273,7 ms |
| 2 processus, 1 client, `/v1/predict_magasin` | 44 req/s | 22,7 ms | 29,7 ms |

Lecture des résultats :
- **Un second processus n'apporte rien ici**, alors qu'il multipliait le débit par 1,7 au TP10. Avec 1 processus, FastAPI exécute déjà les routes synchrones dans un pool de threads. Pendant `predict`, LightGBM libère le GIL et calcule sur tous les cœurs (OpenMP). Le CPU est donc déjà saturé avec un seul processus, et un second ne fait que lui disputer les cœurs. Au TP10, le modèle scikit-learn restait sous le GIL : seul un second processus permettait de paralléliser.
- Avec 20 clients, la médiane d'environ 220 ms vient surtout de l'attente : 20 requêtes en parallèle pour un débit plafonné à environ 92 req/s, soit à peu près 20 / 92 s. Le calcul lui-même prend de 15 à 20 ms.
- `predict_magasin` calcule 32 rayons pour presque le même prix qu'un seul. Le site l'utilise pour la commande d'un magasin entier.
- Une première mesure sans chauffe montrait 1 processus 3 fois plus lent (45 ms, 23 req/s) : c'était le coût des premiers appels, pas une différence d'architecture. D'où la chauffe ajoutée au script.

### Image Docker (`api/Dockerfile`, d'après les TP9 et TP10)

L'image sert la copie exportée du champion (`api/models/`, `MODELE_SOURCE=dossier`) et ne dépend donc pas du serveur MLflow.

- **Ordre des couches** : système, puis `requirements.txt` et `pip install`, puis le modèle, puis le code. Un changement de code ou de modèle ne relance pas l'installation : une reconstruction sans changement prend 8,4 s (7 couches en cache).
- **Utilisateur non root** : `docker exec ventes-api id` donne `uid=1000(app)`.
- **Aucun secret dans l'image** : `.env` et `certs/` sont exclus par `.dockerignore`. La clé arrive par `--env-file .env`, et les certificats sont montés en lecture seule.
- **Contrôle** : les mêmes prévisions qu'en local (GROCERY I, magasin 44 : 67 290,4). Le site Django branché sur le conteneur fonctionne, et ses références se retrouvent dans `docker logs`.
- **Réseau lent** : un premier `pip install` a échoué deux fois, d'abord sur un délai dépassé pour l'index de pydantic-core, puis sur un fichier tronqué rejeté par le contrôle sha256. Le Dockerfile allonge donc le délai et utilise un cache pip de BuildKit (`RUN --mount=type=cache`), qui garde les téléchargements d'un essai à l'autre sans entrer dans l'image. L'essai suivant a pris 6 minutes au lieu de plusieurs heures.
- **Taille** : 1,06 Go, à cause de LightGBM, scikit-learn, scipy, pandas et pyarrow. On utilise `mlflow-skinny` plutôt que `mlflow`, ce qui évite le serveur et l'interface.

```powershell
cd api
python exporter_modele.py                 # models/ : copie du champion (version, k, semaine a prevoir)
docker build -t ventes-api:v7 .
docker run -d --name ventes-api -p 8001:8001 --env-file .env -v "${PWD}/certs:/app/certs:ro" ventes-api:v7
docker exec ventes-api id                 # uid=1000(app) : pas root
python appel.py POST https://127.0.0.1:8001/v1/predict
```

### Site Django (`web/`, d'après le TP11)

C'est la page du chef de rayon. Il saisit un magasin, un rayon (ou tous les rayons), la semaine, la promotion (facultative) et les jours d'ouverture. La page affiche :
- la commande conseillée, à côté de la règle des 4 semaines, avec l'écart entre les deux ;
- la version du modèle ;
- la référence `id_requete`.

Fonctionnement :
- Le site appelle l'API **côté serveur** : la clé ne parvient jamais au navigateur. L'appel est en HTTPS, avec un certificat vérifié et `timeout=5`.
- Une saisie hors bornes (magasin 99, promo négative, date qui n'est pas un lundi…) est refusée par le formulaire, **sans appel à l'API**.
- Chaque ligne conseillée est enregistrée dans `CommandeConseillee` : magasin, semaine, rayon, promo, prévision, commande, règle, version et `id_requete`. L'historique se consulte sur `/historique/` et dans l'administration. Au J4, il sera comparé aux ventes réelles.
- **Mode hors ligne** : si l'API ne répond pas, le site affiche « Service de prévision indisponible », puis la dernière commande conseillée pour ce choix, avec sa date et sa référence.
- **Traçabilité** : la référence affichée par le site, par exemple `8ad65233`, se retrouve dans le journal de l'API (`prediction id=8ad65233 version=7 lignes=1 duree_ms=…`).

```powershell
cd web
python manage.py migrate
python manage.py test                                  # 8 tests (l'API y est simulee)
python manage.py runserver 127.0.0.1:8010 --insecure   # --insecure : styles de l'administration avec DEBUG=0
```

### Application mobile (`mobile/app_ventes/`, Flutter, d'après le TP11 partie C)

C'est l'option mobile du sujet. L'application tient en un écran à quatre états :

- **saisie** : magasin, rayon, promotion facultative, jours d'ouverture ;
- **chargement** ;
- **résultat** : commande conseillée, prévision, règle des 4 semaines, version, `id_requete` ;
- **erreur** : un message clair pour 401, 404, 422, 429, 500, une API arrêtée, ou une API sans réponse après 10 s.

Elle appelle `/v1/predict`. La couche service, le délai d'attente et les messages viennent de l'application React Native du TP11. La clé n'est pas dans le code : elle est passée à la compilation (`--dart-define`) par `lancer_web.ps1`.

Résultats :

- `flutter analyze` ne trouve aucun problème ;
- `flutter test` passe 10 tests sur 10, avec un faux client HTTP ;
- contre la vraie API v18, DAIRY au magasin 44 donne une commande de 18 600,4 unités pour une règle de 17 623,2 ;
- la pré-vérification CORS depuis le port 8082 répond 200.

Limite : la clé compilée se retrouve dans l'application. Pour une vraie diffusion, celle-ci passerait par le site Django. Détails dans [mobile/app_ventes/README.md](mobile/app_ventes/README.md).

## J4 — Exploitation

### Architecture

```mermaid
flowchart LR
    subgraph Donnees["Données (DVC, remote C:\dvcstore-ventes)"]
        RAW[data/raw<br/>Favorita] --> PREP[prepare] --> FEAT[features] --> TRAIN[train] --> EVAL[evaluate]
        PREP --> BASE[baseline]
        EVAL --> SENS[sensibilite]
    end
    subgraph MLflow["MLflow (5000)"]
        RUNS[(exécutions<br/>ventes, surveillance,<br/>explicabilite)]
        REG[(registre ventes<br/>alias champion)]
    end
    TRAIN -- paramètres, tags --> RUNS
    EVAL -- métriques, modèle accepté --> REG
    subgraph Prefect["Prefect (4200) : chaque lundi 6 h"]
        FLOW[reentrainement-ventes] -->|dvc repro| PREP
        FLOW -->|WMAPE, PSI| SURV[surveillance]
        FLOW -->|promotion| REG
        FLOW -->|export| EXP[api/models]
    end
    SURV -- POST /alerte-derive --> NR[Node-RED (1880)<br/>alertes_derive.log]
    EXP --> IMG[image Docker<br/>ventes-api, non root]
    IMG --> K8S[kind : 2 pods<br/>rolling update, rollout undo]
    IMG --> API[API FastAPI HTTPS (8001)<br/>clé, 429, journal]
    WEB[Site Django (8010)<br/>chef de rayon, historique] -- HTTPS, X-API-Key, timeout 5 s --> API
```

### Réentraînement hebdomadaire (`flows/reentrainement.py`, d'après le TP7)

Chaque cycle, chaque lundi à 6 h (déploiement Prefect `hebdo`, cron `0 6 * * 1`), enchaîne les étapes suivantes :
1. Avancer `donnees.fin` au dernier dimanche reçu.
2. Lancer `dvc repro` : l'entraînement et l'évaluation tournent, et le modèle est enregistré au registre s'il est accepté.
3. Surveiller le **champion en service** sur la semaine reçue : WMAPE comparé à celui de la règle, et PSI des entrées et des prévisions par rapport aux 52 semaines précédentes.
4. Alerter Node-RED si le PSI dépasse 0,2, si le WMAPE dépasse 10 %, ou si le modèle fait pire que la règle.
5. Promouvoir le candidat s'il est accepté et que son coût ne dépasse pas celui du champion de plus de 1 %. Les deux coûts sont mesurés sur la même fenêtre de test, la plus récente.
6. Réexporter le modèle pour l'API, puis écrire une ligne dans `reports/surveillance.csv` et dans MLflow (`surveillance`).

Les données s'arrêtent au 2017-08-13. Chaque « lundi » est donc **simulé** : on livre une semaine de plus. Le cycle 0 (au 16 juillet, avec promotion forcée) remplace la v7 : celle-ci a vu des données jusqu'au 13 août et viendrait « du futur » pour les cycles de juillet. Les 4 cycles suivants sont exécutés **par le déploiement planifié** (`flows/demo_cycles.ps1`) :

| Ventes reçues jusqu'au | Champion en service | WMAPE de la semaine (règle) | PSI max | Alerte | Décision |
|---|---|---|---|---|---|
| 2017-07-16 (cycle 0) | v7 | 6,51 % (8,27 %) | 0,048 | — | v14 promue (mise en service) |
| 2017-07-23 | v14 | 7,00 % (8,00 %) | 0,103 (promo relative) | — | v15 promue (3,60 M contre 3,94 M MAD) |
| 2017-07-30 | v15 | **8,80 % (7,51 %)** | **0,169** (promo relative) | **pire que la règle → Node-RED** | v16 **gardée hors service** (3,72 M contre 3,67 M MAD) |
| 2017-08-06 | v15 | 8,56 % (9,79 %) | 0,053 | — | v17 promue |
| 2017-08-13 | v17 | 8,46 % (14,56 %) | 0,021 | — | v18 promue |

- Toutes les branches du flow ont été parcourues : promotion, refus d'un candidat plus cher, alerte reçue par Node-RED (`reports/alertes_derive.log`).
- Aucun PSI ne dépasse le seuil de 0,2. Mais celui de la **promotion relative** monte à 0,169 (zone « à surveiller », de 0,1 à 0,2) la semaine du 24 juillet, celle où le modèle a fait pire que la règle. Un plan promotionnel inhabituel explique la mauvaise semaine. Avec un seuil à 0,15, la dérive aurait été signalée en même temps que la perte de performance : c'est un réglage à discuter avec le métier.
- Au dernier cycle, les entrées (code, données, paramètres) étaient identiques à celles de la v7. DVC a donc **restauré l'entraînement depuis son cache** (`Stage 'train' is cached`) au lieu de le refaire : la v18 est exactement le modèle de la v7, avec le même coût, 3 891 714 MAD.

```powershell
prefect server start                                                         # 4200
node-red --userDir nodered/.userdir --port 1880 "$PWD\nodered\flows.json"    # 1880
python flows/reentrainement.py 2017-07-16 --forcer                           # cycle 0
.\flows\demo_cycles.ps1                                                      # deploiement planifie + 4 cycles
```

### Explicabilité, équité, fiche modèle (`src/expliquer.py`, d'après le TP8)

Le détail est dans [MODEL_CARD.md](MODEL_CARD.md), qui est aussi journalisée dans MLflow (`explicabilite`).

- **SHAP** : chaque contribution est un facteur qui multiplie la moyenne des 4 dernières semaines. La promotion a un effet croissant : de ×0,85 sans la promotion habituelle à ×1,4 avec 3 à 5 fois plus de promotion.
- **LIME** : l'explication est stable sur 5 graines et 2 tailles de voisinage.
- **Fairlearn** : le modèle bat la règle dans chaque groupe (périssables ou non, types de magasin A à E), sans creuser l'écart entre les groupes.

### Gain en dirhams et sensibilité (étape DVC `sensibilite`)

Les coûts unitaires sont ceux du cadrage : rupture 2 MAD, invendu périssable 3 MAD, invendu non périssable 0,3 MAD. Avec ces coûts, le modèle économise **1 966 012 MAD sur les 8 semaines de test, soit environ 12,8 M MAD par an**, c'est-à-dire 33,6 % du coût des commandes de la règle actuelle.

Les coûts sont des hypothèses. On fait donc varier chacun d'eux de ×0,5 à ×2, puis tous ensemble. La marge k est recalibrée sur la validation dans chaque scénario :

| Scénario | Gain contre la règle actuelle | Par an | Contre la règle + même marge k |
|---|---|---|---|
| Référence du cadrage | −33,6 % | 12,8 M MAD | −19,1 % |
| Rupture ×0,5 / ×2 | −37,1 % / −38,6 % | 10,0 / 23,2 M MAD | −19,7 % / −16,0 % |
| Invendu périssable ×0,5 / ×2 | −28,4 % / −44,4 % | 9,0 / 22,5 M MAD | −17,2 % / −20,0 % |
| Invendu non périssable ×0,5 / ×2 | −42,2 % / **−24,9 %** | 15,4 / 10,3 M MAD | −18,4 % / −18,9 % |
| Tous ×0,5 / tous ×2 | −33,6 % / −33,6 % | 6,4 / 25,6 M MAD | −19,1 % |
| Rupture ×0,5, invendus ×2 | −48,5 % | 20,9 M MAD | −18,8 % |
| Rupture ×2, invendus ×0,5 | −51,4 % | 26,7 M MAD | −17,0 % |

**Le gain reste positif dans les 11 scénarios**, de −24,9 % à −51,4 %. Même contre la règle corrigée de la même marge k, le modèle gagne de 16 % à 20 % : cette part revient à la prévision elle-même. Quand tous les coûts sont multipliés par un même facteur, le pourcentage ne change pas, puisque le coût est proportionnel : c'est un contrôle de cohérence.

### Déploiement kind, mise à jour progressive et retour arrière (`api/k8s/`, d'après le TP9)

- **Deux images**, qui ne diffèrent que par leur couche modèle (construites en 15 s grâce au cache) :
  - `ventes-api:v18`, le champion ;
  - `ventes-api:v16`, le candidat **refusé** par le flow du 30 juillet parce qu'il était plus cher.
- **Le scénario** : on déploie la v16 par erreur, on le constate avec `/v1/model-info`, puis `kubectl rollout undo` rétablit la v18.
- **Secrets** : la clé d'API (avec seulement les 3 variables utiles à l'API) et les certificats HTTPS sont des Secrets Kubernetes créés depuis `.env` et `certs/`. Aucun secret n'apparaît dans les manifestes.
- **Sécurité des pods** : `runAsNonRoot` est imposé, et `kubectl exec … -- id` donne `uid=1000(app)`.
- **Aucune interruption** : avec `maxUnavailable: 0`, `maxSurge: 1`, une `readinessProbe` HTTPS sur `/health` et un `preStop` de 5 s, aucune requête ne doit échouer.

Mesure : un client tourne **dans le cluster** (`client.yaml`) et interroge le Service une fois par seconde pendant toute la démonstration.

| Phase | Versions vues par le client |
|---|---|
| Avant la mise à jour | v18 |
| `set image` v16 (~28 s) | v18 et v16 en alternance |
| Après la mise à jour | v16 |
| `rollout undo` (~20 s) | v16 et v18 en alternance |
| Après le retour arrière | v18 |
| **Total** | **137 requêtes, 137 réponses 200, aucune erreur** |

```powershell
cd api
python exporter_modele.py --version 16 --sortie api/models_v16     # depuis la racine
docker build -t ventes-api:v18 . ; docker build --build-arg MODELES=models_v16 -t ventes-api:v16 .
kind create cluster --name ventes
kind load docker-image ventes-api:v18 ventes-api:v16 --name ventes
.\k8s\demo_rollout.ps1
kubectl --context=kind-ventes rollout history deployment/ventes-api
```

Le retour arrière existe à deux niveaux :
- **dans le registre MLflow** : `python src/retour_arriere.py` remet l'alias `champion` sur la version précédente (J2) ;
- **dans le déploiement** : `kubectl rollout undo` remet l'image précédente.

### Mise en ligne (bonus) et tableau de bord de surveillance

L'API sert une page publique, `/tableau-de-bord`. Elle affiche une ligne par cycle hebdomadaire :

- la WMAPE du modèle et celle de la règle ;
- le coût en MAD ;
- le PSI maximal ;
- les alertes ;
- la décision de promotion.

Le flow l'actualise à chaque export du champion.

La même image se lance en HTTPS (`TLS=1`, poste et kind) ou en HTTP derrière le HTTPS d'un hébergeur (`TLS=0`). En ligne, elle utilise 261 Mio de mémoire.

L'hébergeur retenu est Render, offre gratuite, avec l'image tirée de GitHub Container Registry. Le choix, la procédure et les limites sont dans [docs/MISE_EN_LIGNE.md](docs/MISE_EN_LIGNE.md). La publication se fait à la main, par le binôme.

## Déclaration d'usage de l'IA

Ce projet a été réalisé avec l'assistant de programmation **Claude Code** (Anthropic), utilisé dans VS Code.

- **Ce que l'assistant a fait** :
  - parcourir le code des TP 1 à 11 et en dresser l'inventaire (`docs/INVENTAIRE_TP.md`) ;
  - proposer puis écrire le code (pipeline DVC, modèle, API, site Django, flow Prefect, surveillance, explicabilité, manifestes Kubernetes), en adaptant les fichiers des TP, dont l'origine est indiquée en tête de chaque fichier ;
  - lancer les commandes, lire les résultats et rédiger la documentation (README, CADRAGE.md, MODEL_CARD.md, rapports).
- **Étapes où l'assistant a servi** (annexe B du sujet) :

  | Étape | Usage de l'assistant |
  |---|---|
  | J0, inventaire des TP | lecture du dossier des TP 1 à 11 et rédaction de `docs/INVENTAIRE_TP.md` |
  | J1, cadrage et données | exploration chiffrée (fermetures, rayons non tenus, promotions), `CADRAGE.md`, étapes `prepare` et `baseline` |
  | J2, pipeline et modèle | variables, modèle ratio, règle de commande, série de 16 expériences, FLAML et H2O, promotion et retour arrière |
  | J3, service | API FastAPI, tests, mesure de latence, Dockerfile, site Django, application Flutter |
  | J4, exploitation | flow Prefect, surveillance et alerte Node-RED, SHAP, LIME, Fairlearn, fiche modèle, sensibilité, kind |
  | Bonus en ligne | mesure de la mémoire, comparaison des hébergeurs, tableau de bord, configuration Render (la publication reste au binôme) |
  | Documentation | README, messages de commit, fiche de soutenance |

- **Ce que le binôme a fait** :
  - fixer le sujet, les contraintes et les règles de travail (`CLAUDE.md`) ;
  - valider chaque étape avant de passer à la suivante ;
  - vérifier les résultats, et s'approprier chaque choix pour pouvoir le défendre.
- **Contrôles** :
  - chaque chiffre du dépôt vient d'une exécution (sorties DVC, MLflow, Prefect, tests) et non de l'assistant ;
  - quand un résultat contredisait une affirmation (première mesure de latence sans chauffe, ou valeurs de PSI mal recopiées), la mesure a été refaite et le texte corrigé ;
  - tous les secrets ont été générés pour ce projet et ne sont pas versionnés.
- **Limites** : l'assistant peut se tromper. Les hypothèses métier, en particulier les coûts en MAD, restent à valider avec l'enseigne.
