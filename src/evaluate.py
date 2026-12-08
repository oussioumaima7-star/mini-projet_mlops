# adapte de tp-mlops/src/evaluer.py (TP2) et de la regle de validation de tp-mlops/pipeline.py (TP2)
# Etape "evaluate" : metriques du modele sur la validation et le test, comparees a la regle des
# 4 semaines (reports/baseline.json), avec le MEME code (src/metriques.py).
# Regle de validation (CADRAGE.md, section 7) : le modele n'est enregistre au registre "ventes"
# que si, sur le test, WMAPE <= seuil, cout <= (1 - gain_cout_min) x cout de la regle,
# et pas pire que la regle sur les rayons perissables (WMAPE et cout). Sinon : refuse.
import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')               # MLflow affiche un emoji : la console Windows (cp1252) plante sinon
os.environ.setdefault('MLFLOW_DISABLE_AGENT_HINT', '1')

import joblib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd
import yaml

import metriques
import variables as V
from bilan import afficher, bilan, metriques_mlflow

P = yaml.safe_load(open('params.yaml', encoding='utf-8'))
COUT = P['cout']
REF = json.load(open('reports/baseline.json', encoding='utf-8'))
RUN = json.load(open('models/run.json'))

df = pd.read_parquet('data/features/features.parquet')
modele = joblib.load('models/model.pkl')
df['prevision'] = np.clip(modele.predict(V.X(df)), 0, None)      # une commande n'est jamais negative

res = bilan(df, P, REF)          # metriques, regle de commande, criteres : src/bilan.py (commun avec l'AutoML)
K, criteres, r = res['k_commande'], res['criteres'], REF['test']

json.dump(res, open('reports/metrics.json', 'w', encoding='utf-8'), indent=2)
test = df[df['jeu'] == 'test']
metriques.par_rayon(test, COUT).to_csv('reports/evaluate_par_rayon.csv', index=False)

# Graphique : total hebdomadaire reel, regle des 4 semaines (= moy_4s) et modele, validation + test
d = df[df['jeu'] != 'train']
tot = d.groupby('semaine')[['ventes', 'regle', 'prevision']].sum() / 1e6
ax = tot.plot(figsize=(9, 4), style=['-', '--', '-o'])
ax.axvline(test['semaine'].min(), color='grey', lw=0.8)
ax.set_ylabel("millions d'unites / semaine")
ax.legend(['ventes reelles', 'regle 4 semaines', 'modele']); ax.set_title('validation | test')
plt.tight_layout(); plt.savefig('reports/evaluate.png', dpi=110)

# --- MLflow : on complete l'execution ouverte par train.py
mlflow.set_tracking_uri(os.environ.get('MLFLOW_TRACKING_URI', 'http://127.0.0.1:5000'))
with mlflow.start_run(run_id=RUN['run_id']):
    mlflow.log_metrics(metriques_mlflow(res))
    mlflow.log_params({f'k_{g}': v for g, v in K.items()})        # la regle de commande fait partie du modele servi
    mlflow.log_metrics({'regle_test_wmape': r['wmape'], 'regle_test_cout_mad': r['cout_mad']})
    mlflow.log_artifact('reports/evaluate.png')
    mlflow.log_artifact('reports/evaluate_par_rayon.csv')
    mlflow.set_tags({'statut': 'accepte' if res['accepte'] else 'refuse',
                     **{f'critere_{k}': str(v) for k, v in criteres.items()}})
    exemple = V.X(test.head(3))
    mlflow.sklearn.log_model(modele, name='model', input_example=exemple,
                             serialization_format='cloudpickle',          # skops refuse LightGBM (TP6)
                             code_paths=['src/modeles.py'],               # la classe ModeleRatio voyage avec le modele
                             registered_model_name='ventes' if res['accepte'] else None)

print(f"evaluate : {RUN['nom']}")
afficher('modele', res, REF)
print('  -> enregistre au registre "ventes"' if res['accepte'] else '  -> non enregistre au registre')
