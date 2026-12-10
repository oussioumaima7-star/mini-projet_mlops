"""adapte de tp-mlops/tp10-api/tests/charge.py (TP10)
Envoie N requetes avec C clients simultanes et affiche le debit, la latence mediane et le p95.
Usage (depuis api/) : python tests/charge.py URL N C [CLE]
  python tests/charge.py https://127.0.0.1:8001/v1/predict 200 1
  python tests/charge.py https://127.0.0.1:8001/v1/predict 400 20
Sans CLE, la cle est lue dans .env. Penser a relever LIMITE_PAR_MINUTE pendant la mesure."""
import concurrent.futures as cf
import os
import statistics
import sys
import threading
import time

import requests
from dotenv import load_dotenv

load_dotenv(".env")
URL = sys.argv[1]
N, C = int(sys.argv[2]), int(sys.argv[3])
H = {"X-API-Key": sys.argv[4] if len(sys.argv) > 4 else os.getenv("API_KEY", "")}
CORPS = {"magasin": 44, "rayon": "GROCERY I", "semaine": "2017-08-14", "promo": 50, "jours_ouverts": 7}
if "predict_magasin" in URL:
    CORPS = {"magasin": 44, "semaine": "2017-08-14"}
local = threading.local()                            # une session par client : connexion TLS reutilisee


def une():
    if not hasattr(local, "s"):
        local.s = requests.Session()
    t = time.perf_counter()
    local.s.post(URL, json=CORPS, headers=H, timeout=30, verify="certs/client.pem").raise_for_status()
    return (time.perf_counter() - t) * 1000


une()                                                # premiere requete hors mesure (connexion TLS)
debut = time.perf_counter()
with cf.ThreadPoolExecutor(C) as ex:
    lat = sorted(ex.map(lambda _: une(), range(N)))
total = time.perf_counter() - debut
print(f"{N} requetes, {C} clients : {N / total:.0f} req/s, "
      f"mediane {statistics.median(lat):.1f} ms, p95 {lat[int(0.95 * N)]:.1f} ms")
