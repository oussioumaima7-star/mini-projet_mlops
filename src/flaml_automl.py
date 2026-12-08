# adapte de tp-mlops/src/flaml_automl.py (TP6)
# Recherche automatique FLAML, comparee a la regle des 4 semaines et au modele manuel (src/train.py).
# Differences avec le TP6 :
#   - regression (et plus classification), metrique 'mae' : l'erreur absolue = numerateur du WMAPE
#   - validation TEMPORELLE fournie explicitement (X_val), au lieu du decoupage aleatoire par defaut
#   - meme bilan que le modele manuel (src/bilan.py) : metriques, regle de commande, criteres
# Usage : python src/flaml_automl.py   (serveur MLflow lance, apres dvc repro)
import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
os.environ.setdefault('MLFLOW_DISABLE_AGENT_HINT', '1')
import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd
import yaml
from flaml import AutoML

import variables as V
from bilan import afficher, bilan, metriques_mlflow

P = yaml.safe_load(open('params.yaml', encoding='utf-8'))
REF = json.load(open('reports/baseline.json', encoding='utf-8'))
MAX_ITER, BUDGET = 30, 900           # budget en essais (reproductible, TP6), plafonne a 15 min

df = pd.read_parquet('data/features/features.parquet')
tr, va = df[df['jeu'] == 'train'], df[df['jeu'] == 'validation']

a = AutoML()
a.fit(V.X(tr), tr[V.CIBLE], X_val=V.X(va), y_val=va[V.CIBLE], task='regression', metric='mae',
      estimator_list=['lgbm', 'rf', 'extra_tree'], max_iter=MAX_ITER, time_budget=BUDGET,
      seed=42, verbose=0)
print('modele retenu :', a.best_estimator, a.best_config)

modele = a.model.estimator                          # le modele sous-jacent (LightGBM, foret...)
df['prevision'] = np.clip(modele.predict(V.X(df)), 0, None)
res = bilan(df, P, REF)
afficher('FLAML', res, REF)

mlflow.set_tracking_uri(os.environ.get('MLFLOW_TRACKING_URI', 'http://127.0.0.1:5000'))
mlflow.set_experiment('ventes')
with mlflow.start_run(run_name=f'flaml-{a.best_estimator}-{MAX_ITER}-essais'):
    mlflow.log_params({'outil': 'flaml', 'max_iter': MAX_ITER, 'time_budget': BUDGET,
                       'modele': a.best_estimator, 'cible': 'brute', **{f'k_{g}': v for g, v in
                                                                        res['k_commande'].items()}})
    mlflow.log_params({f'flaml_{k}': v for k, v in a.best_config.items()})
    mlflow.log_metrics(metriques_mlflow(res))
    mlflow.set_tags({'statut': 'accepte' if res['accepte'] else 'refuse', 'outil': 'automl'})
    mlflow.sklearn.log_model(modele, name='model', input_example=V.X(va.head(3)),
                             serialization_format='cloudpickle',    # skops refuse LightGBM (TP6)
                             registered_model_name='ventes-flaml')
json.dump(res, open('reports/flaml.json', 'w', encoding='utf-8'), indent=2)
