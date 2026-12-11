# adapte de tp-mlops/tp10-api/tests/test_api.py (TP10)
# Ajouts par rapport au TP10 : 401 et 429 (le TP testait la version non securisee), magasin ferme -> 0,
# route /v1/predict_magasin, rayon non tenu -> 404, erreur discrete (500 sans trace).
# Usage (depuis api/) : python -m pytest -q
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import main
from api.main import app

client = TestClient(app, raise_server_exceptions=False)   # comme un vrai client : il voit le 500, pas la trace
CLE = {"X-API-Key": "cle-de-test"}
SEMAINE = str(main.SEMAINE)                                # la semaine a prevoir (2017-08-14)
CAS = {"magasin": 44, "rayon": "GROCERY I", "semaine": SEMAINE, "promo": 50, "jours_ouverts": 7}


@pytest.fixture(autouse=True)
def compteurs_a_zero():                     # chaque test part d'une limite de debit vierge
    main.appels.clear()


def test_health():                          # le service repond et le modele est charge (sans cle)
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["modele_charge"]


def test_prediction_valide():               # cas nominal : prevision, commande, regle, version, id
    r = client.post("/v1/predict", json=CAS, headers=CLE)
    assert r.status_code == 200
    d = r.json()
    assert d["prevision"] > 0 and d["regle_4_semaines"] > 0 and not d["magasin_ferme"]
    k = main.K["non_perissable"]            # GROCERY I n'est pas perissable
    assert d["commande_conseillee"] == pytest.approx(d["prevision"] * (1 + k), abs=0.2)
    assert d["version_modele"] == str(main.VERSION_MODELE) and len(d["id_requete"]) == 8


def test_promo_augmente_la_prevision():     # coherence metier : plus de promo, pas moins de ventes prevues
    p0 = client.post("/v1/predict", json=dict(CAS, promo=0), headers=CLE).json()["prevision"]
    p1 = client.post("/v1/predict", json=dict(CAS, promo=500), headers=CLE).json()["prevision"]
    assert p1 >= p0


def test_magasin_ferme_donne_zero():        # 0 jour d'ouverture : on ne commande rien
    r = client.post("/v1/predict", json=dict(CAS, jours_ouverts=0), headers=CLE)
    assert r.status_code == 200
    d = r.json()
    assert d["magasin_ferme"] and d["prevision"] == 0 and d["commande_conseillee"] == 0


@pytest.mark.parametrize("champ, valeur", [
    ("magasin", 99),                        # hors des 54 magasins
    ("magasin", 0),
    ("rayon", "TELEPHONES"),                # pas un des 33 rayons
    ("promo", -5),                          # promo negative
    ("jours_ouverts", 8),                   # plus de 7 jours
    ("semaine", "2017-08-07"),              # semaine passee
    ("semaine", "2017-08-21"),              # trop loin : horizon d'une semaine
    ("pays", "MA"),                         # champ inconnu (extra="forbid")
])
def test_donnees_invalides_422(champ, valeur):
    r = client.post("/v1/predict", json=dict(CAS, **{champ: valeur}), headers=CLE)
    assert r.status_code == 422


@pytest.mark.parametrize("champ", ["magasin", "rayon", "semaine"])
def test_champ_obligatoire_manquant_422(champ):
    corps = {k: v for k, v in CAS.items() if k != champ}
    assert client.post("/v1/predict", json=corps, headers=CLE).status_code == 422


def test_promo_absente_reprend_la_semaine_derniere():   # defaut explicite : le plan promo se reconduit
    corps = {k: v for k, v in CAS.items() if k != "promo"}
    r = client.post("/v1/predict", json=corps, headers=CLE)
    assert r.status_code == 200
    attendu = main.A_PREVOIR.loc[(44, "GROCERY I"), "promo_s1"]
    assert r.json()["promo"] == int(attendu)
    explicite = client.post("/v1/predict", json=dict(CAS, promo=int(attendu)), headers=CLE).json()
    assert r.json()["prevision"] == explicite["prevision"]


def test_sans_cle_401():
    assert client.post("/v1/predict", json=CAS).status_code == 401


