# J2 — Référence, modèle manuel et AutoML (grille reprise de tp-mlops/reports/tp6_comparaison.md, TP6)

Toutes les colonnes sont évaluées par le même code (`src/bilan.py`).
- **Prévision** : WMAPE et biais. **Commande** (décision métier) : coût en MAD.
- **Règle de commande** : `commande = prévision × (1 + k)`, avec un `k` par groupe (périssable / non périssable) **choisi sur la validation**.
- **Test** : 2017-06-19 → 2017-08-13 (8 semaines). **Validation** : les 8 semaines précédentes.
- **Critères d'acceptation** (CADRAGE.md §7) : WMAPE ≤ 7,3 % ; coût ≤ 90 % de celui de la règle ; rayons périssables pas pires que la règle.

| Critère | Règle des 4 semaines (actuelle) | Règle + même ajustement | **Modèle manuel (champion v7)** | FLAML | H2O AutoML |
|---|---|---|---|---|---|
| Modèle | moyenne S-1…S-4 | idem, × (1 + k) | LightGBM, cible ratio au niveau récent, perte Tweedie, 1 200 arbres | LightGBM (30 essais) | forêt aléatoire DRF (10 modèles) |
| Cible | — | — | ventes / (moyenne 4 semaines + 1) | ventes brutes | ventes brutes |
| WMAPE validation | 9,69 % | — | **8,35 %** | 10,89 % | 8,86 % |
| Coût validation | 7 066 389 MAD | — | **4 708 728 MAD** | 6 075 497 MAD | 4 977 055 MAD |
| **WMAPE test** | 8,63 % | 8,63 % | **6,89 %** ✅ | 8,95 % ❌ | 7,75 % ❌ |
| Biais test (prévision) | +1,46 % | — | −2,02 % | −2,08 % | −0,10 % |
| **Coût test** | 5 857 726 MAD | 4 809 967 MAD | **3 891 714 MAD** ✅ | 4 943 620 MAD | 4 394 014 MAD |
| Gain par rapport à la règle actuelle | — | −17,9 % | **−33,6 % (1 966 012 MAD)** | −15,6 % | −25,0 % |
| WMAPE test, périssables | 6,01 % | — | **4,46 %** ✅ | 6,40 % ❌ | 5,56 % |
| Coût test, périssables | 2 525 248 MAD | — | **1 719 124 MAD** ✅ | 2 462 273 MAD | 2 163 372 MAD |
| k (périssable / non périssable) | — | −0,02 / +0,15 | 0,00 / +0,17 | −0,01 / +0,22 | −0,01 / +0,14 |
| **Décision** | référence | contrôle | **accepté, promu `champion`** | refusé | refusé |
| Taille du modèle | — | — | 8,2 Mo | 1,1 Mo | — (dans le serveur H2O) |
| Latence (33 rayons d'un magasin) | — | — | 18 ms (pyfunc, en local) | — | non mesurée |
| Dépendances en production | aucune | aucune | Python (+ `src/modeles.py`) | Python | Python + Java + serveur H2O |

## Commentaires

- **Décomposition du gain du champion** (1,97 M MAD sur 8 semaines, soit environ 12,8 M MAD par an) :
  - **≈ 1,05 M MAD viennent de la règle de commande seule** : la règle actuelle, simplement ajustée, descend à 4,81 M MAD ;
  - **≈ 0,92 M MAD viennent du modèle** (de 4,81 M à 3,89 M MAD).
- **Les deux AutoML sont refusés** parce qu'ils travaillent sur la cible brute. Un modèle à arbres n'extrapole pas la croissance des ventes : FLAML garde un biais de −2 % et fait moins bien que la règle en WMAPE.
  - La forêt H2O, qui fait une moyenne sur ses arbres, est presque sans biais (−0,1 %), mais reste au-dessus du seuil (7,75 %).
  - **La recherche automatique d'hyperparamètres ne remplace pas la formulation du problème** (le ratio au niveau récent). C'est la leçon du J2.
- **Choix du champion** : on compare le **coût en validation** entre modèles acceptés, jamais le test. Le test ne sert qu'à la décision d'acceptation. H2O est exclu de la production : il dépend de Java et d'un serveur, et perd ses modèles au redémarrage (constaté au TP6).
- **Stabilité** : avec la même configuration, changer la graine (42 contre 7) donne un WMAPE de test de 6,96 % contre 6,98 %.
- **Limite** : les deux AutoML ont tourné sur la cible brute pour rester comparables au TP6. Leur donner la cible ratio serait un essai complémentaire.
- **Sous Windows**, H2O n'a pas XGBoost. Sans validation croisée (`nfolds=0`, imposé par le découpage temporel), H2O ne construit pas de StackedEnsemble.

Sources :
- MLflow, expérience `ventes` : 18 exécutions, dont 10 acceptées ;
- registres `ventes` (alias `champion` sur la version 7), `ventes-flaml` et `ventes-h2o` ;
- `reports/flaml.json`, `reports/h2o.json`, `reports/h2o_leaderboard.csv`, `reports/metrics.json`.
