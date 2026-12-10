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

## Lancer le projet (PowerShell)

```powershell
.venv\Scripts\Activate.ps1
mlflow server --host 127.0.0.1 --port 5000 --workers 1 --backend-store-uri sqlite:///mlflow.db --default-artifact-root ./mlartifacts
dvc pull                       # données et sorties du pipeline, depuis C:\dvcstore-ventes
dvc repro                      # rejoue uniquement les étapes dont les entrées ont changé
```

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
