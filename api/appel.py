"""adapte de tp-mlops/tp10-api/appel.py (TP10)
Appelle l'API et affiche le code HTTP puis la reponse.
Exemples (depuis api/, API lancee en HTTPS sur le port 8001) :
  python appel.py GET  https://127.0.0.1:8001/health
  python appel.py POST https://127.0.0.1:8001/v1/predict --cle MA_CLE
  python appel.py POST https://127.0.0.1:8001/v1/predict --cle MA_CLE promo=-5
  python appel.py POST https://127.0.0.1:8001/v1/predict --cle MA_CLE jours_ouverts=0
Le corps envoye est le cas de reference (magasin 44, GROCERY I, semaine du 2017-08-14) ;
champ=valeur le modifie. Sans --cle, la cle est lue dans .env."""
import os
import sys

import requests
from dotenv import load_dotenv

methode, url, args = sys.argv[1].upper(), sys.argv[2], sys.argv[3:]
load_dotenv(".env")
entetes = {"X-API-Key": os.getenv("API_KEY", "")}
if "--cle" in args:                                  # cle d'API dans l'en-tete X-API-Key
    i = args.index("--cle")
    entetes["X-API-Key"] = args[i + 1]
    args = args[:i] + args[i + 2:]


def valeur(texte):                                   # "50" -> 50, "abc" -> "abc"
    for conversion in (int, float):
        try:
            return conversion(texte)
        except ValueError:
            pass
    return texte


corps = {"magasin": 44, "rayon": "GROCERY I", "semaine": "2017-08-14", "promo": 50, "jours_ouverts": 7}
for a in args:
    champ, texte = a.split("=", 1)
    corps[champ] = valeur(texte)

r = requests.request(methode, url, headers=entetes, timeout=10, verify="certs/client.pem",
                     json=corps if methode == "POST" else None)
print(r.status_code, r.reason)
print(r.text[:600])
