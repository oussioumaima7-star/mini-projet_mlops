# adapte de tp-mlops/rollback3.py (TP3)
# Retour arriere par alias : "champion" repasse sur une version precedente du registre, sans
# reentrainer ni redeployer. L'API (J3) charge models:/ventes@champion : au prochain demarrage
# elle sert l'ancienne version.
# Usage : python src/retour_arriere.py           -> champion passe sur la version acceptee precedente
#         python src/retour_arriere.py 3         -> champion passe sur la version 3
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
os.environ.setdefault('MLFLOW_DISABLE_AGENT_HINT', '1')
import mlflow
import pandas as pd
from mlflow import MlflowClient

NOM = 'ventes'
mlflow.set_tracking_uri(os.environ.get('MLFLOW_TRACKING_URI', 'http://127.0.0.1:5000'))
c = MlflowClient()
sys.path.insert(0, 'src')
import variables as V                                             # noqa: E402

# Une ligne de test fixe (magasin 44, GROCERY I, derniere semaine) pour voir la prevision changer
df = pd.read_parquet('data/features/features.parquet')
cas = df[(df['magasin'] == 44) & (df['rayon'] == 'GROCERY I')].tail(1)


def prevoir():
    v = c.get_model_version_by_alias(NOM, 'champion')
    m = mlflow.pyfunc.load_model(f'models:/{NOM}@champion')      # chargement par ALIAS
    return v.version, float(m.predict(V.X(cas))[0])


avant, p_avant = prevoir()
if len(sys.argv) > 1:
    cible = sys.argv[1]
else:                                                             # la version precedente du registre
    versions = sorted(int(v.version) for v in c.search_model_versions(f"name='{NOM}'"))
    plus_anciennes = [v for v in versions if v < int(avant)]
    if not plus_anciennes:
        raise SystemExit(f'la version {avant} est la plus ancienne : pas de retour arriere possible')
    cible = str(plus_anciennes[-1])
c.set_registered_model_alias(NOM, 'champion', cible)
apres, p_apres = prevoir()
print(f"magasin 44, GROCERY I, semaine du {cas['semaine'].iloc[0].date()} : ventes reelles "
      f"{cas['ventes'].iloc[0]:,.0f}")
print(f'champion v{avant} : prevision {p_avant:,.0f}')
print(f'retour arriere -> champion v{apres} : prevision {p_apres:,.0f}')
print(f'pour revenir : python src/retour_arriere.py {avant}')
