# Tests des calculs de surveillance (src/surveillance.py). Usage (racine) : python -m pytest -q tests
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
import surveillance as S  # noqa: E402

rng = np.random.default_rng(0)


def test_psi_meme_loi_faible():
    assert S.psi(rng.normal(size=5000), rng.normal(size=1000)) < 0.1


def test_psi_decalage_detecte():
    assert S.psi(rng.normal(size=5000), rng.normal(0.5, size=1000)) > 0.2


def test_psi_variable_presque_constante():         # promo souvent a 0 : pas de division par zero
    ref = np.r_[np.zeros(900), rng.integers(1, 50, 100)]
    assert np.isfinite(S.psi(ref, np.zeros(200)))


class ModeleFixe:                                   # se comporte comme un pyfunc : renvoie moy_4s x facteur
    def __init__(self, facteur):
        self.facteur = facteur

    def predict(self, X):
        return X['moy_4s'].to_numpy() * self.facteur


def jeu(semaines=10, series=50):
    lignes = []
    for s in pd.date_range('2017-01-02', periods=semaines, freq='7D'):
        for i in range(series):
            lignes.append({'semaine': s, 'magasin': i % 54 + 1, 'perissable': i % 2, 'moy_4s': 100.0,
                           'ventes': 100.0, 'ventes_s1': 100.0, 'promo': 0, 'promo_relative': 0.0})
    df = pd.DataFrame(lignes)
    import variables as V
    for v in V.VARIABLES:
        if v not in df:
            df[v] = 0.0
    return df


COUT = {'rupture': 2.0, 'invendu_perissable': 3.0, 'invendu_non_perissable': 0.3}


def test_surveiller_modele_parfait():
    r = S.surveiller(jeu(), ModeleFixe(1.0), {'perissable': 0, 'non_perissable': 0}, COUT)
    assert r['semaine'] == '2017-03-06' and r['wmape'] == 0 and r['cout_mad'] == 0


def test_cout_sur_penalise_le_surplus_perissable():
    k0 = {'perissable': 0, 'non_perissable': 0}
    assert S.cout_sur(jeu(), ModeleFixe(1.1), k0, COUT) > S.cout_sur(jeu(), ModeleFixe(1.0), k0, COUT)
