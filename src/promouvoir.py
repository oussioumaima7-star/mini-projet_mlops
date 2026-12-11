# adapte de tp-mlops/register.py (TP1) et tp-mlops/src/promouvoir.py (TP6)
# Pose l'alias "champion" sur le meilleur modele ACCEPTE (criteres du cadrage atteints sur le test).
# Le choix entre modeles acceptes se fait sur la VALIDATION (cout de la commande), jamais sur le test :
# choisir le meilleur de N executions sur le test reviendrait a regler le modele sur le test.
# Candidats : modele manuel et FLAML (experience "ventes"). H2O est exclu de la production :
# il depend du serveur Java H2O et perd ses modeles a chaque redemarrage (constate au TP6).
# Usage : python src/promouvoir.py            -> choisit et promeut
#         python src/promouvoir.py --voir     -> affiche le classement sans rien changer
import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
os.environ.setdefault('MLFLOW_DISABLE_AGENT_HINT', '1')
import mlflow
from mlflow import MlflowClient

NOM = 'ventes'
mlflow.set_tracking_uri(os.environ.get('MLFLOW_TRACKING_URI', 'http://127.0.0.1:5000'))
c = MlflowClient()

runs = mlflow.search_runs(experiment_names=['ventes'],
                          filter_string="tags.statut = 'accepte'",
                          order_by=['metrics.validation_cout_mad ASC'])
# H2O exclu ici (et non dans le filtre MLflow : les executions sans parametre "outil" en seraient ecartees)
if 'params.outil' in runs:
    runs = runs[runs['params.outil'].fillna('') != 'h2o']
# J4 : le flow hebdomadaire evalue des modeles sur d'autres fenetres (donnees.fin anterieures) ; leurs couts
# de validation ne sont pas comparables. On ne garde que les executions evaluees sur la fenetre ACTUELLE,
# reconnue au cout de la regle des 4 semaines sur leur test (identique pour une meme fenetre).
REF = json.load(open('reports/baseline.json', encoding='utf-8'))['test']['cout_mad']
if 'metrics.regle_test_cout_mad' in runs:
    runs = runs[runs['metrics.regle_test_cout_mad'].round() == round(REF)]
if runs.empty:
    raise SystemExit('aucun modele accepte : rien a promouvoir')
colonnes = ['tags.mlflow.runName', 'metrics.validation_cout_mad', 'metrics.validation_wmape',
            'metrics.test_wmape', 'metrics.test_cout_mad']
print(runs[colonnes].head(10).to_string(index=False))
if '--voir' in sys.argv:
    raise SystemExit

meilleur = runs.iloc[0]
# la version du registre "ventes" qui vient de cette execution (FLAML : on l'y enregistre)
versions = [v for v in c.search_model_versions(f"name='{NOM}'") if v.run_id == meilleur.run_id]
mv = versions[0] if versions else mlflow.register_model(f'runs:/{meilleur.run_id}/model', NOM)
ancien = None
try:
    ancien = c.get_model_version_by_alias(NOM, 'champion').version
except Exception:
    pass                                            # premiere promotion : pas encore de champion
c.set_registered_model_alias(NOM, 'champion', mv.version)
c.update_model_version(NOM, mv.version, description=(
    f"{meilleur['tags.mlflow.runName']} - validation : cout {meilleur['metrics.validation_cout_mad']:,.0f} MAD, "
    f"WMAPE {meilleur['metrics.validation_wmape']:.2%} ; test : WMAPE {meilleur['metrics.test_wmape']:.2%}, "
    f"cout {meilleur['metrics.test_cout_mad']:,.0f} MAD"))
print(f"\n{NOM} : version {mv.version} ({meilleur['tags.mlflow.runName']}) promue champion"
      + (f' (avant : version {ancien})' if ancien else ''))
