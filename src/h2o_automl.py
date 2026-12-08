# adapte de tp-mlops/src/h2o_automl.py (TP6)
# Recherche automatique H2O, comparee a la regle des 4 semaines et au modele manuel.
# Differences avec le TP6 :
#   - regression (pas de asfactor), classement par MAE (numerateur du WMAPE)
#   - nfolds=0 + validation TEMPORELLE (validation_frame, leaderboard_frame) : la validation croisee
#     par defaut melangerait le futur et le passe
#   - XGBoost n'existe pas dans H2O sous Windows (vu au TP6) : les GBM le remplacent
#   - meme bilan que le modele manuel (src/bilan.py)
# Usage : python src/h2o_automl.py   (Java installe ; serveur MLflow lance ; apres dvc repro)
import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
os.environ.setdefault('MLFLOW_DISABLE_AGENT_HINT', '1')
import h2o
import mlflow
import mlflow.h2o
import numpy as np
import pandas as pd
import yaml
from h2o.automl import H2OAutoML

import variables as V
from bilan import afficher, bilan, metriques_mlflow

P = yaml.safe_load(open('params.yaml', encoding='utf-8'))
REF = json.load(open('reports/baseline.json', encoding='utf-8'))
MAX_MODELES, BUDGET = 10, 900        # budget en modeles (reproductible, TP6), plafonne a 15 min

h2o.init(port=54321, nthreads=-1, max_mem_size='6G')   # se connecte au serveur H2O, ou le demarre
df = pd.read_parquet('data/features/features.parquet')
X = V.X(df).assign(ventes=df[V.CIBLE].to_numpy())
h = {jeu: h2o.H2OFrame(X[df['jeu'] == jeu], destination_frame=f'ventes_{jeu}')
     for jeu in ['train', 'validation', 'test']}
for f in h.values():
    for c in V.CATEGORIELLES:                           # magasin, rayon... : categories, pas des nombres
        f[c] = f[c].asfactor()

aml = H2OAutoML(max_models=MAX_MODELES, max_runtime_secs=BUDGET, seed=42, nfolds=0,
                exclude_algos=['DeepLearning'],         # non reproductible par defaut (TP6)
                sort_metric='MAE')
aml.train(x=V.VARIABLES, y='ventes', training_frame=h['train'],
          validation_frame=h['validation'], leaderboard_frame=h['validation'])
print('projet AutoML :', aml.project_name)
lb = aml.leaderboard.as_data_frame()
print(lb[['model_id', 'mae', 'rmse']].head(8).to_string(index=False))

tout = h2o.H2OFrame(X, destination_frame='ventes_tout')
for c in V.CATEGORIELLES:
    tout[c] = tout[c].asfactor()
df['prevision'] = np.clip(aml.leader.predict(tout).as_data_frame()['predict'].to_numpy(), 0, None)
res = bilan(df, P, REF)
afficher('H2O', res, REF)

mlflow.set_tracking_uri(os.environ.get('MLFLOW_TRACKING_URI', 'http://127.0.0.1:5000'))
mlflow.set_experiment('ventes')
with mlflow.start_run(run_name=f'h2o-automl-{MAX_MODELES}-modeles'):
    mlflow.log_params({'outil': 'h2o', 'max_models': MAX_MODELES, 'max_runtime_secs': BUDGET,
                       'modele': aml.leader.model_id, 'cible': 'brute',
                       **{f'k_{g}': v for g, v in res['k_commande'].items()}})
    mlflow.log_metrics(metriques_mlflow(res))
    mlflow.set_tags({'statut': 'accepte' if res['accepte'] else 'refuse', 'outil': 'automl'})
    lb.to_csv('reports/h2o_leaderboard.csv', index=False)
    mlflow.log_artifact('reports/h2o_leaderboard.csv')
    mlflow.h2o.log_model(aml.leader, name='model', registered_model_name='ventes-h2o')
json.dump(res, open('reports/h2o.json', 'w', encoding='utf-8'), indent=2)
