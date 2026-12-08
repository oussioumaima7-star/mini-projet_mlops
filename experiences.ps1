# adapte de tp-mlops/run_tp1.ps1 (TP1) : une serie d'entrainements comparables, ici via dvc exp run (TP4)
# Chaque ligne = une experience DVC = une execution MLflow (experience "ventes").
# Tous les parametres sont passes a chaque fois : sinon les reglages d'une experience
# resteraient dans params.yaml pour la suivante.
# Usage (venv active, serveur MLflow lance) :  .\experiences.ps1   puis   dvc exp show
$grille = @(
    # cible  objective      arbres  lr    feuilles  min_enfants  colonnes  graine
    'log     regression     600     0.05  63        50           0.8       42',
    'brute   regression     600     0.05  63        50           0.8       42',
    'brute   regression_l1  600     0.05  63        50           0.8       42',
    'brute   tweedie        600     0.05  63        50           0.8       42',
    'ratio   regression     600     0.05  63        50           0.8       42',
    'ratio   regression_l1  600     0.05  63        50           0.8       42',
    'ratio   tweedie        600     0.05  63        50           0.8       42',
    'ratio   tweedie        600     0.05  31        50           0.8       42',
    'ratio   tweedie        600     0.05  127       50           0.8       42',
    'ratio   tweedie        1000    0.03  63        50           0.8       42',
    'ratio   tweedie        300     0.10  63        50           0.8       42',
    'ratio   tweedie        1200    0.05  63        50           0.8       42',
    'ratio   tweedie        600     0.05  63        20           0.8       42',
    'ratio   tweedie        600     0.05  63        200          0.8       42',
    'ratio   tweedie        600     0.05  63        50           0.5       42',
    'ratio   tweedie        600     0.05  63        50           0.8       7'
)
$i = 0
foreach ($ligne in $grille) {
    $i++
    $p = $ligne -split '\s+'
    Write-Host "=== experience $i / $($grille.Count) : $ligne"
    dvc exp run -S "train.cible=$($p[0])" -S "train.objective=$($p[1])" -S "train.n_estimators=$($p[2])" `
        -S "train.learning_rate=$($p[3])" -S "train.num_leaves=$($p[4])" `
        -S "train.min_child_samples=$($p[5])" -S "train.colsample_bytree=$($p[6])" -S "train.graine=$($p[7])"
}
# on remet la configuration de reference dans le workspace
git checkout -- params.yaml
Write-Host 'Serie terminee - comparez avec : dvc exp show   ou dans MLflow : http://127.0.0.1:5000'
