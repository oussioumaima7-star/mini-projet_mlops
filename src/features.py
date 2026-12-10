# Etape "features" (nouvelle au J2 ; structure des etapes reprise de tp-mlops/src/preparer.py, TP2)
# Construit, pour chaque magasin x rayon x semaine S, les variables connues AU MOMENT DE COMMANDER S :
#   - ventes passees uniquement (S-1 et avant) : lags et moyennes mobiles  -> pas de fuite
#   - ce qui est planifie pour S : promotions, jours ouverts, jours feries, jours de paie
#   - contexte : prix du petrole de la semaine S-1, type et cluster du magasin
# Sorties : data/features/features.parquet (semaines observees : entrainement, validation, test)
#           data/serving/prochaine_semaine.parquet (J3) : les variables de la SEMAINE A PREVOIR
#           (celle qui suit les dernieres ventes connues) pour chaque serie ; l'API y ajoute ce que
#           le client fournit (promotions prevues, jours d'ouverture).
import json
import os

import numpy as np
import pandas as pd
import yaml

P = yaml.safe_load(open('params.yaml', encoding='utf-8'))
F = P['features']

df = pd.read_parquet('data/prepared/ventes_hebdo.parquet')
stores = pd.read_csv('data/raw/stores.csv')
hol = pd.read_csv('data/raw/holidays_events.csv', parse_dates=['date'])
oil = pd.read_csv('data/raw/oil.csv', parse_dates=['date'])

# --- 1. Grille complete serie x semaine : "S-1" doit etre la semaine du calendrier, meme absente
semaines = np.sort(df['semaine'].unique())
prochaine = semaines[-1] + np.timedelta64(7, 'D')         # la semaine a prevoir (J3) : S* = derniere + 1
series = df[['magasin', 'rayon']].drop_duplicates()
grille = series.merge(pd.DataFrame({'semaine': np.append(semaines, prochaine)}), how='cross')
g = grille.merge(df, on=['magasin', 'rayon', 'semaine'], how='left')
g = g.sort_values(['magasin', 'rayon', 'semaine']).reset_index(drop=True)
par_serie = g.groupby(['magasin', 'rayon'], sort=False)

passe = par_serie['ventes'].shift(1)                     # tout part de S-1 : jamais la semaine predite
g['passe'] = passe
for k in F['lags']:
    g[f'ventes_s{k}'] = par_serie['ventes'].shift(k)
for w in F['fenetres']:
    g[f'moy_{w}s'] = g.groupby(['magasin', 'rayon'], sort=False)['passe'].transform(
        lambda s, w=w: s.rolling(w, min_periods=1).mean())
g['ecart_type_8s'] = g.groupby(['magasin', 'rayon'], sort=False)['passe'].transform(
    lambda s: s.rolling(8, min_periods=2).std())
g['promo_s1'] = par_serie['promo'].shift(1)
g['promo_moy_4s'] = g.groupby(['magasin', 'rayon'], sort=False)['promo_s1'].transform(
    lambda s: s.rolling(4, min_periods=1).mean())
g['promo_relative'] = g['promo'] / (g['promo_moy_4s'] + 1)   # promo de S comparee aux semaines passees
g['jours_ouverts_s1'] = par_serie['jours_ouverts'].shift(1)
g = g.drop(columns='passe')

# --- 2. Calendrier : jours feries rattaches au bon magasin
stores = stores.rename(columns={'store_nbr': 'magasin', 'type': 'type_magasin'})
# transferred=True : le jour n'est PAS chome (la fete est deplacee, ligne "Transfer")
chome = hol[hol['type'].isin(['Holiday', 'Transfer', 'Additional', 'Bridge']) & ~hol['transferred']]
evenement = hol[(hol['type'] == 'Event') & ~hol['description'].str.contains('Terremoto')]
seisme = hol[hol['description'].str.contains('Terremoto')]
travaille = hol[hol['type'] == 'Work Day']                     # samedi travaille pour compenser un pont


