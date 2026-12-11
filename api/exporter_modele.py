"""Exporte le modele champion et ce qu'il faut pour le servir dans api/models/ (mode MODELE_SOURCE=dossier).

Nouveau au J3 (pas d'equivalent au TP10, ou models/model.pkl etait copie a la main, cf.
tp-mlops/creer_fraude_api.ps1). Un seul paquet coherent :
  models/champion/              le modele MLflow (models:/ventes@champion), avec src/modeles.py
  models/meta.json              version du registre, run, coefficients k de la regle de commande
  models/prochaine_semaine.parquet  variables de la semaine a prevoir (etape DVC features)
  models/categories.json        codes des rayons, villes, regions, types de magasin
  models/surveillance.csv       journal du flow hebdomadaire (J4), affiche par /tableau-de-bord
A relancer apres chaque promotion d'un nouveau champion (le flow hebdomadaire du J4 le fera).
Usage (depuis la racine du projet, serveur MLflow lance) : python api/exporter_modele.py
"""
import json
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
os.environ.setdefault('MLFLOW_DISABLE_AGENT_HINT', '1')
import mlflow
from mlflow import MlflowClient

import argparse                                   # noqa: E402

# J4 : --version et --sortie servent a construire l'image d'une autre version (demonstration kind,
# rolling update puis rollout undo). Sans option : le champion dans api/models (flow hebdomadaire).
a = argparse.ArgumentParser()
a.add_argument('--version', help='version du registre (defaut : celle qui porte l\'alias champion)')
a.add_argument('--sortie', default='api/models')
args = a.parse_args()
NOM, ALIAS, SORTIE = 'ventes', 'champion', args.sortie

mlflow.set_tracking_uri(os.environ.get('MLFLOW_TRACKING_URI', 'http://127.0.0.1:5000'))
c = MlflowClient()
v = c.get_model_version(NOM, args.version) if args.version else c.get_model_version_by_alias(NOM, ALIAS)
run = c.get_run(v.run_id)

if os.path.exists(f'{SORTIE}/champion'):
    shutil.rmtree(f'{SORTIE}/champion')           # dossier genere par ce script, jamais edite a la main
os.makedirs(SORTIE, exist_ok=True)
mlflow.artifacts.download_artifacts(f'models:/{NOM}/{v.version}', dst_path=f'{SORTIE}/champion')
shutil.copy('data/serving/prochaine_semaine.parquet', SORTIE)
shutil.copy('reports/categories.json', SORTIE)
if os.path.exists('reports/surveillance.csv'):    # J4 : le tableau de bord /tableau-de-bord de l'API
    shutil.copy('reports/surveillance.csv', SORTIE)

meta = {'nom': NOM, 'version': v.version, 'run_id': v.run_id,
        'run': run.data.tags.get('mlflow.runName'),
        'k': {'perissable': float(run.data.params['k_perissable']),
              'non_perissable': float(run.data.params['k_non_perissable'])},
        'test_wmape': run.data.metrics.get('test_wmape'),
        'commit': run.data.tags.get('commit')}
json.dump(meta, open(f'{SORTIE}/meta.json', 'w', encoding='utf-8'), indent=2)
print(f'export : {NOM} version {v.version} ({meta["run"]}) -> {SORTIE}/ ; k = {meta["k"]}')
