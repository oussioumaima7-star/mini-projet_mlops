# Bonus en ligne (J4) : pousse l'image de l'API sur GitHub Container Registry (ghcr.io), d'ou Render la tire.
# Nouveau (pas d'equivalent dans les TP ; meme image que la demonstration kind, cf. api/k8s/demo_rollout.ps1).
# A lancer A LA MAIN, depuis api/, apres validation du binome : c'est une publication.
#   .\publier_image.ps1                 # la version du champion exporte (models/meta.json)
#   .\publier_image.ps1 -Version 16     # une autre image deja construite (ventes-api:v16)
# Prerequis : un jeton GitHub (classic) avec le droit write:packages, saisi au "docker login" (jamais stocke ici).
# Le paquet reste PRIVE sur GitHub : Render le lit avec la "Registry Credential" ghcr-ventes (read:packages).
param([string]$Version = "", [string]$Compte = "oussioumaima7-star")

if (-not $Version) { $Version = (Get-Content models/meta.json -Raw | ConvertFrom-Json).version }
$locale = "ventes-api:v$Version"
$distante = "ghcr.io/$Compte/ventes-api:v$Version"

docker image inspect $locale *> $null
if (-not $?) { Write-Host "image $locale absente : docker build -t $locale ." ; exit 1 }

docker login ghcr.io -u $Compte          # demande le jeton ; Docker le garde dans le gestionnaire Windows
if (-not $?) { exit 1 }
docker tag $locale $distante
docker push $distante
if (-not $?) { exit 1 }
Write-Host "publie : $distante"

# Redeploiement : Render ne retire pas l'image tout seul. Si RENDER_DEPLOY_HOOK (URL secrete du
# "Deploy Hook", a garder dans l'environnement, jamais dans Git) est defini, on la declenche avec la nouvelle image.
if ($env:RENDER_DEPLOY_HOOK) {
    $url = $env:RENDER_DEPLOY_HOOK + "&imgURL=" + [uri]::EscapeDataString($distante)
    Invoke-RestMethod -Method Post -Uri $url | Out-Null
    Write-Host "redeploiement Render demande"
} else {
    Write-Host "Render : Manual Deploy > Deploy an existing image, puis indiquer $distante"
}
