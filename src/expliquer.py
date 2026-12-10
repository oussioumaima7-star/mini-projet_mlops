# adapte de tp-mlops/src/xai_commun.py, xai_global.py, xai_local.py, xai_lime.py, equite.py,
# journaliser.py et du garde-fou de flow_xai.py (TP8)
# Explicabilite et equite du champion (models:/ventes@champion), sur le jeu de test.
#  - SHAP : le LightGBM prevoit log(ratio) (perte Tweedie) ; prevision = niveau x exp(base + somme des
#    contributions). Une contribution SHAP est donc un FACTEUR multiplicatif sur la moyenne des 4 semaines.
#  - LIME : explication locale de la prevision en unites, stabilite sur 5 graines et 2 voisinages (TP8).
#  - Fairlearn MetricFrame : WMAPE et biais par groupe reel (perissable, type de magasin), modele et regle.
#  - Garde-fou (flow_xai.py) : aucune variable ne doit peser plus de 60 % de l'importance.
# Usage (racine, MLflow lance, apres dvc repro) : python src/expliquer.py
import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
os.environ.setdefault('MLFLOW_DISABLE_AGENT_HINT', '1')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd
import shap
import yaml
from fairlearn.metrics import MetricFrame
from lime.lime_tabular import LimeTabularExplainer
from mlflow import MlflowClient

import metriques
import variables as V
from modeles import niveau

SORTIE = 'reports/xai'
os.makedirs(SORTIE, exist_ok=True)
P = yaml.safe_load(open('params.yaml', encoding='utf-8'))
mlflow.set_tracking_uri(os.environ.get('MLFLOW_TRACKING_URI', 'http://127.0.0.1:5000'))
version = MlflowClient().get_model_version_by_alias('ventes', 'champion')
modele = mlflow.sklearn.load_model('models:/ventes@champion')        # l'objet ModeleRatio lui-meme
lgbm = modele.modele_

df = pd.read_parquet('data/features/features.parquet')
test = df[df['jeu'] == 'test'].copy()
train = df[df['jeu'] == 'train']
Xte = V.X(test)
test['prevision'] = np.clip(modele.predict(Xte), 0, None)
test['regle'] = test['moy_4s'].fillna(0)

# Cas test (equivalent du cas "Mme Benali" du TP8) : un rayon perissable en promotion, derniere semaine
cas_ligne = test[(test['magasin'] == 44) & (test['rayon'] == 'DAIRY')].sort_values('semaine').iloc[[-1]]
CAS = V.X(cas_ligne)
resume = {'version_champion': version.version, 'lignes_test': len(test),
          'cas': {'magasin': 44, 'rayon': 'DAIRY', 'semaine': str(cas_ligne['semaine'].iloc[0].date()),
                  'ventes_reelles': float(cas_ligne['ventes'].iloc[0]),
                  'regle_4_semaines': float(cas_ligne['regle'].iloc[0]),
                  'prevision': round(float(modele.predict(CAS)[0]), 1)}}

# --- 1. SHAP global (xai_global.py) : 2 000 lignes du test
ex = shap.TreeExplainer(lgbm)
echantillon = Xte.sample(2000, random_state=0)
sv = ex(echantillon)
imp = pd.Series(np.abs(sv.values).mean(0), index=echantillon.columns).sort_values(ascending=False)
resume['shap_importance'] = imp.round(4).head(10).to_dict()
shap.plots.beeswarm(sv, max_display=15, show=False)
plt.title('SHAP : effet sur log(ventes / niveau recent)')
plt.tight_layout(); plt.savefig(f'{SORTIE}/shap_global.png', dpi=110); plt.close('all')
# dependance : la promotion relative (effet attendu : croissant)
plt.scatter(echantillon['promo_relative'], np.exp(sv[:, 'promo_relative'].values), s=8,
            c=echantillon['perissable'], cmap='coolwarm')
plt.xscale('symlog'); plt.xlabel('promo / promo moyenne des 4 semaines'); plt.ylabel('facteur SHAP (x)')
plt.axhline(1, color='grey', lw=0.8); plt.colorbar(label='perissable')
plt.tight_layout(); plt.savefig(f'{SORTIE}/shap_promo.png', dpi=110); plt.close('all')

# --- 2. SHAP local (xai_local.py) : la somme des contributions redonne la prevision
e = ex(CAS)[0]
facteurs = pd.Series(np.exp(e.values), index=CAS.columns)
reconstitue = float(niveau(CAS)[0] * np.exp(e.base_values + e.values.sum()))
resume['cas']['shap'] = {
    'niveau_recent': round(float(niveau(CAS)[0]), 1), 'facteur_moyen': round(float(np.exp(e.base_values)), 4),
    'facteurs_principaux': facteurs.reindex(facteurs.sub(1).abs().sort_values(ascending=False).index)
                                   .head(6).round(4).to_dict(),
    'prevision_reconstituee': round(reconstitue, 1)}
