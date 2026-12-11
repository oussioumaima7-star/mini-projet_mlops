# adapte de tp-mlops/tp10-api/Dockerfile (TP10) et de l'ordre des couches du TP9
# Image de l'API de prevision. Construction (depuis api/, apres python exporter_modele.py) :
#   docker build -t ventes-api:v7 .
# Lancement (cle d'API et certificats fournis au lancement, jamais dans l'image) :
#   docker run -d --name ventes-api -p 8001:8001 --env-file .env -v "${PWD}/certs:/app/certs:ro" ventes-api:v7
FROM python:3.12-slim

# libgomp1 : la bibliotheque OpenMP dont LightGBM a besoin sous Linux (absente de l'image slim)
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
# Couches ordonnees pour le cache (TP9) : les dependances changent rarement, on les installe d'abord ;
# un changement de code ou de modele ne relance pas le pip install.
COPY requirements.txt .
# Reseau lent et instable sur ce poste : l'index de pydantic-core depassait le delai par defaut de 15 s
# ("No matching distribution found"), puis un telechargement tronque a echoue au controle sha256.
# Cache pip de BuildKit : les fichiers deja telecharges sont gardes d'une construction a l'autre,
# hors de l'image (elle ne grossit pas) ; un nouvel essai ne retelecharge pas tout.
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --default-timeout=120 --retries 10 -r requirements.txt

# Le modele : la copie exportee du champion (exporter_modele.py), l'image ne depend pas du serveur MLflow
# MODELES : dossier exporte par exporter_modele.py (defaut models/ = le champion ; J4 : models_v16/...)
ARG MODELES=models
COPY ${MODELES}/ ./models/
COPY api/ ./api/

# PRATIQUE 7 (TP10) : un utilisateur sans privileges, jamais root
RUN useradd --create-home --uid 1000 app
USER app

ENV MODELE_SOURCE=dossier \
    MLFLOW_DISABLE_AGENT_HINT=1 \
    PYTHONUNBUFFERED=1 \
    TLS=1 \
    PORT=8001
EXPOSE 8001
# PRATIQUE 3 (TP10) : aucune cle dans l'image. API_KEY vient de --env-file .env (ou des variables
# secretes de l'hebergeur) ; les certificats HTTPS (trustme) sont montes en lecture seule dans /app/certs.
# Deux modes (bonus en ligne, J4) :
#   TLS=1 (defaut) : uvicorn sert lui-meme le HTTPS, comme au TP10 (poste local, kind) ;
#   TLS=0 : HTTP simple sur le port $PORT fourni par l'hebergeur, qui termine lui-meme le HTTPS
#           (certificat public) ; --proxy-headers pour garder le schema https vu par le client.
CMD ["sh", "-c", "if [ \"$TLS\" = 0 ]; then exec uvicorn api.main:app --host 0.0.0.0 --port \"$PORT\" --proxy-headers --forwarded-allow-ips '*'; else exec uvicorn api.main:app --host 0.0.0.0 --port \"$PORT\" --ssl-keyfile certs/server.key --ssl-certfile certs/server.pem; fi"]
