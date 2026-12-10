# Mesure de latence (TP10, etapes 6 et 7) : 1 puis 2 processus, 1 puis 20 clients, en HTTPS.
# Usage (depuis api/, venv active, serveur MLflow lance) :  .\mesurer_latence.ps1
# La limite de debit est relevee pendant la mesure (sinon 429 apres 60 requetes).
$env:LIMITE_PAR_MINUTE = '1000000'          # prioritaire sur .env (uvicorn ne l'ecrase pas)
foreach ($w in 1, 2) {
    $srv = Start-Process -PassThru -WindowStyle Hidden uvicorn -ArgumentList `
        "api.main:app --host 127.0.0.1 --port 8001 --workers $w --env-file .env --ssl-keyfile certs/server.key --ssl-certfile certs/server.pem"
    do { Start-Sleep 2 } until (Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue)
    Start-Sleep 15                          # le temps que chaque processus charge le modele depuis MLflow
    # Chauffe, non comptee : sans elle, la premiere serie mesuree paie le demarrage
    # (premiers appels LightGBM, poignees TLS) et 1 processus parait 3 fois plus lent.
    python tests/charge.py https://127.0.0.1:8001/v1/predict 100 20 | Out-Null
    Write-Host "### $w processus"
    python tests/charge.py https://127.0.0.1:8001/v1/predict 200 1
    python tests/charge.py https://127.0.0.1:8001/v1/predict 400 20
    python tests/charge.py https://127.0.0.1:8001/v1/predict_magasin 100 1
    # /T arrete aussi les processus enfants (les workers) : sinon ils restent orphelins sur le port.
    taskkill /PID $srv.Id /T /F | Out-Null
    Start-Sleep 3
}
Remove-Item Env:LIMITE_PAR_MINUTE
