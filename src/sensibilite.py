# Etape "sensibilite" (J4) : le gain en MAD depend des couts unitaires supposes au cadrage
# (rupture 2, invendu perissable 3, invendu non perissable 0,3 MAD). On les fait varier de x0,5 a x2,
# un par un puis ensemble, et on recalcule le gain du modele sur la regle actuelle.
# Dans chaque scenario, la marge k de la regle de commande est RECALIBREE sur la validation (une enseigne
# qui connait ses vrais couts recalerait k) ; le gain est mesure sur le test, puis rapporte a l'annee.
# Nouveau au J4 (pas d'equivalent dans les TP) ; reutilise src/metriques.py, comme evaluate.py.
import json

import joblib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml

import metriques
import variables as V

P = yaml.safe_load(open('params.yaml', encoding='utf-8'))
BASE, CMD = P['cout'], P['commande']
df = pd.read_parquet('data/features/features.parquet')
df = df[df['jeu'] != 'train'].copy()
df['prevision'] = np.clip(joblib.load('models/model.pkl').predict(V.X(df)), 0, None)
df['regle'] = df['moy_4s'].fillna(0)
val, test = df['jeu'] == 'validation', df['jeu'] == 'test'
semaines_test = df.loc[test, 'semaine'].nunique()
ANNEE = 52 / semaines_test

COUTS = ['rupture', 'invendu_perissable', 'invendu_non_perissable']
scenarios = [('reference (cadrage)', {})]
for c in COUTS:
    for f in [0.5, 2.0]:
        scenarios.append((f'{c} x{f:g}', {c: f}))
scenarios += [('tous les couts x0,5', {c: 0.5 for c in COUTS}),
              ('tous les couts x2', {c: 2.0 for c in COUTS}),
              ('rupture x0,5, invendus x2', {'rupture': 0.5, 'invendu_perissable': 2.0, 'invendu_non_perissable': 2.0}),
              ('rupture x2, invendus x0,5', {'rupture': 2.0, 'invendu_perissable': 0.5, 'invendu_non_perissable': 0.5})]

lignes = []
for nom, facteurs in scenarios:
    cout = {**BASE, **{c: BASE[c] * f for c, f in facteurs.items()}}

    def cout_test(col):
        return metriques.toutes(df[test], cout, col)['cout_mad']

    k_m = metriques.calibrer(df[val], cout, 'prevision', **CMD)        # k recalibre pour CES couts
    k_r = metriques.calibrer(df[val], cout, 'regle', **CMD)
    df['commande'] = metriques.commander(df, k_m, 'prevision')
    df['regle_ajustee'] = metriques.commander(df, k_r, 'regle')
    regle, ajustee, modele = cout_test('regle'), cout_test('regle_ajustee'), cout_test('commande')
    lignes.append({'scenario': nom, 'rupture': cout['rupture'], 'invendu_perissable': cout['invendu_perissable'],
                   'invendu_non_perissable': cout['invendu_non_perissable'],
                   'k_perissable': k_m['perissable'], 'k_non_perissable': k_m['non_perissable'],
                   'cout_regle': round(regle), 'cout_regle_ajustee': round(ajustee), 'cout_modele': round(modele),
                   'gain_mad_test': round(regle - modele), 'gain_pct': round(1 - modele / regle, 4),
                   'gain_mad_an': round((regle - modele) * ANNEE),
                   'gain_sur_regle_ajustee_pct': round(1 - modele / ajustee, 4)})

t = pd.DataFrame(lignes)
t.to_csv('reports/sensibilite.csv', index=False)
print(t[['scenario', 'k_perissable', 'k_non_perissable', 'cout_regle', 'cout_modele', 'gain_mad_test',
         'gain_pct', 'gain_mad_an', 'gain_sur_regle_ajustee_pct']].to_string(index=False))

res = {'semaines_test': int(semaines_test), 'gain_mad_an_reference': int(t.loc[0, 'gain_mad_an']),
       'gain_pct_min': float(t['gain_pct'].min()), 'gain_pct_max': float(t['gain_pct'].max()),
       'scenario_gain_min': t.loc[t['gain_pct'].idxmin(), 'scenario'],
       'gain_sur_regle_ajustee_pct_min': float(t['gain_sur_regle_ajustee_pct'].min()),
       'gain_toujours_positif': bool((t['gain_mad_test'] > 0).all())}
json.dump(res, open('reports/sensibilite.json', 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
print(res)

ax = t.set_index('scenario')[['gain_pct', 'gain_sur_regle_ajustee_pct']].mul(100).plot.barh(figsize=(9, 5))
ax.set_xlabel('baisse du cout des commandes (%)'); ax.invert_yaxis(); ax.axvline(0, color='grey', lw=0.8)
ax.legend(['modele contre la regle actuelle', 'modele contre la regle + meme marge k'])
ax.set_title('Sensibilite du gain aux couts unitaires supposes (test, 8 semaines)')
plt.tight_layout(); plt.savefig('reports/sensibilite.png', dpi=110)
