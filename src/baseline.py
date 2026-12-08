# adapte de tp-mlops/src/evaluer.py (TP2)
# Etape "baseline" : la regle actuelle de l'enseigne, "commander la moyenne des 4 dernieres semaines".
# C'est la reference que le modele (J2) doit battre ; elle est evaluee sur les memes semaines
# de validation et de test, avec les memes metriques (src/metriques.py).
#
# Regle appliquee : pour la semaine S, moyenne des ventes des semaines S-1 a S-4 qui existent
# (une semaine absente = magasin ferme toute la semaine ou rayon non tenu : elle n'est pas comptee).
# Sans aucune semaine observee dans la fenetre, la regle commande 0 (cas compte et affiche).
import json
import os

import matplotlib
matplotlib.use('Agg')                                      # pas de fenetre graphique
import matplotlib.pyplot as plt
import pandas as pd
import yaml

import metriques

P = yaml.safe_load(open('params.yaml', encoding='utf-8'))
N, COUT = P['baseline']['fenetre_semaines'], P['cout']

df = pd.read_parquet('data/prepared/ventes_hebdo.parquet')

# Grille complete magasin x rayon x semaine, pour que "S-1 a S-4" soient des semaines du calendrier
semaines = pd.Index(sorted(df['semaine'].unique()), name='semaine')
large = df.pivot_table(index='semaine', columns=['magasin', 'rayon'], values='ventes').reindex(semaines)
regle = large.rolling(N, min_periods=1).mean().shift(1)    # shift(1) : uniquement le passe, pas de fuite
regle = regle.stack(['magasin', 'rayon'], future_stack=True).rename('prevision').reset_index()
df = df.merge(regle, on=['semaine', 'magasin', 'rayon'], how='left')
df['sans_historique'] = df['prevision'].isna()
df['prevision'] = df['prevision'].fillna(0.0)

res = {}
for jeu in ['validation', 'test']:
    d = df[df['jeu'] == jeu]
    res[jeu] = metriques.toutes(d, COUT) | {
        'sans_historique': int(d['sans_historique'].sum()),
        'du': str(d['semaine'].min().date()),
        'au': str((d['semaine'].max() + pd.Timedelta(days=6)).date())}

os.makedirs('reports', exist_ok=True)
json.dump(res, open('reports/baseline.json', 'w', encoding='utf-8'), indent=2)
test = df[df['jeu'] == 'test']
metriques.par_rayon(test, COUT).to_csv('reports/baseline_par_rayon.csv', index=False)

# Graphique : ventes reelles et regle des 4 semaines, total de toutes les series, par semaine
tot = df[df['semaine'] >= '2016-06-01'].groupby('semaine')[['ventes', 'prevision']].sum() / 1e6
ax = tot.plot(figsize=(9, 4), style=['-', '--'])
ax.axvspan(test['semaine'].min(), test['semaine'].max(), alpha=0.15, label='test')
ax.set_ylabel('millions d\'unites / semaine'); ax.legend(['ventes reelles', 'regle 4 semaines', 'test'])
plt.tight_layout(); plt.savefig('reports/baseline.png', dpi=110)

print('baseline :', json.dumps(res, indent=2))
