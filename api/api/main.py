# adapte de tp-mlops/tp11-projet/api/api/main.py (TP11), lui-meme tp-mlops/tp10-api/api/main_securisee.py (TP10)
# API de prevision des ventes : les 6 etapes du TP10, appliquees aux ventes.
#   1. modele charge UNE fois au demarrage (models:/ventes@champion, ou sa copie exportee dans models/)
#   2. schema d'entree Pydantic borne : magasin 1-54, rayon parmi les 33, promo >= 0, semaine a prevoir
#   3. schema de sortie : prevision, commande conseillee, regle des 4 semaines, version_modele, id_requete
#   4. routes versionnees : /v1/predict, /v1/predict_magasin, /v1/model-info
#      (J4, bonus en ligne) : /tableau-de-bord, page publique de surveillance (chiffres agreges seulement)
#   5. journal de chaque prediction : id, version, nombre de lignes, duree en ms, SANS les donnees d'entree
#   6. tests : tests/test_api.py
# Securite (TP10) : cle X-API-Key lue dans l'environnement (.env), limite de debit par cle (429),
# erreurs discretes (aucune trace Python renvoyee), HTTPS (certificats trustme, generer_certs.py),
# CORS limite aux origines de ORIGINES_WEB (TP11).
import datetime as dt
import html
import json
import logging
import os
import secrets
import time
import uuid
from collections import defaultdict, deque
from enum import Enum

import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Request, Security
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field, field_validator

os.environ.setdefault('MLFLOW_DISABLE_AGENT_HINT', '1')
import mlflow.pyfunc                                  # noqa: E402

CLE_API = os.environ["API_KEY"]                       # secret lu dans l'environnement (.env), jamais dans le code
LIMITE = int(os.getenv("LIMITE_PAR_MINUTE", "60"))    # requetes par minute et par cle
SOURCE = os.getenv("MODELE_SOURCE", "mlflow")         # mlflow : registre ; dossier : copie exportee (Docker, tests)
DOSSIER = os.getenv("MODELE_DOSSIER", os.path.join(os.path.dirname(__file__), "..", "models"))
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
journal = logging.getLogger("ventes-api")

# --- 1. Chargement unique, au demarrage : modele, version, regle de commande, semaine a prevoir
if SOURCE == "mlflow":
    from mlflow import MlflowClient
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"))
    _v = MlflowClient().get_model_version_by_alias("ventes", "champion")
    _p = MlflowClient().get_run(_v.run_id).data.params
    modele = mlflow.pyfunc.load_model("models:/ventes@champion")
    VERSION_MODELE = _v.version
    K = {"perissable": float(_p["k_perissable"]), "non_perissable": float(_p["k_non_perissable"])}
    _racine = os.path.join(os.path.dirname(__file__), "..", "..")
    A_PREVOIR = pd.read_parquet(os.path.join(_racine, "data/serving/prochaine_semaine.parquet"))
    CODES = json.load(open(os.path.join(_racine, "reports/categories.json"), encoding="utf-8"))
    _SURV = os.path.join(_racine, "reports/surveillance.csv")
else:
    _meta = json.load(open(os.path.join(DOSSIER, "meta.json"), encoding="utf-8"))
    modele = mlflow.pyfunc.load_model(os.path.join(DOSSIER, "champion"))
    VERSION_MODELE, K = _meta["version"], _meta["k"]
    A_PREVOIR = pd.read_parquet(os.path.join(DOSSIER, "prochaine_semaine.parquet"))
    CODES = json.load(open(os.path.join(DOSSIER, "categories.json"), encoding="utf-8"))
    _SURV = os.path.join(DOSSIER, "surveillance.csv")               # copie par exporter_modele.py
# Journal de surveillance du flow hebdomadaire (J4) : lu une fois, comme le modele. Il est donc a jour
# a chaque export du champion, c'est-a-dire a chaque cycle du flow.
SURVEILLANCE = pd.read_csv(_SURV, dtype=str).fillna("") if os.path.exists(_SURV) else None
VARIABLES = modele.metadata.get_input_schema().input_names()   # les colonnes attendues, dans l'ordre
SEMAINE = A_PREVOIR["semaine"].iloc[0].date()                    # la seule semaine previsible (horizon 1)
A_PREVOIR = A_PREVOIR.set_index(["magasin", "rayon"]).sort_index()
journal.info("modele ventes version %s charge (%s) ; semaine a prevoir %s ; k=%s",
             VERSION_MODELE, SOURCE, SEMAINE, K)

