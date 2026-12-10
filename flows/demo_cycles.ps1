# Demonstration du reentrainement hebdomadaire (J4) : 4 cycles executes par le deploiement Prefect planifie.
# Prerequis (depuis la racine, venv actif) : MLflow (5000), Prefect (`prefect server start`, 4200), Node-RED
#   node-red --userDir nodered/.userdir --port 1880 "$PWD\nodered\flows.json"
# Cycle 0, a la main, une seule fois : mise en service de la simulation au 16 juillet (le champion v7 a vu
# des donnees jusqu'au 13 aout : il viendrait "du futur" pour les cycles de juillet).
#   python flows/reentrainement.py 2017-07-16 --forcer
# Puis ce script : chaque cycle "recoit" une semaine de ventes de plus.

# 1. Le deploiement planifie (cron du lundi 6 h) : un processus qui attend les executions (TP7)
$serveur = Start-Process -PassThru -WindowStyle Hidden python -ArgumentList 'flows/reentrainement.py --servir'
Start-Sleep 20
prefect deployment inspect 'reentrainement-ventes/hebdo' | Select-String 'cron|name'

# 2. Les lundis simules : une execution du deploiement par semaine arrivee, l'une apres l'autre
foreach ($fin in '2017-07-23', '2017-07-30', '2017-08-06', '2017-08-13') {
    Write-Host "### cycle : ventes recues jusqu'au dimanche $fin"
    prefect deployment run 'reentrainement-ventes/hebdo' --param semaine_fin=$fin --watch
}

# 3. Bilan : une ligne par cycle
Import-Csv reports/surveillance.csv | Format-Table donnees_fin, version_champion, wmape, wmape_regle, `
    psi_prevision, alertes, decision, candidat -AutoSize
taskkill /PID $serveur.Id /T /F | Out-Null