assert abs(reconstitue - resume['cas']['prevision']) < 0.5, 'SHAP ne redonne pas la prevision'
shap.plots.waterfall(e, max_display=10, show=False)
plt.title('Magasin 44, DAIRY : contributions en log(ratio)')
plt.tight_layout(); plt.savefig(f'{SORTIE}/shap_cas.png', dpi=110); plt.close('all')

# --- 3. LIME (xai_lime.py) : prevision en unites ; stabilite sur 5 graines et 2 voisinages
noms = list(CAS.columns)
# LIME ne supporte pas les valeurs manquantes (ventes_s52 vide pour les series de moins d'un an) :
# pour LIME seulement, on les remplace par la mediane de l'entrainement (LightGBM, lui, les gere).
Xlime = V.X(train.sample(20000, random_state=0))
medianes = Xlime.median()
Xlime = Xlime.fillna(medianes)
CAS_LIME = CAS.fillna(medianes)
predire = lambda a: modele.predict(pd.DataFrame(a, columns=noms))   # noqa: E731
stabilite = {}
for n in [1000, 5000]:
    poids = []
    for graine in range(5):
        exl = LimeTabularExplainer(Xlime.values, feature_names=noms, mode='regression',
                                   categorical_features=[noms.index(c) for c in V.CATEGORIELLES],
                                   random_state=graine, discretize_continuous=True)
        el = exl.explain_instance(CAS_LIME.values[0], predire, num_features=6, num_samples=n)
        poids.append({regle: round(w, 1) for regle, w in el.as_list()})
    stabilite[n] = poids
    tetes = [max(p, key=lambda r: abs(p[r])) for p in poids]
    print(f'LIME {n} voisins : regle principale par graine -> {tetes}')
resume['lime'] = {'regles_graine0_5000': stabilite[5000][0],
                  'regle_principale_identique_5_graines': {
                      n: len({max(p, key=lambda r: abs(p[r])) for p in poids}) == 1
                      for n, poids in stabilite.items()}}


# --- 4. Equite (equite.py) : MetricFrame sur des groupes REELS, modele et regle des 4 semaines
def wmape(y, p):
    return metriques.wmape(np.asarray(y), np.asarray(p))


def biais(y, p):
    return metriques.biais(np.asarray(y), np.asarray(p))


groupes = {'perissable': test['perissable'].map({1: 'perissable', 0: 'non perissable'}),
           'type_magasin': test['type_magasin']}
equite = {}
for nom, g in groupes.items():
    lignes = {}
    for qui, col in [('modele', 'prevision'), ('regle', 'regle')]:
        mf = MetricFrame(metrics={'wmape': wmape, 'biais': biais}, y_true=test['ventes'], y_pred=test[col],
                         sensitive_features=g)
        lignes[qui] = mf
    tab = pd.concat({q: m.by_group for q, m in lignes.items()}, axis=1).round(4)
    print(f'\nEquite par {nom} :\n{tab.to_string()}')
    tab.to_csv(f'{SORTIE}/equite_{nom}.csv')
    equite[nom] = {'ecart_wmape_modele': round(float(lignes['modele'].difference()['wmape']), 4),
                   'ecart_wmape_regle': round(float(lignes['regle'].difference()['wmape']), 4),
                   'groupes_ou_modele_pire_que_regle': [str(i) for i in tab.index
                                                        if tab.loc[i, ('modele', 'wmape')] > tab.loc[i, ('regle', 'wmape')]]}
resume['equite'] = equite

# --- 5. Garde-fou (flow_xai.py) : aucune variable n'ecrase les autres
part = float(imp.iloc[0] / imp.sum())
resume['garde_fou'] = {'variable_principale': imp.index[0], 'part': round(part, 3), 'respecte': part <= 0.6}
json.dump(resume, open('reports/explicabilite.json', 'w', encoding='utf-8'), indent=2, ensure_ascii=False,
          default=str)
print(json.dumps({k: resume[k] for k in ['cas', 'garde_fou', 'equite']}, indent=1, ensure_ascii=False,
                 default=str))

# --- 6. Journal MLflow (journaliser.py) : graphiques, metrique d'equite, fiche modele
mlflow.set_experiment('explicabilite')
with mlflow.start_run(run_name=f'xai-champion-v{version.version}'):
    mlflow.log_param('version_champion', version.version)
    for f in sorted(os.listdir(SORTIE)):
        mlflow.log_artifact(f'{SORTIE}/{f}', artifact_path='explications')
    mlflow.log_artifact('reports/explicabilite.json')
    mlflow.log_metrics({'ecart_wmape_type_magasin': equite['type_magasin']['ecart_wmape_modele'],
                        'ecart_wmape_perissable': equite['perissable']['ecart_wmape_modele'],
                        'part_variable_principale': part})
    if os.path.exists('MODEL_CARD.md'):
        mlflow.log_artifact('MODEL_CARD.md')
    mlflow.set_tag('revue', 'a valider par le chef de rayon')
print('explications, equite et fiche modele journalisees dans MLflow (experience "explicabilite")')
