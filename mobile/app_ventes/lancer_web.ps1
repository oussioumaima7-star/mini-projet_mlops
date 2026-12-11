# Lance l'application Flutter dans Chrome (port 8082, autorise par ORIGINES_WEB comme au TP11).
# Nouveau (au TP11 l'adresse et la cle etaient ecrites dans src/config.js) : ici rien n'est dans le code,
# la cle est lue dans api/.env et passee a la compilation (--dart-define).
# Usage, depuis mobile/app_ventes :
#   .\lancer_web.ps1                                         # API locale (conteneur en HTTP sur 127.0.0.1:8002)
#   .\lancer_web.ps1 -Url https://ventes-api.onrender.com -Cle "<cle Render>"   # API en ligne (bonus)
# Pourquoi HTTP en local : le navigateur refuse le certificat de test trustme de l'API (port 8001).
# Le conteneur n'ecoute que sur 127.0.0.1 : il n'est pas joignable depuis le reseau.
param([string]$Url = "http://127.0.0.1:8002", [string]$Cle = "")

$env_api = Join-Path $PSScriptRoot "..\..\api\.env"
if (-not $Cle) {
    $Cle = (Select-String -Path $env_api -Pattern '^API_KEY=(.*)$').Matches[0].Groups[1].Value
}

if ($Url -eq "http://127.0.0.1:8002") {
    $image = "ventes-api:v" + (Get-Content (Join-Path $PSScriptRoot "..\..\api\models\meta.json") -Raw | ConvertFrom-Json).version
    docker rm -f ventes-api-mobile *> $null
    docker run -d --name ventes-api-mobile -p 127.0.0.1:8002:8002 --env-file $env_api -e TLS=0 -e PORT=8002 $image | Out-Null
    Write-Host "API locale ($image) en HTTP sur $Url ; attente du chargement du modele..."
    for ($i = 0; $i -lt 60; $i++) {
        try { Invoke-RestMethod "$Url/health" -TimeoutSec 2 | Out-Null; break } catch { Start-Sleep 1 }
    }
}

flutter run -d chrome --web-port 8082 --dart-define=API_URL=$Url --dart-define=API_KEY=$Cle
