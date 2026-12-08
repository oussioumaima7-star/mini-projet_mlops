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

P = yaml.safe_load(open('params.yaml', encoding='utf-8'))
COUT, VAL = P['cout'], P['validation']
REF = json.load(open('reports/baseline.json', encoding='utf-8'))
RUN = json.load(open('models/run.json'))

df = pd.read_parquet('data/features/features.parquet')
modele = joblib.load('models/model.pkl')
df['prevision'] = np.clip(modele.predict(V.X(df)), 0, None)      # une commande n'est jamais negative

# Regle de commande : k par groupe, choisi sur la validation (voir src/metriques.py)
K = metriques.calibrer(df[df['jeu'] == 'validation'], COUT, 'prevision', **P['commande'])
df['commande'] = metriques.commander(df, K, 'prevision')


def mesurer(d):
    """WMAPE et biais : qualite de la PREVISION. Couts : ceux de la COMMANDE (la decision metier)."""
    a, b = metriques.toutes(d, COUT, 'prevision'), metriques.toutes(d, COUT, 'commande')
    return {**{k: v for k, v in a.items() if not k.startswith('cout')},
            **{k: v for k, v in b.items() if k.startswith('cout')}, 'biais_commande': b['biais']}


res = {jeu: mesurer(df[df['jeu'] == jeu]) for jeu in ['validation', 'test']}
res['k_commande'] = K
t, r = res['test'], REF['test']
criteres = {
    'wmape_sous_seuil': t['wmape'] <= VAL['seuil_wmape'],
    'cout_reduit': t['cout_mad'] <= (1 - VAL['gain_cout_min']) * r['cout_mad'],
    'perissables_pas_pires': (t['wmape_perissable'] <= r['wmape_perissable']
                              and t['cout_mad_perissable'] <= r['cout_mad_perissable']),
}
# Controle d'honnetete : la regle des 4 semaines avec le MEME type d'ajustement (k regle sur la validation).
# Montre quelle part du gain vient du modele et quelle part vient seulement de l'ajustement.
df['regle'] = df['moy_4s'].fillna(0)
K_REGLE = metriques.calibrer(df[df['jeu'] == 'validation'], COUT, 'regle', **P['commande'])
df['regle_ajustee'] = metriques.commander(df, K_REGLE, 'regle')
res['regle_ajustee_test'] = {'k': K_REGLE, **{k: v for k, v in metriques.toutes(
    df[df['jeu'] == 'test'], COUT, 'regle_ajustee').items() if k.startswith('cout')}}
res['gain_mad_test'] = round(r['cout_mad'] - t['cout_mad'], 0)
res['gain_pct_test'] = round(1 - t['cout_mad'] / r['cout_mad'], 4)
res['criteres'] = criteres
res['accepte'] = all(criteres.values())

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
    for jeu in ['validation', 'test']:
        mlflow.log_metrics({f'{jeu}_{k}': v for k, v in res[jeu].items() if k != 'lignes'})
    mlflow.log_params({f'k_{g}': v for g, v in K.items()})        # la regle de commande fait partie du modele servi
    mlflow.log_metric('regle_ajustee_test_cout_mad', res['regle_ajustee_test']['cout_mad'])
    mlflow.log_metrics({'gain_mad_test': res['gain_mad_test'], 'gain_pct_test': res['gain_pct_test'],
                        'regle_test_wmape': r['wmape'], 'regle_test_cout_mad': r['cout_mad']})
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
for jeu in ['validation', 'test']:
    m = res[jeu]
    print(f"  {jeu:10s} WMAPE {m['wmape']:.2%} (regle {REF[jeu]['wmape']:.2%})  biais {m['biais']:+.2%}  "
          f"cout {m['cout_mad']:,.0f} MAD (regle {REF[jeu]['cout_mad']:,.0f})")
print(f"  regle de commande k = {K} ; regle 4 semaines ajustee pareil : {res['regle_ajustee_test']['cout_mad']:,.0f} MAD")
print(f"  gain test : {res['gain_mad_test']:,.0f} MAD ({res['gain_pct_test']:.1%})  criteres {criteres}")
print('  modele ACCEPTE et enregistre (registre "ventes")' if res['accepte'] else
      '  modele REFUSE : non enregistre au registre')
