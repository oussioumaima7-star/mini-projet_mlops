"""Genere les certificats HTTPS de developpement avec trustme (pratique 1 du TP10).

Le script n'existait pas dans tp-mlops/tp10-api/ (seul le dossier certs/ y etait) : il est ecrit ici,
avec les memes noms de fichiers que le TP10.
  certs/client.pem   le certificat de l'autorite (CA) : les clients (appel.py, Django) le font confiance
  certs/server.pem   le certificat du serveur, valable pour localhost et 127.0.0.1
  certs/server.key   la cle privee du serveur : secrete, jamais dans Git (certs/ est dans .gitignore)
Usage (depuis api/) : python generer_certs.py
Puis : uvicorn api.main:app --port 8001 --env-file .env --ssl-keyfile certs/server.key --ssl-certfile certs/server.pem
"""
import os

import trustme

os.makedirs("certs", exist_ok=True)
ca = trustme.CA()                                          # une autorite locale, creee pour ce poste
serveur = ca.issue_cert("localhost", "127.0.0.1")
ca.cert_pem.write_to_path("certs/client.pem")
serveur.private_key_pem.write_to_path("certs/server.key")
serveur.cert_chain_pems[0].write_to_path("certs/server.pem")
print("certificats ecrits dans certs/ : client.pem (CA), server.pem, server.key")
