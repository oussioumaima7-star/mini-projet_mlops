# Application mobile « Commande conseillée » (Flutter, option du TP11 partie C)

Un écran qui appelle `/v1/predict` de l'API. Il a quatre états :

- **saisie** : magasin, rayon, promotion facultative, jours d'ouverture ;
- **chargement** : bouton désactivé et indicateur ;
- **résultat** : commande conseillée, prévision, règle des 4 semaines et écart en %, version du modèle, `id_requete` ;
- **erreur** : un message clair pour 401, 404 (rayon non tenu), 422, 429, une erreur serveur, une API arrêtée ou une API muette après 10 s.

Les données invalides sont refusées par le formulaire, sans appeler l'API, comme dans le site Django.

## D'où vient le code

| Fichier | Origine |
|---|---|
| `lib/service.dart` | `tp-mlops/tp11-projet/app_mobile/src/service.js` : couche service, délai d'attente, message par code HTTP |
| `lib/config.dart` | `tp-mlops/tp11-projet/app_mobile/src/config.js`. Ici, l'adresse et la clé ne sont plus écrites dans le code (`--dart-define`). |
| `lib/main.dart` | `tp-mlops/tp11-projet/app_mobile/App.js`, porté en Flutter. Le projet Flutter du TP11 (`app_fraude`) était resté au gabarit du compteur. |
| `test/widget_test.dart` | Les cas de `app_mobile/essai.mjs`, en tests de widgets avec un faux client HTTP |
| `tool/essai.dart` | `app_mobile/essai.mjs` : la couche service contre la vraie API |

Flutter 3.50 : `package:flutter/material.dart` est déprécié, on importe `package:material_ui/material_ui.dart`, comme le gabarit du TP11.

## Lancer (PowerShell, depuis `mobile/app_ventes`)

```powershell
flutter pub get
flutter test                       # 10 tests, sans réseau
.\lancer_web.ps1                   # API locale + application dans Chrome (port 8082)
```

`lancer_web.ps1` fait trois choses :

1. il lit la clé dans `api/.env` ;
2. il lance l'image `ventes-api:v<champion>` en HTTP sur `127.0.0.1:8002` (`TLS=0`). Le navigateur refuserait en effet le certificat de test trustme de l'API sur le port 8001. Le conteneur n'écoute que sur la machine ;
3. il compile l'application avec `--dart-define`.

Pour l'API en ligne (bonus, [docs/MISE_EN_LIGNE.md](../../docs/MISE_EN_LIGNE.md)) :

```powershell
.\lancer_web.ps1 -Url https://ventes-api.onrender.com -Cle "<cle saisie dans Render>"
```

## Résultats

- `flutter analyze` : aucun problème.
- `flutter test` : **10 tests sur 10**, qui couvrent :
  - le résultat, avec la clé envoyée et la promotion absente quand le champ est vide ;
  - le chargement ;
  - la saisie invalide, sans appel à l'API ;
  - les erreurs 401, 404, 429 et 500 ;
  - le délai d'attente ;
  - l'API arrêtée ;
  - le magasin fermé.
- `dart run -DAPI_KEY=... tool/essai.dart`, contre l'image v18 :

| Cas | Ce qu'affiche l'application |
|---|---|
| DAIRY, magasin 44 | commande 18 600,4, règle 17 623,2, promo 180 (reprise de la semaine précédente), v18 |
| promo = 400 | commande 18 957,4 |
| 0 jour d'ouverture | magasin fermé, commande 0 |
| BABY CARE, magasin 1 | « Ce rayon n'est pas tenu dans ce magasin. » |
| mauvaise clé | « Application non autorisée. » |
| API arrêtée | « Pas de connexion au service. », en environ 2 s |

- CORS : la pré-vérification depuis `http://localhost:8082` répond 200. Depuis `http://localhost:9999`, elle répond 400.

## Limite, à dire au jury

La clé d'API est compilée dans l'application : elle se retrouve dans le JavaScript web, ou dans l'APK. C'est acceptable pour une démonstration, comme au TP11. Pour une vraie diffusion aux chefs de rayon, l'application appellerait le site Django, qui garde la clé côté serveur, au lieu d'appeler l'API directement. L'application n'a pas non plus de mode hors ligne, alors que le site Django en a un : elle affiche seulement l'erreur.