app = FastAPI(title="API de prevision des ventes", version=str(VERSION_MODELE))

# CORS (TP11) : seules les pages web listees dans ORIGINES_WEB (.env) peuvent appeler l'API depuis un navigateur
ORIGINES = [o.strip() for o in os.getenv("ORIGINES_WEB", "").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=ORIGINES, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type", "X-API-Key"])
journal.info("origines web autorisees (CORS) : %s", ORIGINES or "AUCUNE")

# --- 2. Schemas d'entree bornes
Rayon = Enum("Rayon", {r: r for r in CODES["rayon"]}, type=str)   # les 33 rayons, et rien d'autre


def verifier_semaine(s: dt.date) -> dt.date:
    if s != SEMAINE:          # horizon 1 semaine : seule la semaine qui suit les dernieres ventes connues
        raise ValueError(f"seule la semaine du {SEMAINE} (lundi) est previsible")
    return s


class Demande(BaseModel):                             # une commande : un magasin, un rayon
    model_config = ConfigDict(extra="forbid")         # champ inconnu = requete refusee
    magasin: int = Field(ge=1, le=54, description="numero du magasin (1 a 54)")
    rayon: Rayon = Field(description="un des 33 rayons")
    semaine: dt.date = Field(description="lundi de la semaine a commander")
    promo: int | None = Field(default=None, ge=0, le=100_000,
                              description="articles du rayon en promotion cette semaine "
                                          "(absent : ceux de la semaine derniere)")
    jours_ouverts: int = Field(default=7, ge=0, le=7, description="jours d'ouverture prevus (0 = ferme)")

    @field_validator("semaine")
    @classmethod
    def semaine_a_prevoir(cls, s):
        return verifier_semaine(s)


class DemandeMagasin(BaseModel):                      # les commandes de tous les rayons d'un magasin
    model_config = ConfigDict(extra="forbid")
    magasin: int = Field(ge=1, le=54)
    semaine: dt.date
    promos: dict[Rayon, int] = Field(default_factory=dict,
                                     description="promo par rayon (absent : celle de la semaine derniere)")
    jours_ouverts: int = Field(default=7, ge=0, le=7)

    @field_validator("semaine")
    @classmethod
    def semaine_a_prevoir(cls, s):
        return verifier_semaine(s)

    @field_validator("promos")
    @classmethod
    def promos_positives(cls, p):
        if any(v < 0 or v > 100_000 for v in p.values()):
            raise ValueError("chaque promo doit etre entre 0 et 100000")
        return p


# --- 3. Schemas de sortie
class Ligne(BaseModel):
    magasin: int
    rayon: str
    semaine: dt.date
    promo: int = Field(description="promo utilisee pour la prevision (fournie, ou celle de la semaine derniere)")
    prevision: float = Field(description="ventes prevues (unites)")
    commande_conseillee: float = Field(description="prevision x (1 + k du groupe) : cout le plus bas")
    regle_4_semaines: float = Field(description="ce que commanderait la regle actuelle")
    magasin_ferme: bool


class Prediction(Ligne):
    version_modele: str
    id_requete: str


class PredictionMagasin(BaseModel):
    magasin: int
    semaine: dt.date
    lignes: list[Ligne]
    total_commande_conseillee: float
    total_regle_4_semaines: float
    version_modele: str
    id_requete: str


# --- Securite (TP10) : cle d'API et limite de debit
schema_cle = APIKeyHeader(name="X-API-Key", auto_error=False)   # cle dans l'en-tete X-API-Key


def verifier_cle(cle: str | None = Security(schema_cle)):
    if not cle or not secrets.compare_digest(cle, CLE_API):      # comparaison a temps constant
        raise HTTPException(status_code=401, detail="cle d'API absente ou invalide")
    return cle


appels = defaultdict(deque)                           # heures des derniers appels, par cle


def limiter_debit(cle: str = Depends(verifier_cle)):
    maintenant = time.time()
    fenetre = appels[cle]
    while fenetre and maintenant - fenetre[0] > 60:   # on oublie les appels > 1 minute
        fenetre.popleft()
    if len(fenetre) >= LIMITE:
        raise HTTPException(status_code=429, detail="trop de requetes, reessayez dans une minute")
    fenetre.append(maintenant)


@app.exception_handler(Exception)
async def erreur_interne(request: Request, exc: Exception):
    """Erreurs discretes (TP10, pratique 6) : la trace reste dans le journal, le client recoit un identifiant."""
    rid = uuid.uuid4().hex[:8]
    journal.exception("erreur interne id=%s route=%s", rid, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "erreur interne", "id_requete": rid})