def test_mauvaise_cle_401():
    assert client.post("/v1/predict", json=CAS, headers={"X-API-Key": "admin"}).status_code == 401


def test_limite_de_debit_429():             # LIMITE_PAR_MINUTE=5 (conftest.py) : la 6e requete est refusee
    codes = [client.post("/v1/predict", json=CAS, headers=CLE).status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]


def test_predict_magasin():                 # les rayons tenus par le magasin, totaux coherents
    r = client.post("/v1/predict_magasin", headers=CLE,
                    json={"magasin": 44, "semaine": SEMAINE, "promos": {"GROCERY I": 50}})
    assert r.status_code == 200
    d = r.json()
    assert len(d["lignes"]) == len(main.A_PREVOIR.loc[44])         # 30 a 33 rayons selon le magasin
    assert d["total_commande_conseillee"] == pytest.approx(
        sum(x["commande_conseillee"] for x in d["lignes"]), abs=1)
    promos = {x["rayon"]: x["promo"] for x in d["lignes"]}
    assert promos["GROCERY I"] == 50                                # fournie
    assert promos["DAIRY"] == int(main.A_PREVOIR.loc[(44, "DAIRY"), "promo_s1"])   # absente : semaine derniere


def test_predict_magasin_ferme():
    r = client.post("/v1/predict_magasin", headers=CLE,
                    json={"magasin": 44, "semaine": SEMAINE, "jours_ouverts": 0})
    assert r.status_code == 200 and r.json()["total_commande_conseillee"] == 0


def test_rayon_non_tenu_404():              # une serie absente (rayon non tenu) : 404, pas une prevision inventee
    tenus = set(main.A_PREVOIR.loc[44].index)
    absents = [r for r in main.CODES["rayon"] if r not in tenus]
    magasin, rayon = 44, absents[0] if absents else None
    if rayon is None:                       # le magasin 44 tient tout : on cherche un autre magasin
        for m in main.A_PREVOIR.index.get_level_values(0).unique():
            manquants = set(main.CODES["rayon"]) - set(main.A_PREVOIR.loc[m].index)
            if manquants:
                magasin, rayon = int(m), sorted(manquants)[0]
                break
    r = client.post("/v1/predict", json=dict(CAS, magasin=magasin, rayon=rayon), headers=CLE)
    assert r.status_code == 404


def test_erreur_discrete_500(monkeypatch):  # une panne interne : 500 sans trace Python ni chemin de fichier
    def panne(*a, **k):
        raise ValueError("panne simulee dans C:\\chemin\\secret.py")
    monkeypatch.setattr(main.modele, "predict", panne)
    r = client.post("/v1/predict", json=CAS, headers=CLE)
    assert r.status_code == 500
    assert r.json()["detail"] == "erreur interne" and "Traceback" not in r.text and "chemin" not in r.text


def test_cors_origine_autorisee():          # TP11 : la page web declaree dans ORIGINES_WEB est acceptee
    r = client.options("/v1/predict", headers={"Origin": "http://localhost:8081",
                                               "Access-Control-Request-Method": "POST"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:8081"


def test_tableau_de_bord_public():          # bonus en ligne : page de surveillance lisible sans cle
    r = client.get("/tableau-de-bord")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert f"ventes v{main.VERSION_MODELE}" in r.text
    if main.SURVEILLANCE is not None:        # une ligne par cycle du flow hebdomadaire
        assert r.text.count("<tr") == len(main.SURVEILLANCE) + 1


def test_tableau_de_bord_echappe_le_html(monkeypatch):   # un texte d'alerte ne peut pas injecter de HTML
    ligne = {c: "" for c in ["semaine", "donnees_fin", "version_champion", "wmape", "wmape_regle", "biais",
                             "cout_mad", "cout_mad_regle", "psi_promo", "alertes", "decision", "candidat"]}
    ligne |= {"version_champion": "1", "psi_promo": "0.3", "alertes": "<script>x</script>", "decision": "garde"}
    monkeypatch.setattr(main, "SURVEILLANCE", pd.DataFrame([ligne]))
    r = client.get("/tableau-de-bord")
    assert "<script>" not in r.text and "&lt;script&gt;" in r.text