def jours_par_magasin(h, nom):
    """Nombre de jours de h, par magasin et par semaine, selon la portee National / Regional / Local."""
    morceaux = []
    for portee, col in [('National', None), ('Regional', 'state'), ('Local', 'city')]:
        x = h[h['locale'] == portee][['date', 'locale_name']].drop_duplicates()
        if col is None:
            m = x.merge(stores[['magasin']], how='cross')
        else:
            m = x.merge(stores[['magasin', col]], left_on='locale_name', right_on=col)
        morceaux.append(m[['magasin', 'date']])
    j = pd.concat(morceaux).drop_duplicates()
    j['semaine'] = j['date'].dt.to_period('W-SUN').dt.start_time
    return j.groupby(['magasin', 'semaine']).size().rename(nom)


for h, nom in [(chome, 'jours_feries'), (evenement, 'jours_evenement'),
               (seisme, 'jours_seisme'), (travaille, 'jours_travailles_exceptionnels')]:
    g = g.join(jours_par_magasin(h, nom), on=['magasin', 'semaine'])
    g[nom] = g[nom].fillna(0).astype('int16')

# Jours de paie du secteur public (le 15 et le dernier jour du mois) tombant dans la semaine
jours = pd.date_range(semaines.min(), pd.Timestamp(prochaine) + pd.Timedelta(days=6))
paie = jours[(jours.day == 15) | jours.is_month_end]
paie = pd.Series(1, index=paie.to_period('W-SUN').start_time).groupby(level=0).sum()
g['jours_paie'] = g['semaine'].map(paie).fillna(0).astype('int16')
g['semaine_annee'] = g['semaine'].dt.isocalendar().week.astype('int16')
g['mois'] = g['semaine'].dt.month.astype('int16')

# --- 3. Petrole : trous completes par la valeur de la veille, moyenne de la semaine S-1
oil = oil.set_index('date').reindex(pd.date_range(oil['date'].min(), oil['date'].max()))
oil['dcoilwtico'] = oil['dcoilwtico'].ffill().bfill()
petrole = oil['dcoilwtico'].groupby(oil.index.to_period('W-SUN').start_time).mean()
g['petrole_s1'] = (g['semaine'] - pd.Timedelta(weeks=1)).map(petrole)

# --- 4. Magasin : type (A-E) et cluster ; variables categorielles
g = g.merge(stores[['magasin', 'type_magasin', 'cluster', 'city', 'state']], on='magasin', how='left')

# La semaine a prevoir est mise de cote ; on ne garde que les semaines reellement observees
a_prevoir = g[g['semaine'] == prochaine].copy()
g = g[g['ventes'].notna()].reset_index(drop=True)

# --- 5. Codes entiers fixes pour les categories (la meme table servira a l'API, J3)
codes = {c: sorted(g[c].astype(str).unique()) for c in ['rayon', 'type_magasin', 'city', 'state']}
for c, valeurs in codes.items():
    g[f'{c}_code'] = g[c].astype(str).map({v: i for i, v in enumerate(valeurs)}).astype('int16')
g['perissable'] = g['perissable'].astype('int8')
os.makedirs('reports', exist_ok=True)
json.dump(codes, open('reports/categories.json', 'w', encoding='utf-8'), indent=1, ensure_ascii=False)

os.makedirs('data/features', exist_ok=True)
g.to_parquet('data/features/features.parquet', index=False)

# --- 6. Semaine a prevoir (API) : memes colonnes ; promo, promo_relative et jours_ouverts restent vides,
#        c'est le client qui les fournit (promotions planifiees, jours d'ouverture prevus)
perissables = set(P['cout']['rayons_perissables'])
a_prevoir['perissable'] = a_prevoir['rayon'].isin(perissables).astype('int8')
for c, valeurs in codes.items():
    a_prevoir[f'{c}_code'] = a_prevoir[c].astype(str).map({v: i for i, v in enumerate(valeurs)}).astype('int16')
a_prevoir = a_prevoir.drop(columns=['ventes', 'jeu', 'jours_observes'])[
    [c for c in g.columns if c not in ('ventes', 'jeu', 'jours_observes')]]
os.makedirs('data/serving', exist_ok=True)
a_prevoir.to_parquet('data/serving/prochaine_semaine.parquet', index=False)
print(f'serving : semaine a prevoir {pd.Timestamp(prochaine).date()}, {len(a_prevoir)} series')
print(f'features : {len(g)} lignes, {g.shape[1]} colonnes')
print(g.drop(columns=['ventes']).isna().mean().round(3)[lambda s: s > 0].to_string())
