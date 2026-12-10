# adapte de tp-mlops/tp11-projet/api/verifier_cors.py (TP11)
"""Quelles pages web ont le droit d'appeler l'API ? (pre-verification CORS d'un navigateur)
Usage (depuis api/, l'API lancee en HTTPS sur le port 8001) : python verifier_cors.py
Les origines declarees dans ORIGINES_WEB (.env) doivent etre autorisees, une origine inconnue refusee.
Le site Django n'est pas concerne : il appelle l'API depuis le serveur, pas depuis le navigateur."""
import os
import sys

import requests
from dotenv import load_dotenv

load_dotenv(".env")
declarees = [o.strip() for o in os.getenv("ORIGINES_WEB", "").split(",") if o.strip()]
inconnue = "http://localhost:9999"                    # une page pirate : doit etre refusee
ok = True
for origine in declarees + [inconnue]:
    r = requests.options("https://127.0.0.1:8001/v1/predict", timeout=5, verify="certs/client.pem",
                         headers={"Origin": origine, "Access-Control-Request-Method": "POST",
                                  "Access-Control-Request-Headers": "content-type,x-api-key"})
    autorisee = r.headers.get("access-control-allow-origin") == origine
    attendu = origine in declarees
    ok &= autorisee == attendu
    print(f"{origine:24} -> {r.status_code}  {'autorisee' if autorisee else 'REFUSEE'}"
          f"{'' if autorisee == attendu else '   <-- ANORMAL'}")
sys.exit(0 if ok else 1)
