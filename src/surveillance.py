# Surveillance hebdomadaire du modele en service : WMAPE de la semaine arrivee et PSI (derive).
# Nouveau au J4 (le TP7 ne mesurait pas de derive : il rejouait le pipeline et verifiait un seuil F1).
# Fonctions pures, appelees par le flow Prefect (flows/reentrainement.py) et testees a part.
import numpy as np
import pandas as pd

import metriques
import variables as V

# Variables suivies par le PSI. Pas le petrole ni le calendrier : sur une seule semaine ils ne prennent
# qu'une valeur, et leur PSI serait toujours enorme sans rien dire du modele.
SUIVIES = ['ventes_s1', 'moy_4s', 'promo', 'promo_relative', 'prevision']


def psi(reference, actuelle, classes=10, eps=1e-4):
    """Population Stability Index : sum (a - e) x ln(a / e) sur les deciles de la reference.
    < 0,1 : stable ; 0,1 a 0,2 : a surveiller ; > 0,2 : derive importante."""
    reference, actuelle = pd.Series(reference).dropna(), pd.Series(actuelle).dropna()
    bornes = np.unique(np.quantile(reference, np.linspace(0, 1, classes + 1)))
    if len(bornes) < 3:                     # variable presque constante (ex. promo souvent a 0)
        bornes = np.unique(np.concatenate([bornes, [reference.max() + 1]]))
    bornes[0], bornes[-1] = -np.inf, np.inf
    e = np.histogram(reference, bornes)[0] / len(reference)
    a = np.histogram(actuelle, bornes)[0] / max(len(actuelle), 1)
    e, a = np.clip(e, eps, None), np.clip(a, eps, None)
    return float(np.sum((a - e) * np.log(a / e)))


def prevoir(modele, k, df):
    """Prevision du modele (pyfunc MLflow) et commande avec SA regle (k du run qui l'a produit)."""
    d = df.copy()
    d['prevision'] = np.clip(np.asarray(modele.predict(V.X(d))).ravel(), 0, None)
    d['commande'] = metriques.commander(d, k, 'prevision')
    d['regle'] = d['moy_4s'].fillna(0)
    return d


def surveiller(df, modele, k, cout, semaines_reference=52):
    """La semaine la plus recente de df (celle qui vient d'arriver) face aux semaines precedentes."""
    semaine = df['semaine'].max()
    debut_ref = semaine - pd.Timedelta(weeks=semaines_reference)
    ref = prevoir(modele, k, df[(df['semaine'] < semaine) & (df['semaine'] >= debut_ref)])
    act = prevoir(modele, k, df[df['semaine'] == semaine])
    m, r = metriques.toutes(act, cout, 'prevision'), metriques.toutes(act, cout, 'regle')
    return {
        'semaine': str(semaine.date()),
        'lignes': len(act),
        'wmape': round(m['wmape'], 4), 'biais': round(m['biais'], 4),
        'wmape_regle': round(r['wmape'], 4),
        'cout_mad': round(metriques.toutes(act, cout, 'commande')['cout_mad'], 0),
        'cout_mad_regle': round(r['cout_mad'], 0),
        'psi': {v: round(psi(ref[v], act[v]), 4) for v in SUIVIES},
    }


def cout_sur(df, modele, k, cout):
    """Cout de la commande d'un modele sur un jeu donne (pour comparer champion et candidat)."""
    return metriques.toutes(prevoir(modele, k, df), cout, 'commande')['cout_mad']