# --- Le calcul
def prevoir(magasin: int, promos: dict[str, int | None], jours_ouverts: int) -> list[Ligne]:
    """Prevision, commande conseillee et regle des 4 semaines pour les rayons demandes d'un magasin.
    Une promo a None est remplacee par celle de la semaine derniere (promo_s1) : sans cela, un rayon
    habituellement en promotion serait prevu comme s'il n'en avait aucune, donc trop bas."""
    try:
        x = A_PREVOIR.loc[magasin].loc[list(promos)].copy()
    except KeyError:
        raise HTTPException(status_code=404, detail="aucun historique pour ce magasin et ce rayon "
                                                    "(rayon non tenu)") from None
    habituelle = x["promo_s1"].fillna(0)
    x["promo"] = [habituelle[r] if promos[r] is None else promos[r] for r in x.index]
    x["promo_relative"] = x["promo"] / (x["promo_moy_4s"] + 1)    # meme formule que src/features.py
    x["jours_ouverts"] = jours_ouverts
    x["magasin"] = magasin
    regle = x["moy_4s"].fillna(0).to_numpy()
    if jours_ouverts == 0:                                         # magasin ferme toute la semaine
        prev = np.zeros(len(x))
    else:
        prev = np.clip(modele.predict(x.reset_index()[VARIABLES].astype("float64")), 0, None)
    k = np.where(x["perissable"].to_numpy() == 1, K["perissable"], K["non_perissable"])
    return [Ligne(magasin=magasin, rayon=r, semaine=SEMAINE, promo=int(pr), prevision=round(float(p), 1),
                  commande_conseillee=round(float(p * (1 + kk)), 1), regle_4_semaines=round(float(g), 1),
                  magasin_ferme=jours_ouverts == 0)
            for r, pr, p, kk, g in zip(x.index, x["promo"], prev, k, regle)]


# --- 4. Routes versionnees
@app.get("/health")
def health():
    return {"statut": "ok", "modele_charge": modele is not None, "semaine_a_prevoir": str(SEMAINE)}


def _pct(x: str) -> str:
    return f"{float(x) * 100:.1f} %" if x else ""


def _mad(x: str) -> str:
    return f"{float(x):,.0f}".replace(",", "\u202f") if x else ""


