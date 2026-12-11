# Mise en ligne de l'API (bonus)

Le sujet accorde deux points de bonus à *« un projet mis en production sur un service accessible en ligne
pendant toute la durée de la soutenance, avec un tableau de bord de surveillance à jour »*.
Ce document explique le choix de l'hébergeur, ce qui a été préparé dans le dépôt, et les étapes
à faire par le binôme. **Rien n'est publié tant que le binôme ne lance pas lui-même ces étapes.**

## 1. Ce qui est mis en ligne

- **L'API FastAPI**, c'est-à-dire la même image Docker que pour la démonstration kind (`api/Dockerfile`, utilisateur non root, modèle v18).
- **Le tableau de bord de surveillance**, à l'adresse `/tableau-de-bord`. C'est une page publique, sans clé, qui affiche une ligne par cycle du flow hebdomadaire :
  - la WMAPE du modèle et celle de la règle des 4 semaines ;
  - le biais ;
  - le coût en MAD ;
  - le PSI maximal ;
  - les alertes envoyées à Node-RED ;
  - la décision de promotion.
- **La documentation interactive** de FastAPI, à l'adresse `/docs`. Les routes `/v1/...` demandent la clé `X-API-Key`.

Le tableau de bord ne contient que des chiffres agrégés, et aucune donnée personnelle (voir la section *Conformité à la loi 09-08* de [MODEL_CARD.md](../MODEL_CARD.md)). Il est « à jour » au sens du sujet pour deux raisons :

- `api/exporter_modele.py` copie `reports/surveillance.csv` à côté du modèle ;
- le flow hebdomadaire appelle cet export à chaque promotion.

Chaque nouvelle image publiée porte donc le journal de surveillance de son cycle.

