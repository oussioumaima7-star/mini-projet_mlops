# adapte de tp-mlops/flow_mlops.py (TP7)
# Reentrainement hebdomadaire, chaque lundi : nouvelle semaine de ventes -> dvc repro -> surveillance du
# champion (WMAPE, PSI) -> alerte Node-RED si derive -> promotion si le candidat est au moins aussi bon
# -> export pour l'API. Ajouts par rapport au TP7 : surveillance, alerte HTTP, decision champion/candidat.
#
# Usage (depuis la racine, venv actif, serveurs MLflow 5000 et Prefect 4200 lances) :
#   python flows/reentrainement.py --servir            deploiement planifie : chaque lundi a 6 h
#   python flows/reentrainement.py 2017-07-23          un cycle a la main (semaine finissant ce dimanche)
#   python flows/reentrainement.py 2017-08-13 --derive derive simulee (soutenance) : alerte Node-RED
# Simulation : les donnees s'arretent au 2017-08-13 ; un cycle "arrive" une semaine en fixant donnees.fin.
import datetime as dt
import json
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
os.environ.setdefault('MLFLOW_DISABLE_AGENT_HINT', '1')
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(RACINE)
sys.path.insert(0, os.path.join(RACINE, 'src'))

import mlflow                                         # noqa: E402
import pandas as pd                                   # noqa: E402
import requests                                       # noqa: E402
import yaml                                           # noqa: E402
from mlflow import MlflowClient                       # noqa: E402
from prefect import flow, get_run_logger, task        # noqa: E402

import surveillance                                   # noqa: E402

NOM = 'ventes'
mlflow.set_tracking_uri(os.environ.get('MLFLOW_TRACKING_URI', 'http://127.0.0.1:5000'))


def lire_params():
    return yaml.safe_load(open('params.yaml', encoding='utf-8'))


def derniere_semaine_disponible() -> str:
    """En service reel : le dernier dimanche complet des ventes recues (derniere ligne de train.csv)."""
    with open('data/raw/train.csv', 'rb') as f:
        f.seek(-200, os.SEEK_END)
        jour = dt.date.fromisoformat(f.read().decode().strip().splitlines()[-1].split(',')[1])
    return str(jour - dt.timedelta(days=(jour.weekday() + 1) % 7))   # dimanche precedent (ou le jour meme)


@task
def fixer_semaine(semaine_fin: str):
    """Seule modification de params.yaml : donnees.fin (le dernier dimanche des ventes disponibles)."""
    dt.date.fromisoformat(semaine_fin)
    if dt.date.fromisoformat(semaine_fin).weekday() != 6:
        raise ValueError(f'{semaine_fin} n\'est pas un dimanche')
    texte = open('params.yaml', encoding='utf-8').read()
    nouveau = re.sub(r"(\n  fin: )'[\d-]+'", rf"\1'{semaine_fin}'", texte, count=1)
    open('params.yaml', 'w', encoding='utf-8').write(nouveau)
    get_run_logger().info(f'donnees.fin = {semaine_fin}')


@task(retries=2, retry_delay_seconds=10)              # 2 reessais en cas d'echec (TP7)
def rejouer_pipeline():
    # sys.executable -m dvc : marche meme si le worker ne voit pas dvc.exe dans le PATH (TP7)
    r = subprocess.run([sys.executable, '-m', 'dvc', 'repro'], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    get_run_logger().info(r.stdout[-1500:])
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-800:])


def charger_champion():
    c = MlflowClient()
    v = c.get_model_version_by_alias(NOM, 'champion')
    p = c.get_run(v.run_id).data.params
    k = {'perissable': float(p['k_perissable']), 'non_perissable': float(p['k_non_perissable'])}
    return v, mlflow.pyfunc.load_model(f'models:/{NOM}@champion'), k


FACTEUR_DERIVE = 4      # derive simulee (soutenance) : promotions de la semaine arrivee multipliees par 4


