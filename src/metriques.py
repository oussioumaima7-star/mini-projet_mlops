# adapte de tp-mlops/src/evaluer.py (TP2) : le calcul des metriques, isole pour etre partage
# par baseline.py (J1) et evaluate.py (J2), afin de comparer le modele et la regle a l'identique.
import numpy as np
import pandas as pd


def wmape(y, p):
    """Erreur absolue totale rapportee aux ventes totales (metrique principale)."""
    return float(np.abs(y - p).sum() / y.sum())


def biais(y, p):
    """> 0 : on commande trop (invendus) ; < 0 : pas assez (ruptures)."""
    return float((p - y).sum() / y.sum())


def cout_mad(y, p, perissable, c):
    """Cout de l'ecart en MAD : rupture si p < y, invendu (perissable ou non) si p > y."""
    manque = np.clip(y - p, 0, None)
    exces = np.clip(p - y, 0, None)
    prix_exces = np.where(perissable, c['invendu_perissable'], c['invendu_non_perissable'])
    return float((manque * c['rupture'] + exces * prix_exces).sum())


def toutes(df, c, col_pred='prevision'):
    """Metriques globales, puis par groupe perissable / non perissable."""
    y, p = df['ventes'].to_numpy(), df[col_pred].to_numpy()
    per = df['perissable'].to_numpy()
    res = {'wmape': round(wmape(y, p), 4), 'biais': round(biais(y, p), 4),
           'cout_mad': round(cout_mad(y, p, per, c), 0), 'lignes': int(len(df))}
    for nom, masque in [('perissable', per), ('non_perissable', ~per)]:
        res[f'wmape_{nom}'] = round(wmape(y[masque], p[masque]), 4)
        res[f'cout_mad_{nom}'] = round(cout_mad(y[masque], p[masque], per[masque], c), 0)
    return res


def par_rayon(df, c, col_pred='prevision'):
    """Tableau WMAPE / biais / cout par rayon, pour le rapport."""
    lignes = []
    for rayon, g in df.groupby('rayon', observed=True):
        y, p = g['ventes'].to_numpy(), g[col_pred].to_numpy()
        lignes.append({'rayon': rayon, 'ventes': round(float(y.sum()), 0),
                       'wmape': round(wmape(y, p), 4) if y.sum() > 0 else np.nan,
                       'biais': round(biais(y, p), 4) if y.sum() > 0 else np.nan,
                       'cout_mad': round(cout_mad(y, p, g['perissable'].to_numpy(), c), 0)})
    return pd.DataFrame(lignes).sort_values('cout_mad', ascending=False)
