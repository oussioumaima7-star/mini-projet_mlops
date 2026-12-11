# adapte de tp-mlops/demo.ps1 (TP6-TP7) : lance tous les services du projet, chacun dans sa fenetre
# Usage (racine du projet) : .\demarrer.ps1        Docker Desktop doit etre lance (conteneur ventes-api).
$P = $PSScriptRoot

function Lancer($titre, $dossier, $cmd) {
    $s = "`$host.ui.RawUI.WindowTitle='$titre'; Set-Location '$P\$dossier'; . '$P\.venv\Scripts\Activate.ps1'; $cmd"
    $e = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($s))
    Start-Process powershell -ArgumentList "-NoExit", "-EncodedCommand", $e
    Write-Host "lance : $titre"
}

function Attendre($port) {
    $t = 0
    while (-not (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) -and $t -lt 120) {
        Start-Sleep 2; $t += 2
    }
    Write-Host ("  port $port " + $(if ($t -lt 120) { "pret" } else { "TOUJOURS ABSENT" }))
}

# 1. Les serveurs de base
Lancer 'MLflow 5000'   '.'   'mlflow server --host 127.0.0.1 --port 5000 --workers 1 --backend-store-uri sqlite:///mlflow.db --default-artifact-root ./mlartifacts'
Lancer 'Prefect 4200'  '.'   'prefect server start'
Lancer 'Node-RED 1880' '.'   "node-red --userDir nodered/.userdir --port 1880 '$P\nodered\flows.json'"
Attendre 5000; Attendre 4200; Attendre 1880

# 2. Ce qui depend des serveurs : deploiement planifie, API (HTTPS), site Django
Lancer 'Prefect hebdo (cron lundi 6 h)' '.' 'python flows/reentrainement.py --servir'
docker rm -f ventes-api 2>$null | Out-Null
docker run -d --name ventes-api -p 8001:8001 --env-file "$P\api\.env" -v "$P\api\certs:/app/certs:ro" ventes-api:v18 | Out-Null
Write-Host 'lance : API ventes-api:v18 (Docker, 8001)'
Lancer 'Django 8010'   'web' 'python manage.py runserver 127.0.0.1:8010 --insecure'
Attendre 8001; Attendre 8010

# 3. Les interfaces dans le navigateur
Start-Process 'http://127.0.0.1:5000'    # MLflow
Start-Process 'http://127.0.0.1:4200'    # Prefect
Start-Process 'http://127.0.0.1:1880'    # Node-RED
Start-Process 'http://127.0.0.1:8010'    # site du chef de rayon
Write-Host 'Tout est lance. Deroule : docs/SOUTENANCE.md'