@task
def surveiller_champion(P, simuler_derive: bool = False):
    """Le champion EN SERVICE (avant toute promotion) face a la semaine qui vient d'arriver.
    simuler_derive : pour la demonstration seulement, les promotions de la semaine arrivee sont
    multipliees par 4 (une campagne massive non prevue) AVANT la surveillance ; ni les donnees, ni
    l'entrainement, ni la decision de promotion ne sont touches."""
    v, modele, k = charger_champion()
    df = pd.read_parquet('data/features/features.parquet')
    if simuler_derive:
        derniere = df['semaine'] == df['semaine'].max()
        df.loc[derniere, 'promo'] = df.loc[derniere, 'promo'] * FACTEUR_DERIVE
        df.loc[derniere, 'promo_relative'] = df.loc[derniere, 'promo'] / (df.loc[derniere, 'promo_moy_4s'] + 1)
        get_run_logger().warning(f'DERIVE SIMULEE : promotions de la semaine arrivee x{FACTEUR_DERIVE}')
    res = surveillance.surveiller(df, modele, k, P['cout'], P['surveillance']['semaines_reference'])
    res['version_champion'] = v.version
    res['simulee'] = simuler_derive
    S = P['surveillance']
    res['alertes'] = [f'PSI {var} = {x:.2f} > {S["seuil_psi"]}' for var, x in res['psi'].items()
                      if x > S['seuil_psi']]
    if res['wmape'] > S['seuil_wmape_semaine']:
        res['alertes'].append(f'WMAPE {res["wmape"]:.1%} > {S["seuil_wmape_semaine"]:.0%}')
    if res['wmape'] > res['wmape_regle']:
        res['alertes'].append(f'WMAPE {res["wmape"]:.1%} pire que la regle des 4 semaines '
                              f'({res["wmape_regle"]:.1%})')
    if simuler_derive and res['alertes']:
        res['alertes'] = [f'[SIMULATION] {a}' for a in res['alertes']]
    get_run_logger().info(f"semaine {res['semaine']} : champion v{v.version} WMAPE {res['wmape']:.2%} "
                          f"(regle {res['wmape_regle']:.2%}), PSI max {max(res['psi'].values()):.3f}, "
                          f"alertes : {res['alertes'] or 'aucune'}")
    return res


@task
def alerter(res, P):
    """POST vers Node-RED (TP7) si une alerte est levee. Node-RED absent : on journalise, sans echouer."""
    if not res['alertes']:
        return 'pas d\'alerte'
    try:
        r = requests.post(P['surveillance']['alerte_url'], json={
            'source': 'reentrainement-ventes', 'semaine': res['semaine'],
            'version_champion': res['version_champion'], 'wmape': res['wmape'],
            'wmape_regle': res['wmape_regle'], 'psi': res['psi'], 'alertes': res['alertes']}, timeout=5)
        r.raise_for_status()
        get_run_logger().warning(f'alerte envoyee a Node-RED : {res["alertes"]}')
        return 'alerte envoyee'
    except requests.RequestException as e:
        get_run_logger().error(f'Node-RED injoignable ({type(e).__name__}) : alerte non transmise')
        return 'alerte non transmise'


@task
def decider(P, forcer: bool):
    """Promotion : candidat ACCEPTE (criteres du cadrage) et cout <= champion x (1 + tolerance),
    les deux mesures sur la MEME fenetre de test, la plus recente, jamais vue par l'un ni l'autre."""
    log = get_run_logger()
    met, run = json.load(open('reports/metrics.json')), json.load(open('models/run.json'))
    c = MlflowClient()
    if not met['accepte']:
        log.warning(f'candidat refuse ({met["criteres"]}) : le champion reste en service')
        return {'decision': 'refuse', 'candidat': None}
    cand = [v for v in c.search_model_versions(f"name='{NOM}'") if v.run_id == run['run_id']][0]
    df = pd.read_parquet('data/features/features.parquet')
    test = df[df['jeu'] == 'test']
    cout_cand = met['test']['cout_mad']
    v, modele, k = charger_champion()
    cout_champ = surveillance.cout_sur(test, modele, k, P['cout'])
    seuil = cout_champ * (1 + P['surveillance']['tolerance_promotion'])
    promu = forcer or cout_cand <= seuil
    log.info(f'test {test["semaine"].min().date()} -> {test["semaine"].max().date()} : candidat v{cand.version} '
             f'{cout_cand:,.0f} MAD, champion v{v.version} {cout_champ:,.0f} MAD'
             + (' (promotion forcee : mise en service initiale)' if forcer else ''))
    if promu:
        c.set_registered_model_alias(NOM, 'champion', cand.version)
        c.update_model_version(NOM, cand.version, description=(
            f"promu par le flow hebdomadaire (donnees jusqu'au {P['donnees']['fin']}) : cout test "
            f"{cout_cand:,.0f} MAD contre {cout_champ:,.0f} MAD pour la version {v.version}"))
        log.info(f'version {cand.version} promue champion (avant : {v.version})')
    else:
        log.info(f'candidat v{cand.version} plus cher que le champion : la version {v.version} reste en service')
    return {'decision': 'promu' if promu else 'garde', 'candidat': cand.version, 'ancien': v.version,
            'cout_candidat': cout_cand, 'cout_champion': round(cout_champ, 0)}


