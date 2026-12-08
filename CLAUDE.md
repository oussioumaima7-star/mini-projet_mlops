# Projet 21 — Prévision des ventes par magasin et par rayon (MLOps, EMSI)

Projet de semestre du module « Déploiement d'applications intelligentes »
(Dr. El Mehdi EL GRAOUI, EMSI, 2026-2027), réalisé en binôme.
Le sujet complet est dans `docs/40-mini-projets-MLOps.docx` (projet 21, socle commun, jalons, barème, annexes).

**La note porte sur la chaîne MLOps complète, pas sur la qualité du modèle** : un modèle moyen mais
versionné, servi, testé et surveillé vaut mieux qu'un excellent modèle resté dans un notebook.

## Le sujet 21
- Contexte : une enseigne passe ses commandes chaque semaine. Une prévision trop basse provoque des ruptures, une prévision trop haute des invendus périssables.
- Exigence propre au sujet : un **réentraînement hebdomadaire automatisé et démontré**.
- Le rapport chiffre **en dirhams** le gain par rapport à la règle actuelle (« commander la moyenne des 4 dernières semaines »).
- Piège annoncé : les jours de fermeture et les promotions faussent tout et doivent être traités explicitement.

## Environnement
- Windows, PowerShell, VS Code, `.venv`. Toutes les commandes doivent être en **syntaxe PowerShell**, jamais en bash.
- MLflow : `mlflow server --host 127.0.0.1 --port 5000 --workers 1` (`--workers 1` est obligatoire sous Windows).
- Ports déjà utilisés sur la machine : MLflow 5000, Prefect 4200, Node-RED 1880, H2O 54321. Airflow et Airbyte peuvent occuper 8000 et 8080. Les ports Expo (8081) et Flutter web (8082) viennent du TP11. Le projet utilise donc **8001 pour l'API** et **8010 pour le site Django**.
- Remote DVC : `C:\dvcstore-ventes`.
- H2O sous Windows n'a pas XGBoost : utiliser le meilleur GBM à la place.

## Outils à utiliser (ceux des TP du module)
| Exigence | Outil |
|---|---|
| Versionnement des données, pipeline | DVC (`dvc.yaml`, `params.yaml`, `dvc exp`, remote local) |
| Expérimentations, registre | MLflow (au moins 15 exécutions, registre, alias `champion`, retour arrière) |
| AutoML | FLAML et H2O AutoML, comparés à la règle actuelle |
| Réentraînement hebdomadaire | Prefect (flow planifié avec un cron) |
| Alerte de dérive | Node-RED (reçoit un POST HTTP) |
| Explicabilité, équité | SHAP, LIME, Fairlearn (`MetricFrame`) ; `MODEL_CARD.md` journalisé dans MLflow |
| Conteneur, déploiement | Docker (Dockerfile ordonné pour le cache), kind (`rollout undo`) |
| API | FastAPI, sur le modèle du TP10 (voir ci-dessous) |
| Interface | Django, qui appelle l'API et garde l'historique (TP11). L'application mobile Flutter ou React Native est en option. |
| Surveillance | PSI + WMAPE hebdomadaire, calculés par une tâche Prefect |

Les sujets des TP sont dans `docs/` : reprendre leur structure et leurs conventions plutôt que d'en inventer d'autres.