@app.get("/tableau-de-bord", response_class=HTMLResponse)
def tableau_de_bord():
    """Bonus en ligne : tableau de bord de surveillance, sans cle (chiffres agreges, aucune donnee personnelle).
    Une ligne par cycle hebdomadaire : erreur du modele et de la regle, cout, derive (PSI), alertes, decision."""
    lignes = []
    for _, r in (SURVEILLANCE.iloc[::-1] if SURVEILLANCE is not None else pd.DataFrame()).iterrows():
        psi = max(float(r[c]) for c in r.index if c.startswith("psi_") and r[c])
        cellules = [r["semaine"], r["donnees_fin"], f"v{r['version_champion']}", _pct(r["wmape"]),
                    _pct(r["wmape_regle"]), _pct(r["biais"]), _mad(r["cout_mad"]), _mad(r["cout_mad_regle"]),
                    f"{psi:.2f}", r["alertes"] or "aucune",
                    r["decision"] + (f" (v{r['candidat']})" if r["candidat"] else "")]
        classe = ' class="alerte"' if r["alertes"] else ""
        lignes.append(f"<tr{classe}>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in cellules) + "</tr>")
    corps = "\n".join(lignes) or '<tr><td colspan="11">aucun cycle enregistre</td></tr>'
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>Surveillance - prevision des ventes</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
 body {{ font-family: system-ui, sans-serif; margin: 2rem; color: #222; }}
 table {{ border-collapse: collapse; font-size: .9rem; }}
 th, td {{ border: 1px solid #ccc; padding: .35rem .6rem; text-align: right; }}
 td:nth-child(10), td:nth-child(11) {{ text-align: left; }}
 th {{ background: #f2f2f2; }}
 tr.alerte td {{ background: #fdecea; }}
 .bandeau {{ margin-bottom: 1rem; }}
</style></head><body>
<h1>Surveillance du modele de prevision des ventes</h1>
<p class="bandeau">Modele servi : <b>ventes v{html.escape(str(VERSION_MODELE))}</b> (alias champion) ;
semaine a prevoir : <b>{SEMAINE}</b>. Seuils d'alerte : PSI &gt; 0,2 ; WMAPE de la semaine &gt; 10 % ou pire que la regle.</p>
<table>
<tr><th>Semaine evaluee</th><th>Donnees jusqu'au</th><th>Champion</th><th>WMAPE modele</th><th>WMAPE regle 4 sem.</th>
<th>Biais</th><th>Cout modele (MAD)</th><th>Cout regle (MAD)</th><th>PSI max</th><th>Alertes</th><th>Decision</th></tr>
{corps}
</table>
<p>Une ligne par cycle du flow hebdomadaire (Prefect, lundi 6 h). Les lignes en rouge ont declenche une alerte
(envoyee a Node-RED). Source : reports/surveillance.csv, exporte avec le modele.</p>
</body></html>"""


@app.get("/v1/model-info", dependencies=[Depends(limiter_debit)])
def model_info():
    return {"nom": "ventes", "version_modele": str(VERSION_MODELE), "source": SOURCE,
            "semaine_a_prevoir": str(SEMAINE), "k_commande": K, "variables": VARIABLES,
            "rayons": CODES["rayon"], "magasins": sorted(A_PREVOIR.index.get_level_values(0).unique().tolist())}


@app.post("/v1/predict", response_model=Prediction, dependencies=[Depends(limiter_debit)])
def predict(d: Demande):
    debut = time.perf_counter()
    ligne = prevoir(d.magasin, {d.rayon.value: d.promo}, d.jours_ouverts)[0]
    rid = uuid.uuid4().hex[:8]
    journal.info("prediction id=%s version=%s lignes=1 duree_ms=%.1f",       # 5. aucune donnee d'entree
                 rid, VERSION_MODELE, (time.perf_counter() - debut) * 1000)
    return Prediction(**ligne.model_dump(), version_modele=str(VERSION_MODELE), id_requete=rid)


@app.post("/v1/predict_magasin", response_model=PredictionMagasin, dependencies=[Depends(limiter_debit)])
def predict_magasin(d: DemandeMagasin):
    debut = time.perf_counter()
    if d.magasin not in A_PREVOIR.index.get_level_values(0):
        raise HTTPException(status_code=404, detail="aucun historique pour ce magasin")
    rayons = A_PREVOIR.loc[d.magasin].index.tolist()               # les rayons tenus par ce magasin
    promos = {r: None for r in rayons} | {r.value: v for r, v in d.promos.items() if r.value in rayons}
    lignes = prevoir(d.magasin, promos, d.jours_ouverts)
    rid = uuid.uuid4().hex[:8]
    journal.info("prediction id=%s version=%s lignes=%d duree_ms=%.1f",
                 rid, VERSION_MODELE, len(lignes), (time.perf_counter() - debut) * 1000)
    return PredictionMagasin(magasin=d.magasin, semaine=SEMAINE, lignes=lignes,
                             total_commande_conseillee=round(sum(x.commande_conseillee for x in lignes), 1),
                             total_regle_4_semaines=round(sum(x.regle_4_semaines for x in lignes), 1),
                             version_modele=str(VERSION_MODELE), id_requete=rid)
