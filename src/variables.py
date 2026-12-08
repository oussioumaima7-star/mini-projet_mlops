# Liste unique des variables d'entree du modele : partagee par train, evaluate, l'AutoML et l'API (J3),
# pour que le modele recoive toujours les memes colonnes, dans le meme ordre.
# Toutes sont connues au moment de commander la semaine S (voir src/features.py).
CATEGORIELLES = ['magasin', 'rayon_code', 'type_magasin_code', 'city_code', 'state_code', 'cluster']

VARIABLES = CATEGORIELLES + [
    'perissable',
    # ventes passees (S-1 et avant)
    'ventes_s1', 'ventes_s2', 'ventes_s3', 'ventes_s4', 'ventes_s52',
    'moy_4s', 'moy_8s', 'moy_13s', 'ecart_type_8s',
    # promotions : planifiees pour S, et celles du passe
    'promo', 'promo_s1', 'promo_moy_4s', 'promo_relative',
    # calendrier de la semaine S
    'jours_ouverts', 'jours_ouverts_s1', 'jours_feries', 'jours_evenement', 'jours_seisme',
    'jours_travailles_exceptionnels', 'jours_paie', 'semaine_annee', 'mois',
    # contexte
    'petrole_s1',
]

CIBLE = 'ventes'


def X(df):
    """Les variables d'entree, en float (un modele MLflow attend un schema numerique stable)."""
    x = df[VARIABLES].copy()
    x['magasin'] = x['magasin'].astype('int64')
    return x.astype('float64')
