# Modele "ratio au niveau recent" (J2).
# Probleme constate (4 premieres executions) : un LightGBM sur les ventes brutes ou leur log prevoit
# systematiquement trop bas (biais -2 a -4,5 %), car les ventes croissent et un arbre n'extrapole pas
# au-dela des niveaux vus a l'entrainement.
# Solution : apprendre r = ventes / b, avec b = moyenne des 4 dernieres semaines + 1 (la regle actuelle),
# puis prevoir r_chapeau x b. Le modele apprend "de combien la semaine S s'ecarte du niveau recent".
# Avec une perte L1 ponderee par b :  b x |y/b - r| = |y - r.b|  -> on minimise exactement l'erreur
# absolue en unites, c'est-a-dire le numerateur du WMAPE.
import numpy as np
from lightgbm import LGBMRegressor


def niveau(X):
    """Niveau recent b : moyenne des 4 dernieres semaines, a defaut 13 semaines, + 1 (jamais 0)."""
    return X['moy_4s'].fillna(X['moy_13s']).fillna(0).clip(lower=0).to_numpy() + 1.0


class ModeleRatio:                       # classe simple : fit / predict, comme un modele scikit-learn
    def __init__(self, categorical_feature=None, **lgbm):
        self.categorical_feature = categorical_feature
        self.lgbm = lgbm

    def fit(self, X, y):
        b = niveau(X)
        self.modele_ = LGBMRegressor(**self.lgbm)
        self.modele_.fit(X, np.asarray(y) / b, sample_weight=b,
                         categorical_feature=self.categorical_feature or 'auto')
        return self

    def predict(self, X):
        return self.modele_.predict(X) * niveau(X)

    @property
    def feature_importances_(self):
        return self.modele_.feature_importances_
