# adapte de tp-mlops/src/preparer.py (TP2)
# Etape "prepare" : donnees brutes journalieres -> table hebdomadaire propre, magasin x rayon.
# Les pieges sont traites explicitement (chiffres : reports/exploration.json) :
#   1. jours de fermeture (tous les rayons d'un magasin a 0) -> retires, jours ouverts gardes en variable
#   2. rayons non tenus (>= seuil_zero_jours zeros d'affilee, magasin ouvert) -> retires (pas une demande nulle)
#   3. promotions non enregistrees avant 2014-04-01 -> on commence au lundi 2014-04-07
#   4. derniere semaine incomplete -> on s'arrete au dimanche 2017-08-13
#   5. decoupage TEMPOREL : 8 semaines de test, 8 de validation, le reste en entrainement
import os

import pandas as pd
import yaml

P = yaml.safe_load(open('params.yaml', encoding='utf-8'))
D, C = P['donnees'], P['decoupage']
PERISSABLES = set(P['cout']['rayons_perissables'])

tr = pd.read_csv('data/raw/train.csv', parse_dates=['date'],
                 dtype={'store_nbr': 'int16', 'family': 'category',
                        'sales': 'float64', 'onpromotion': 'int32'})
n0 = len(tr)

# 1. Jours de fermeture : ventes totales du magasin nulles ce jour-la
total = tr.groupby(['store_nbr', 'date'])['sales'].transform('sum')
ferme = total == 0
tr = tr[~ferme]

# 2. Rayons non tenus : series de zeros >= seuil, calculees sur TOUT l'historique
#    (une serie de zeros commencee avant la periode d'etude compte en entier)
tr = tr.sort_values(['store_nbr', 'family', 'date']).reset_index(drop=True)
nul = tr['sales'] == 0
serie = (tr['store_nbr'] != tr['store_nbr'].shift()) | (tr['family'] != tr['family'].shift())
run = (serie | (nul != nul.shift())).cumsum()
non_tenu = nul & (run.map(run.value_counts()) >= D['seuil_zero_jours'])
tr = tr[~non_tenu]

# 3 et 4. Periode d'etude
tr = tr[(tr['date'] >= D['debut']) & (tr['date'] <= D['fin'])]

# Jours ouverts par magasin et par semaine (variable gardee : une semaine avec un jour ferme vend moins)
tr['semaine'] = tr['date'].dt.to_period('W-SUN').dt.start_time      # lundi de la semaine
ouverts = (tr.drop_duplicates(['store_nbr', 'date'])
             .groupby(['store_nbr', 'semaine']).size().rename('jours_ouverts'))

# Agregation hebdomadaire par magasin x rayon
hebdo = (tr.groupby(['store_nbr', 'family', 'semaine'], observed=True)
           .agg(ventes=('sales', 'sum'), promo=('onpromotion', 'sum'), jours_observes=('date', 'size'))
           .reset_index()
           .join(ouverts, on=['store_nbr', 'semaine'])
           .rename(columns={'store_nbr': 'magasin', 'family': 'rayon'}))
hebdo['rayon'] = hebdo['rayon'].astype(str)
hebdo['perissable'] = hebdo['rayon'].isin(PERISSABLES)

# 5. Decoupage temporel
semaines = sorted(hebdo['semaine'].unique())
debut_test = semaines[-C['semaines_test']]
debut_val = semaines[-C['semaines_test'] - C['semaines_validation']]
hebdo['jeu'] = 'train'
hebdo.loc[hebdo['semaine'] >= debut_val, 'jeu'] = 'validation'
hebdo.loc[hebdo['semaine'] >= debut_test, 'jeu'] = 'test'

os.makedirs('data/prepared', exist_ok=True)
hebdo.to_parquet('data/prepared/ventes_hebdo.parquet', index=False)

print(f'prepare : {n0} lignes journalieres, {int(ferme.sum())} retirees (magasin ferme), '
      f'{int(non_tenu.sum())} retirees (rayon non tenu)')
print(f'prepare : {len(hebdo)} lignes hebdomadaires, '
      f'{hebdo.groupby(["magasin", "rayon"]).ngroups} series, {len(semaines)} semaines')
print(f'prepare : validation a partir du {debut_val.date()}, test du {debut_test.date()} au {semaines[-1].date() + pd.Timedelta(days=6)}')
print(hebdo['jeu'].value_counts().to_string())
