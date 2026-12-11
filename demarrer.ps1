# adapte de tp-mlops/demo.ps1 (TP6-TP7) : lance tous les services du projet, chacun dans sa fenetre
# Usage (racine du projet) : .\demarrer.ps1        Docker Desktop doit etre lance (conteneur ventes-api).
# Relancable sans risque : un service dont le port ecoute deja n'est pas lance une deuxieme fois.
$P = $PSScriptRoot

function Occupe($port) { [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) }

function Lancer($titre, $dossier, $cmd, $port = 0) {
    if ($port -and (Occupe $port)) { Write-Host "deja lance : $titre"; return }
    $s = "`$host.ui.RawUI.WindowTitle='$titre'; Set-Location '$P\$dossier'; . '$P\.venv\Scripts\Activate.ps1'; $cmd"
    $e = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($s))
    Start-Process powershell -ArgumentList "-NoExit", "-EncodedCommand", $e
    Write-Host "lance : $titre"
}

function Attendre($port) {
    $t = 0
    while (-not (Occupe $port) -and $t -lt 120) {
        Start-Sleep 2; $t += 2
    }
    Write-Host ("  port $port " + $(if ($t -lt 120) { "pret" } else { "TOUJOURS ABSENT" }))
}

# 1. Les serveurs de base
Lancer 'MLflow 5000'   '.'   'mlflow server --host 127.0.0.1 --port 5000 --workers 1 --backend-store-uri sqlite:///mlflow.db --default-artifact-root ./mlartifacts' 5000
Lancer 'Prefect 4200'  '.'   'prefect server start' 4200
Lancer 'Node-RED 1880' '.'   "node-red --userDir nodered/.userdir --port 1880 '$P\nodered\flows.json'" 1880
Attendre 5000; Attendre 4200; Attendre 1880

# 2. Ce qui depend des serveurs : deploiement planifie, API (HTTPS), site Django
# Le deploiement n'ouvre pas de port : on le reconnait a sa ligne de commande (jamais deux en meme temps)
$hebdo = Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -like '*reentrainement.py*--servir*' }
if ($hebdo) { Write-Host 'deja lance : Prefect hebdo (cron lundi 6 h)' }
else { Lancer 'Prefect hebdo (cron lundi 6 h)' '.' 'python flows/reentrainement.py --servir' }
# L'image du champion exporte (api/models/meta.json, mis a jour par le flow a chaque promotion).
# Si elle n'est pas encore construite (nouveau champion), on garde la derniere image connue et on le dit.
$version = (Get-Content "$P\api\models\meta.json" -Raw | ConvertFrom-Json).version
$image = "ventes-api:v$version"
docker image inspect $image *> $null
if (-not $?) {
    Write-Host "ATTENTION : $image absente (cd api ; docker build -t $image .) ; on lance ventes-api:v18"
    $image = 'ventes-api:v18'
}
docker rm -f ventes-api *> $null
docker run -d --name ventes-api -p 8001:8001 --env-file "$P\api\.env" -v "$P\api\certs:/app/certs:ro" $image | Out-Null
Write-Host "lance : API $image (Docker, 8001)"
Lancer 'Django 8010'   'web' 'python manage.py runserver 127.0.0.1:8010 --insecure' 8010
# Pour l'API, le port ne prouve rien : Docker l'ouvre des le demarrage du conteneur, avant le chargement
# du modele. On attend la ligne d'uvicorn, ecrite une fois le modele charge (essai du 2026-12-11 : ~20 s).
$t = 0
while (-not ((docker logs ventes-api 2>&1) -match 'Uvicorn running') -and $t -lt 120) { Start-Sleep 2; $t += 2 }
Write-Host ("  API " + $(if ($t -lt 120) { "prete (modele charge, $t s)" } else { "TOUJOURS PAS PRETE : docker logs ventes-api" }))
Attendre 8010

# 3. Les interfaces dans le navigateur
Start-Process 'http://127.0.0.1:5000'    # MLflow
Start-Process 'http://127.0.0.1:4200'    # Prefect
Start-Process 'http://127.0.0.1:1880'    # Node-RED
Start-Process 'http://127.0.0.1:8010'    # site du chef de rayon
Write-Host 'Tout est lance. Le deploiement Prefect hebdo passe a Ready en ~1 min (page Deployments).'
Write-Host 'Deroule : docs/SOUTENANCE.md'
