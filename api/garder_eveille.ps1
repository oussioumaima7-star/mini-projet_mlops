# Bonus en ligne (J4) : garde l'API Render eveillee pendant la soutenance.
# Nouveau (pas d'equivalent dans les TP). L'offre gratuite de Render met le service en veille apres
# 15 min sans requete, et le reveil prend environ 1 min : le sujet exige un service accessible
# pendant TOUTE la soutenance. On interroge /health (sans cle) toutes les 5 min.
# Lancer 15 min avant la soutenance, dans une fenetre a part :
#   .\garder_eveille.ps1 -Url https://ventes-api.onrender.com -Heures 2
param([Parameter(Mandatory)][string]$Url, [double]$Heures = 2)

$fin = (Get-Date).AddHours($Heures)
while ((Get-Date) -lt $fin) {
    $debut = Get-Date
    try {
        $r = Invoke-RestMethod -Uri "$Url/health" -TimeoutSec 120
        $ms = [int]((Get-Date) - $debut).TotalMilliseconds
        Write-Host ("{0:HH:mm:ss}  ok  modele_charge={1}  {2} ms" -f (Get-Date), $r.modele_charge, $ms)
    } catch {
        Write-Host ("{0:HH:mm:ss}  ECHEC  {1}" -f (Get-Date), $_.Exception.Message)
    }
    Start-Sleep -Seconds 300
}
