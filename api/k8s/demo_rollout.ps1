# adapte des commandes du TP9 (kind, rolling update, rollout undo)
# Demonstration (depuis api/, apres python exporter_modele.py et --version 16 --sortie api/models_v16) :
#   docker build -t ventes-api:v18 . ; docker build --build-arg MODELES=models_v16 -t ventes-api:v16 .
#   kind create cluster --name ventes ; kind load docker-image ventes-api:v18 ventes-api:v16 --name ventes
#   .\k8s\demo_rollout.ps1
# Scenario : v18 (champion) en service ; on deploie par erreur v16 (candidat REFUSE par le flow du
# 2017-07-30, plus cher) ; on le constate (/v1/model-info) ; kubectl rollout undo revient a v18.
$ctx = '--context=kind-ventes'      # toujours le cluster du projet, jamais celui des TP

# 1. Secrets : depuis .env et certs/, jamais ecrits dans les manifestes. Seules les variables utiles a l'API.
$envs = Get-Content .env | Where-Object { $_ -match '^(API_KEY|LIMITE_PAR_MINUTE|ORIGINES_WEB)=' }
$lit = $envs | ForEach-Object { "--from-literal=$_" }
kubectl $ctx create secret generic ventes-api-env @lit --dry-run=client -o yaml | kubectl $ctx apply -f -
kubectl $ctx create secret generic ventes-api-certs --from-file=certs/server.pem --from-file=certs/server.key `
    --dry-run=client -o yaml | kubectl $ctx apply -f -

# 2. Deploiement initial : v18
kubectl $ctx apply -f k8s/deployment.yaml -f k8s/service.yaml
kubectl $ctx rollout status deployment/ventes-api --timeout=180s
kubectl $ctx exec deploy/ventes-api -- id                      # uid=1000(app) : pas root

# 3. Client dans le cluster pendant toute la suite (1 appel par seconde)
kubectl $ctx delete pod client-rollout --ignore-not-found
kubectl $ctx apply -f k8s/client.yaml
Start-Sleep 15

# 4. Mise a jour progressive vers v16 (la mauvaise version)
kubectl $ctx set image deployment/ventes-api api=ventes-api:v16
kubectl $ctx annotate deployment/ventes-api kubernetes.io/change-cause='ventes-api:v16 (candidat refuse, deploye par erreur)' --overwrite
kubectl $ctx rollout status deployment/ventes-api --timeout=180s
Start-Sleep 10

# 5. Retour arriere
kubectl $ctx rollout undo deployment/ventes-api
kubectl $ctx rollout status deployment/ventes-api --timeout=180s
kubectl $ctx rollout history deployment/ventes-api

# 6. Ce qu'a vu le client : versions successives, et aucune erreur
kubectl $ctx wait --for=jsonpath='{.status.phase}'=Succeeded pod/client-rollout --timeout=300s
$lignes = kubectl $ctx logs client-rollout
$lignes | Group-Object { ($_ -split ' ')[1..2] -join ' ' } | Select-Object Count, Name | Format-Table -AutoSize
$prec = ''; foreach ($l in $lignes) { $v = ($l -split ' ')[2]; if ($v -ne $prec) { "$l   <- changement"; $prec = $v } }