### Code déjà écrit pendant les TP 1 à 11 : à réutiliser
Le binôme a fait les 11 TP du module sur un jeu de détection de fraude (`data/transactions.csv`, cas test « Mme Benali »).
Tout leur travail est dans **`C:\Users\ASUS\tp-mlops\`** (hors du dépôt), accessible en **lecture seule** via `.claude/settings.json`.
Ne jamais modifier, déplacer ni supprimer quoi que ce soit dans ce dossier : c'est le travail rendu des TP.
L'inventaire de ce qui est réutilisé est dans `docs/INVENTAIRE_TP.md`. Les sujets des TP, s'ils sont présents, sont dans `docs/tp/`.

| TP | Contenu | Sert au projet pour |
|---|---|---|
| TP1 | MLflow (tracking, registre, alias), premier `dvc add` | J1 et J2 : journalisation des exécutions |
| TP2 | Pipeline en 3 étapes, `params.yaml`, seuil de validation, `MLproject` | J2 : structure du pipeline, refus d'un modèle sous le seuil |
| TP3 | Registre, alias, **retour arrière**, service HTTP | J2 et J4 : promotion `champion` et retour arrière |
| TP4 | DVC : `dvc.yaml`, `dvc exp`, remote, clone et pull | J1 et J2 : pipeline rejouable, démonstration du cache |
| TP5 | KNIME | Facultatif : exploration visuelle |
| TP6 | H2O AutoML et FLAML, services de modèles | J2 : AutoML comparé à la référence |
| TP7 | Prefect et Node-RED | J4 : flow hebdomadaire, alerte de dérive |
| TP8 | SHAP, LIME, PDP, Fairlearn, EBM, `MODEL_CARD.md`, Orange | J4 : explicabilité, équité, fiche modèle |
| TP9 | Docker (image ordonnée pour le cache), Kubernetes kind, rolling update, `rollout undo` | J3 et J4 : image, retour arrière démontré |
| TP10 | API FastAPI sécurisée (`tp10-api/`), tests, charge, Dockerfile non root | J3 : l'API |
| TP11 | CORS, site Flask et Django (`tp11-projet/`), application mobile | J3 : l'interface |

**Première tâche, avant tout code (faite) :** parcourir `C:\Users\ASUS\tp-mlops\` et écrire `docs/INVENTAIRE_TP.md`. Pour chaque TP, lister les fichiers réellement présents, ce qu'ils font, et ce qu'on réutilisera dans le projet 21. Signaler ce qui manque.

Méthode : **copier puis adapter**, ne pas réécrire de zéro.
- Remplacer la fraude par les ventes : les variables, la cible (une régression, plus une classification), les métriques (WMAPE et coût en MAD au lieu du F1), et les schémas de l'API.
- Garder les conventions des TP : noms des scripts, structure des dossiers, style des commandes PowerShell, sécurité, journal, tests, Dockerfile, structure Django.
- Indiquer en commentaire, en tête de chaque fichier adapté, le TP d'origine. Exemple : `# adapte de tp-mlops/tp10-api/api/main_securisee.py (TP10)`.
- Ne jamais modifier `C:\Users\ASUS\tp-mlops\`.
- Ne jamais recopier dans le dépôt un `.env`, une clé, un certificat ou un `SECRET_KEY` venant des TP : générer de nouveaux secrets.

### API : conventions du TP10 (`docs/TP10-...pdf`)
L'API se construit en six étapes :
1. le modèle est chargé **une seule fois** au démarrage, ici `models:/ventes@champion` depuis MLflow ;
2. un schéma d'entrée Pydantic avec des bornes : magasin parmi les 54, rayon parmi les 33, promo ≥ 0, semaine future ;
3. un schéma de sortie : prévision, `version_modele`, `id_requete` ;
4. des routes versionnées : `/v1/predict`, `/v1/predict_magasin` (les 33 rayons d'un magasin) et `/v1/model-info` ;
5. un journal (`logging`) de chaque prédiction : id, version, durée en ms, **sans les données d'entrée** ;
6. des tests pytest : cas valide, 422, 401, 429, magasin fermé → 0.

Sécurité, comme au TP10 :
- HTTPS avec trustme ;
- une clé d'API lue dans `.env` (jamais dans le code ni dans le Dockerfile) ;
- une limite de débit par clé (`LIMITE_PAR_MINUTE`, réponse 429) ;
- des erreurs discrètes : pas de trace Python renvoyée au client ;
- une image Docker qui tourne avec un utilisateur **non root**, lancée avec `--env-file .env`.

Latence : utiliser le script de charge du TP10, qui donne la médiane et le p95 avec 1 client puis 20 clients. Comparer 1 processus et plusieurs (`--workers`), puis reporter les résultats dans le README.

### Interface : conventions du TP11 (`docs/TP11-...pdf`)
- CORS : les origines autorisées sont lues dans `.env` (`ORIGINES_WEB`) et vérifiées par un script.
- **Site Django**, utilisé par le chef de rayon. Il appelle l'API (la clé reste côté serveur), et contient un modèle de données, un formulaire avec des bornes, une vue, un gabarit, des adresses et l'administration.
  - Il garde l'**historique des commandes conseillées** : magasin, semaine, rayon, prévision, version du modèle, `id_requete`. Cet historique sera comparé aux ventes réelles pour la surveillance de performance.
  - Il affiche la version du modèle, et la règle des 4 semaines à côté de la prévision.
- Erreurs : un `timeout=5` sur l'appel à l'API. Si l'API ne répond pas, le site affiche un message clair et la dernière commande conseillée de l'historique, avec sa date : c'est le mode hors ligne. Les données invalides sont refusées par le formulaire, sans appeler l'API.
- Traçabilité de bout en bout : l'`id_requete` affiché dans le site se retrouve dans le journal de l'API.
- Option mobile (Flutter ou React Native, TP11 partie C) : un écran à quatre états (saisie, chargement, résultat, erreur), avec un délai d'attente.

## Données (Kaggle « Store Sales — Time Series Forecasting », Favorita)
Elles sont dans `data/raw/` : `train.csv` (116 Mo, 3 000 888 lignes), `stores.csv`, `holidays_events.csv`, `oil.csv`, `transactions.csv`.
Ne jamais lire `train.csv` en entier dans le contexte : utiliser pandas.
`test.csv` et `sample_submission.csv` ne servent à rien, car ils ne contiennent pas les ventes réelles.

### Pièges déjà constatés (à vérifier puis à traiter explicitement)
- `onpromotion` vaut 0 partout avant le 2014-04-01 : la donnée n'était pas enregistrée. On démarre au lundi 2014-04-07.
- `train.csv` finit le mardi 2017-08-15 : la dernière semaine complète finit le dimanche 2017-08-13.
- Un magasin dont tous les rayons sont à 0 un même jour est **fermé**. On compte environ 3 900 jours de ce type sur la période : 8 magasins ouverts en cours de route, les 1er janvier, des fermetures temporaires (le magasin 18 de septembre à novembre 2016). Ces jours sont retirés, et le nombre de jours ouverts est gardé comme variable.
- Le 25 décembre est absent du fichier (tous les magasins sont fermés).
- Un rayon à 0 pendant au moins 56 jours d'affilée dans un magasin ouvert n'est pas tenu, ou pas enregistré (environ 250 000 lignes ; PRODUCE est à 0 dans 68 % des lignes en 2013). Ces zéros ne sont pas une demande nulle : on les retire.
- Jours fériés : `Local` correspond à `stores.city`, `Regional` à `stores.state`, `National` à tous les magasins. Avec `transferred=True`, le jour n'est pas chômé. `Transfer` et `Bridge` sont des jours chômés. Il faut aussi traiter `Additional`, `Work Day`, `Event`, et le séisme d'avril 2016 (« Terremoto »).
- Pétrole : séries avec des trous, à compléter avec la valeur de la veille.

## Choix de cadrage déjà faits
- Maille : **semaine du lundi au dimanche**, par magasin × rayon (environ 260 000 lignes, environ 1 730 séries). Horizon : 1 semaine.
- Pas de fuite : les lags sont d'au moins 1 semaine, et le découpage est **temporel** uniquement (8 semaines de test, 8 de validation).
- Métriques : WMAPE (principale), biais, coût en MAD. Hypothèses de coût dans `params.yaml` : rupture 2 MAD par unité, invendu périssable 3 MAD par unité, invendu non périssable 0,3 MAD par unité. Les rayons périssables sont PRODUCE, DAIRY, MEATS, POULTRY, SEAFOOD, BREAD/BAKERY, DELI, EGGS et PREPARED FOODS.
- Référence attendue (règle des 4 semaines, test du 2017-06-19 au 2017-08-13) : WMAPE ≈ 8,6 %, biais ≈ +1,5 %. Recalculez ces valeurs plutôt que de les recopier.
- Critère de succès proposé : WMAPE ≤ 7,3 % (15 % de mieux), coût total réduit d'au moins 10 %, et pas pire que la règle sur les rayons périssables.

## Jalons
- **J0** : `docs/INVENTAIRE_TP.md` (voir plus haut).
- **J1 (S3)** : dépôt Git et DVC, données versionnées (`git tag v1-donnees`), `CADRAGE.md` chiffré, pipeline `prepare` → `baseline`.
- **J2 (S7)** : étapes DVC `features` → `train` → `evaluate`, au moins 15 exécutions MLflow, FLAML et H2O, modèle promu `champion`.
- **J3 (S11)** : API FastAPI sécurisée et testée (TP10), image Docker non root, site Django avec historique (TP11).
- **J4 (S14)** : flow Prefect hebdomadaire (au moins 3 cycles démontrés), dérive et alerte Node-RED, SHAP, LIME et Fairlearn, `MODEL_CARD.md`, gain en MAD avec analyse de sensibilité, README avec schéma d'architecture et **déclaration d'usage de l'IA**.

## Règles de travail
- Avancer **étape par étape**. Avant chaque étape, expliquer en français ce qu'on fait et **pourquoi** : le binôme doit pouvoir répondre au jury sur n'importe quelle ligne du dépôt.
- Toujours passer par `dvc repro`, ne jamais lancer les scripts du pipeline à la main.
- Faire un commit à la fin de chaque étape, avec un message clair. L'historique Git est noté.
- Ne jamais versionner dans Git les données, `.env`, les modèles ou `mlruns/`.
- Demander avant toute suppression de fichier, et avant tout `git reset` ou `git push --force`.
- Après chaque étape, donner les chiffres obtenus et les comparer aux valeurs attendues ci-dessus.