@task
def exporter_pour_api():
    """Copie du champion et de la nouvelle semaine a prevoir dans api/models (image Docker, tests)."""
    r = subprocess.run([sys.executable, 'api/exporter_modele.py'], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-800:])
    get_run_logger().info(r.stdout[-400:])


@task
def journaliser(res, decision, P):
    """Une ligne par cycle : reports/surveillance.csv (versionne) et une execution MLflow."""
    # une derive simulee a sa propre ligne : elle ne remplace jamais la ligne du vrai cycle
    fin = P['donnees']['fin'] + (' (derive simulee)' if res['simulee'] else '')
    ligne = {'donnees_fin': fin, 'semaine': res['semaine'],
             'version_champion': res['version_champion'], 'wmape': res['wmape'], 'biais': res['biais'],
             'wmape_regle': res['wmape_regle'], 'cout_mad': res['cout_mad'],
             'cout_mad_regle': res['cout_mad_regle'],
             **{f'psi_{k}': x for k, x in res['psi'].items()},
             'alertes': ' ; '.join(res['alertes']), **{k: decision.get(k) for k in
                                                       ['decision', 'candidat', 'cout_candidat', 'cout_champion']}}
    chemin = 'reports/surveillance.csv'
    anciennes = pd.read_csv(chemin, dtype=str) if os.path.exists(chemin) else pd.DataFrame()
    if not anciennes.empty:
        anciennes = anciennes[anciennes['donnees_fin'] != ligne['donnees_fin']]   # cycle rejoue : remplace
    pd.concat([anciennes, pd.DataFrame([ligne]).astype(str)]).to_csv(chemin, index=False)
    mlflow.set_experiment('surveillance')
    with mlflow.start_run(run_name=f"semaine {res['semaine']}" + (' (derive simulee)' if res['simulee'] else '')):
        mlflow.log_params({'donnees_fin': P['donnees']['fin'], 'version_champion': res['version_champion'],
                           'decision': decision['decision'], 'candidat': decision.get('candidat')})
        mlflow.log_metrics({'wmape': res['wmape'], 'wmape_regle': res['wmape_regle'],
                            'cout_mad': res['cout_mad'], 'cout_mad_regle': res['cout_mad_regle'],
                            **{f'psi_{k}': x for k, x in res['psi'].items()}})
        mlflow.set_tags({'alerte': str(bool(res['alertes'])), 'derive_simulee': str(res['simulee'])})


@flow(name='reentrainement-ventes', log_prints=True)
def reentrainement(semaine_fin: str | None = None, forcer_promotion: bool = False,
                   simuler_derive: bool = False):
    semaine_fin = semaine_fin or derniere_semaine_disponible()
    fixer_semaine(semaine_fin)
    rejouer_pipeline()
    P = lire_params()
    res = surveiller_champion(P, simuler_derive)
    alerter(res, P)
    if simuler_derive:                    # demonstration : ni promotion ni export, le service ne change pas
        decision = {'decision': 'non evaluee (derive simulee)'}
    else:
        decision = decider(P, forcer_promotion)
        exporter_pour_api()
    journaliser(res, decision, P)
    return {**res, **decision}


if __name__ == '__main__':
    if '--servir' in sys.argv:            # deploiement planifie (TP7 : cron du lundi 6 h), a laisser tourner
        reentrainement.serve(name='hebdo', cron='0 6 * * 1')
    else:
        arguments = [a for a in sys.argv[1:] if not a.startswith('--')]
        reentrainement(arguments[0] if arguments else None, forcer_promotion='--forcer' in sys.argv,
                       simuler_derive='--derive' in sys.argv)