Le site Django reste sur le poste. Avec `API_URL` pointant vers l'API en ligne et `API_CA=systeme`, il appelle l'API hébergée. Sa base SQLite (l'historique) ne survivrait pas à l'offre gratuite, dont le disque est effacé à chaque redémarrage.

## 2. Mesures qui ont guidé le choix

| Mesure | Valeur | Comment |
|---|---|---|
| Taille de l'image | 1,06 Go | `docker images ventes-api` |
| Mémoire après 150 requêtes (dont `/v1/predict_magasin` à 5 clients) | **261 Mio** | `docker stats --no-stream` |
| Secrets dans l'image | aucun (seulement les autorités de certification publiques du système) | `find / -name .env -o -name '*.key' -o -name '*.pem'` dans le conteneur |

Un seul processus uvicorn tient donc dans 512 Mo de mémoire, avec une marge d'environ 250 Mo.

## 3. Comparaison des hébergeurs gratuits (vérifiée en décembre 2026)

| | Render (Free) | Hugging Face Spaces (CPU Basic) | Koyeb (Free) |
|---|---|---|---|
| Mémoire et CPU | 512 Mo, 0,1 CPU | 16 Go, 2 vCPU | 512 Mo, 0,1 vCPU |
| Veille | après 15 min sans requête, réveil en ~1 min | après 48 h | après 1 h |
| Image Docker déjà construite | oui (registre privé GHCR) | non : l'image est reconstruite depuis un dépôt Git du Space | oui |
| HTTPS | fourni (`*.onrender.com`) | fourni | fourni |
| Carte bancaire | non | non | possible empreinte de 29 $ |
| Risque | la veille (parée par `garder_eveille.ps1`) | depuis juillet 2026, des utilisateurs signalent que Docker et le CPU gratuit exigent l'abonnement PRO | carte demandée |

**Choix : Render.**

- C'est le seul hébergeur sans carte bancaire qui accepte notre image telle quelle, celle qui est déjà testée en local et dans kind.
- Hugging Face reconstruirait l'image depuis un dépôt. Il faudrait alors y pousser le modèle, ce qui contredit la règle « pas de modèle dans Git ».
- Sa gratuité Docker est aussi incertaine en ce moment.
- La veille de Render est le seul point faible. On la neutralise de deux façons :
  - pendant la soutenance, le service reçoit des requêtes en continu ;
  - `api/garder_eveille.ps1` interroge `/health` toutes les 5 minutes, à partir de 15 minutes avant la soutenance.

## 4. Ce qui a été préparé dans le dépôt

| Fichier | Rôle |
|---|---|
| `api/Dockerfile` | Deux modes de lancement. Avec `TLS=1` (défaut), HTTPS par uvicorn comme au TP10 (poste et kind). Avec `TLS=0`, HTTP sur le `$PORT` de l'hébergeur, qui termine lui-même le HTTPS (`--proxy-headers`). |
| `api/api/main.py` | Route `/tableau-de-bord`. Ses valeurs sont échappées : un texte d'alerte ne peut pas injecter de HTML. Deux tests ont été ajoutés (26/26). |
| `api/exporter_modele.py` | Copie `reports/surveillance.csv` avec le modèle. |
| `render.yaml` | Le blueprint Render : image `ghcr.io/oussioumaima7-star/ventes-api:v18`, offre `free`, région Frankfurt, vérification sur `/health`, `TLS=0`. `API_KEY` y est déclarée sans valeur (`sync: false`). |
| `api/publier_image.ps1` | Ajoute l'étiquette GHCR à l'image locale et la pousse. Si `RENDER_DEPLOY_HOOK` est défini, il déclenche ensuite le redéploiement. |
| `api/garder_eveille.ps1` | Garde le service éveillé pendant la soutenance. |
| `web/enseigne/settings.py` | `API_CA=systeme` vérifie le certificat public de l'hébergeur. La vérification n'est jamais désactivée. |

Les deux modes ont été testés en local sur l'image v18 :

- **HTTPS sur le port 8001** : `/health` et `/tableau-de-bord` répondent 200 ;
- **HTTP sur le port 10000 avec `TLS=0`** : `/health` répond, `/tableau-de-bord` contient 6 cycles, et `/v1/predict` renvoie pour DAIRY au magasin 44 une prévision de 18 600,4 unités, contre 17 623,2 pour la règle des 4 semaines. L'`id_requete` de cette prédiction se retrouve dans le journal du conteneur.

## 5. Étapes à faire par le binôme (environ 20 minutes)

Toutes les commandes se lancent dans PowerShell, depuis `api/`.

1. **Jeton GitHub**

   Dans GitHub, ouvrir *Settings > Developer settings > Personal access tokens (classic)*. Créer deux jetons :
   - un jeton avec `write:packages`, pour pousser l'image ;
   - un jeton avec `read:packages` seulement, pour Render.

   Ne jamais les écrire dans un fichier du dépôt.

2. **Publier l'image**

   ```powershell
   .\publier_image.ps1                   # demande le jeton write:packages au docker login
   ```

   Le paquet `ventes-api` est créé **privé** sur GitHub. Le premier envoi fait 1 Go : compter plusieurs minutes.

3. **Render**

   Créer un compte, puis :
   1. dans *Settings > Registry Credentials*, ajouter `ghcr-ventes` (registre GitHub, utilisateur `oussioumaima7-star`, jeton `read:packages`) ;
   2. dans *New > Blueprint*, choisir ce dépôt GitHub. Render lit `render.yaml` ;
   3. saisir `API_KEY`. Utiliser une **nouvelle** clé, différente de celle du `.env` local, générée ainsi :

      ```powershell
      python -c "import secrets; print(secrets.token_urlsafe(32))"
      ```

4. **Vérifier**, en remplaçant l'adresse par celle que donne Render :

   ```powershell
   $u = "https://ventes-api.onrender.com"
   Invoke-RestMethod "$u/health"
   Start-Process "$u/tableau-de-bord"
   $h = @{ "X-API-Key" = "<la cle saisie dans Render>" }
   $corps = '{"magasin":44,"rayon":"DAIRY","semaine":"2017-08-14","jours_ouverts":7}'
   Invoke-RestMethod -Method Post "$u/v1/predict" -Headers $h -ContentType "application/json" -Body $corps
   ```

5. **Option : redéploiement automatique**

   Dans Render, ouvrir *Settings > Deploy Hook* et copier l'URL. Dans la session PowerShell, faire `$env:RENDER_DEPLOY_HOOK = "<url>"`. Ensuite, `publier_image.ps1` redéploie tout seul.

   L'URL du hook est un secret : ne la mettez jamais dans Git. Le paramètre `imgURL`, qui choisit l'image à déployer, est à confirmer dans la documentation Render au moment du premier essai.

6. **Le jour de la soutenance**

   15 minutes avant, lancer :

   ```powershell
   .\garder_eveille.ps1 -Url $u -Heures 2
   ```

   Ouvrir aussi `/tableau-de-bord` dans un onglet. Si l'hébergeur tombe, la démonstration locale (Docker et kind) reste disponible, voir [SOUTENANCE.md](SOUTENANCE.md).

## 6. Limites, à dire au jury

- **0,1 CPU** : une prévision prend environ 155 ms en local. Elle sera plus lente en ligne, et `/v1/predict_magasin` (33 rayons) plus encore. La latence en ligne est à mesurer avec `tests/charge.py` une fois le service publié.
- **Limite de débit en mémoire** : elle est remise à zéro à chaque redémarrage. Ce n'est pas grave avec une seule instance.
- **Pas de MLflow en ligne** : le serveur sert une copie exportée du champion (`MODELE_SOURCE=dossier`), comme dans kind. Le registre reste sur le poste.

## Sources

- Render, offre gratuite : https://render.com/docs/free
- Render, déployer une image déjà construite et registres privés : https://render.com/docs/deploying-an-image
- Render, veille et démarrage à froid : https://render.com/articles/do-render-apps-sleep-or-have-cold-starts
- Hugging Face Spaces : https://huggingface.co/docs/hub/en/spaces-overview
- Signalements de juillet 2026 (Docker payant sur les Spaces) : https://discuss.huggingface.co/t/docker-sdk-now-marked-as-paid-when-creating-a-new-space/177580/5
- Koyeb, offre gratuite : https://www.koyeb.com/blog/sustaining-free-compute-in-a-hostile-environment
