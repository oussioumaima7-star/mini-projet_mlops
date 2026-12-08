# Exploration chiffree des pieges des donnees Favorita (jalon J1).
# Ce script ne fait PAS partie du pipeline DVC : il sert a verifier, chiffres a l'appui,
# les regles de nettoyage qui seront codees dans src/prepare.py, et a alimenter CADRAGE.md.
# Usage : .venv\Scripts\python.exe analyses\exploration.py   -> reports/exploration.json
import json
import os

import pandas as pd

RAW = 'data/raw'
res = {}

tr = pd.read_csv(f'{RAW}/train.csv', parse_dates=['date'],
                 dtype={'store_nbr': 'int16', 'family': 'category',
                        'sales': 'float32', 'onpromotion': 'int32'})
stores = pd.read_csv(f'{RAW}/stores.csv')
hol = pd.read_csv(f'{RAW}/holidays_events.csv', parse_dates=['date'])
oil = pd.read_csv(f'{RAW}/oil.csv', parse_dates=['date'])

# 1. Taille et bornes
res['lignes'] = len(tr)
res['magasins'] = int(tr.store_nbr.nunique())
res['rayons'] = int(tr.family.nunique())
res['premiere_date'] = str(tr.date.min().date())
res['derniere_date'] = str(tr.date.max().date())
res['dernier_jour_semaine'] = tr.date.max().day_name()

# 2. Dates absentes du fichier (ex. 25 decembre)
toutes = pd.date_range(tr.date.min(), tr.date.max())
res['dates_absentes'] = [str(d.date()) for d in toutes.difference(tr.date.unique())]

# 3. onpromotion avant / apres 2014-04-01
promo = tr.groupby(tr.date.dt.to_period('M'))['onpromotion'].sum()
res['premier_mois_avec_promo'] = str(promo[promo > 0].index.min())
res['promo_non_nulle_avant_2014_04'] = int((tr.loc[tr.date < '2014-04-01', 'onpromotion'] > 0).sum())

# 4. Jours de fermeture : tous les rayons d'un magasin a 0 le meme jour
jour = tr.groupby(['store_nbr', 'date'], observed=True)['sales'].sum().reset_index()
ferme = jour[jour.sales == 0]
premiere_vente = jour[jour.sales > 0].groupby('store_nbr').date.min()
avant_ouverture = ferme.date < ferme.store_nbr.map(premiere_vente)
ETUDE = '2014-04-07'                                 # debut de la periode d'etude (promos fiables)
res['jours_fermes'] = len(ferme)
res['jours_fermes_periode_etude'] = int((ferme.date >= ETUDE).sum())
res['jours_fermes_avant_ouverture'] = int(avant_ouverture.sum())
# le 2013-01-01 est ferme partout : un magasin "ouvert en cours de route" vend pour la 1re fois apres le 2 janvier
tardifs = premiere_vente[premiere_vente > '2013-01-02']
res['magasins_ouverts_en_cours_de_route'] = {int(k): str(v.date()) for k, v in tardifs.items()}
res['jours_fermes_1er_janvier'] = int(((ferme.date.dt.month == 1) & (ferme.date.dt.day == 1)
                                       & ~avant_ouverture).sum())
autres = ferme[~avant_ouverture & ~((ferme.date.dt.month == 1) & (ferme.date.dt.day == 1))]
res['jours_fermes_autres'] = len(autres)
res['jours_fermes_autres_par_magasin'] = {int(k): int(v) for k, v in
                                         autres.store_nbr.value_counts().head(8).items()}
m18 = autres[autres.store_nbr == 18].date
if len(m18):
    res['magasin_18_fermeture'] = [str(m18.min().date()), str(m18.max().date())]

# 5. Rayons a 0 pendant >= 56 jours d'affilee dans un magasin ouvert
ouvert = tr.merge(ferme[['store_nbr', 'date']].assign(_f=1), how='left', on=['store_nbr', 'date'])
ouvert = ouvert[ouvert._f.isna()].drop(columns='_f')
ouvert = ouvert.sort_values(['store_nbr', 'family', 'date']).reset_index(drop=True)
nul = ouvert.sales == 0
cle = ouvert.store_nbr.astype(str) + '|' + ouvert.family.astype(str)
debut_run = (~nul) | (cle != cle.shift()) | (nul != nul.shift())
run = debut_run.cumsum()
longueur = run.map(run.value_counts())
longs = nul & (longueur >= 56)
etude = ouvert.date >= ETUDE
res['lignes_zero_run_56j'] = int(longs.sum())
res['lignes_zero_run_56j_periode_etude'] = int((longs & etude).sum())
res['part_zero_run_56j_periode_etude'] = round(float((longs & etude).sum() / etude.sum()), 4)
res['sensibilite_seuil_periode_etude'] = {s: int((nul & (longueur >= s) & etude).sum()) for s in (28, 56, 90)}
p13 = ouvert[(ouvert.family == 'PRODUCE') & (ouvert.date.dt.year == 2013)]
res['produce_2013_part_zero_jours_ouverts'] = round(float((p13.sales == 0).mean()), 4)
p13 = tr[(tr.family == 'PRODUCE') & (tr.date.dt.year == 2013)]
res['produce_2013_part_zero_toutes_lignes'] = round(float((p13.sales == 0).mean()), 4)
res['zero_run_56j_par_rayon_top'] = {str(k): int(v) for k, v in
                                     ouvert.loc[longs & etude, 'family'].value_counts().head(8).items()}

# 6. Jours feries
res['feries_types'] = hol.type.value_counts().to_dict()
res['feries_locale'] = hol.locale.value_counts().to_dict()
res['feries_transferred'] = int(hol.transferred.sum())
res['feries_terremoto'] = int(hol.description.str.contains('Terremoto').sum())
res['villes_feries_locaux_inconnues'] = sorted(set(hol.loc[hol.locale == 'Local', 'locale_name'])
                                               - set(stores.city))
res['etats_feries_regionaux_inconnus'] = sorted(set(hol.loc[hol.locale == 'Regional', 'locale_name'])
                                                - set(stores.state))

# 7. Petrole : trous
res['petrole_valeurs_manquantes'] = int(oil.dcoilwtico.isna().sum())
res['petrole_jours_ouvres_absents'] = int(len(pd.date_range(oil.date.min(), oil.date.max(), freq='B')
                                              .difference(oil.date)))

# 8. Taille de la maille hebdomadaire (lundi -> dimanche), du 2014-04-07 au 2017-08-13
f = ouvert[(ouvert.date >= '2014-04-07') & (ouvert.date <= '2017-08-13') & ~longs.values]
sem = f.groupby([f.date.dt.to_period('W-SUN'), 'store_nbr', 'family'], observed=True).size()
res['lignes_hebdo'] = len(sem)
res['series_hebdo'] = int(sem.reset_index()[['store_nbr', 'family']].drop_duplicates().shape[0])
res['semaines'] = int(sem.index.get_level_values(0).nunique())

os.makedirs('reports', exist_ok=True)
json.dump(res, open('reports/exploration.json', 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
print(json.dumps(res, indent=2, ensure_ascii=False))
