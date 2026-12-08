# adapte de tp-mlops/src/entrainer.py (TP2) et tp-mlops/src/train_complet.py (TP3)
# Etape "train" : LightGBM sur le jeu d'entrainement uniquement (validation et test jamais vus).
# Ouvre l'execution MLflow (parametres, tags de tracabilite) ; evaluate.py la complete (metriques, modele).
import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')               # MLflow affiche un emoji : la console Windows (cp1252) plante sinon
os.environ.setdefault('MLFLOW_DISABLE_AGENT_HINT', '1')
import subprocess

import joblib
import mlflow
import numpy as np
import pandas as pd
import yaml
from lightgbm import LGBMRegressor
from sklearn.compose import TransformedTargetRegressor

import variables as V
from modeles import ModeleRatio

P = yaml.safe_load(open('params.yaml', encoding='utf-8'))['train']
df = pd.read_parquet('data/features/features.parquet')
tr = df[df['jeu'] == 'train']

reglages = dict(objective=P['objective'], n_estimators=P['n_estimators'],
                learning_rate=P['learning_rate'], num_leaves=P['num_leaves'],
                min_child_samples=P['min_child_samples'], colsample_bytree=P['colsample_bytree'],
                subsample=0.8, subsample_freq=1, random_state=P['graine'], verbose=-1)
if P['cible'] == 'ratio':      # ventes / niveau recent : voir src/modeles.py (corrige le biais negatif)
    modele = ModeleRatio(categorical_feature=V.CATEGORIELLES, **reglages)
    modele.fit(V.X(tr), tr[V.CIBLE])
else:
    lgbm = LGBMRegressor(**reglages)
    if P['cible'] == 'log':    # les ventes vont de 0 a des dizaines de milliers : le log egalise les series
        modele = TransformedTargetRegressor(regressor=lgbm, func=np.log1p, inverse_func=np.expm1)
    else:                      # brute
        modele = lgbm
    modele.fit(V.X(tr), tr[V.CIBLE], categorical_feature=V.CATEGORIELLES)   # magasin, rayon... = categories

os.makedirs('models', exist_ok=True)
joblib.dump(modele, 'models/model.pkl')

# --- MLflow : une execution par entrainement
mlflow.set_tracking_uri(os.environ.get('MLFLOW_TRACKING_URI', 'http://127.0.0.1:5000'))
mlflow.set_experiment('ventes-j2')
nom = f"lgbm-{P['cible']}-{P['objective']}-{P['num_leaves']}f-{P['n_estimators']}a-lr{P['learning_rate']}"
with mlflow.start_run(run_name=nom) as run:
    mlflow.log_params({**P, 'modele': 'lightgbm', 'variables': len(V.VARIABLES),
                       'lignes_train': len(tr)})
    md5 = yaml.safe_load(open('data/raw.dvc'))['outs'][0]['md5']
    mlflow.set_tags({'commit': subprocess.getoutput('git rev-parse --short HEAD'),   # tracabilite du code
                     'donnees': f'v1-donnees ({md5[:8]})',                           # et des donnees
                     'dvc_exp': os.environ.get('DVC_EXP_NAME', 'workspace')})
json.dump({'run_id': run.info.run_id, 'nom': nom}, open('models/run.json', 'w'))
print(f'train : {nom}, {len(tr)} lignes, run MLflow {run.info.run_id}')
