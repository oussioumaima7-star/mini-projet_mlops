# Bilan commun d'un modele (manuel, FLAML ou H2O) : memes metriques, meme regle de commande,
# memes criteres d'acceptation (CADRAGE.md, section 7), pour que la comparaison soit honnete.
# Extrait de src/evaluate.py (lui-meme adapte de tp-mlops/src/evaluer.py et pipeline.py, TP2).
import metriques


def bilan(df, P, REF):
    """df doit contenir : ventes, perissable, jeu, moy_4s et la colonne 'prevision' du modele."""
    COUT, VAL = P['cout'], P['validation']
    val = df['jeu'] == 'validation'
    # Regle de commande : k par groupe, choisi sur la validation uniquement
    K = metriques.calibrer(df[val], COUT, 'prevision', **P['commande'])
    df['commande'] = metriques.commander(df, K, 'prevision')

    def mesurer(d):
        """WMAPE et biais : qualite de la PREVISION. Couts : ceux de la COMMANDE."""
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
    # Controle d'honnetete : la regle des 4 semaines avec le MEME type d'ajustement
    df['regle'] = df['moy_4s'].fillna(0)
    k_regle = metriques.calibrer(df[val], COUT, 'regle', **P['commande'])
    df['regle_ajustee'] = metriques.commander(df, k_regle, 'regle')
    res['regle_ajustee_test'] = {'k': k_regle, **{k: v for k, v in metriques.toutes(
        df[df['jeu'] == 'test'], COUT, 'regle_ajustee').items() if k.startswith('cout')}}
    res['gain_mad_test'] = round(r['cout_mad'] - t['cout_mad'], 0)
    res['gain_pct_test'] = round(1 - t['cout_mad'] / r['cout_mad'], 4)
    res['criteres'] = criteres
    res['accepte'] = all(criteres.values())
    return res


def metriques_mlflow(res):
    """Les memes noms de metriques MLflow pour tous les modeles (comparaison dans l'interface)."""
    m = {}
    for jeu in ['validation', 'test']:
        m.update({f'{jeu}_{k}': v for k, v in res[jeu].items() if k != 'lignes'})
    m.update({'gain_mad_test': res['gain_mad_test'], 'gain_pct_test': res['gain_pct_test'],
              'regle_ajustee_test_cout_mad': res['regle_ajustee_test']['cout_mad']})
    return m


def afficher(nom, res, REF):
    for jeu in ['validation', 'test']:
        m = res[jeu]
        print(f"  {jeu:10s} WMAPE {m['wmape']:.2%} (regle {REF[jeu]['wmape']:.2%})  biais {m['biais']:+.2%}  "
              f"cout {m['cout_mad']:,.0f} MAD (regle {REF[jeu]['cout_mad']:,.0f})")
    print(f"  regle de commande k = {res['k_commande']} ; regle 4 semaines ajustee pareil : "
          f"{res['regle_ajustee_test']['cout_mad']:,.0f} MAD")
    print(f"  gain test : {res['gain_mad_test']:,.0f} MAD ({res['gain_pct_test']:.1%})  criteres {res['criteres']}")
    print(f'  {nom} ACCEPTE' if res['accepte'] else f'  {nom} REFUSE')
