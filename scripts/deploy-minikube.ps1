param(
    [string]$Version = "1.0.0"
)
$ErrorActionPreference = "Stop"

# Task 8: Deploy FreshMart to a local Minikube Kubernetes cluster
docker build -t "freshmart-backend:$Version" ./backend
docker build -t "freshmart-frontend:$Version" ./frontend

minikube status 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    minikube start
}

minikube image load "freshmart-backend:$Version"
minikube image load "freshmart-frontend:$Version"

kubectl apply -f k8s/
kubectl rollout status deployment/freshmart-postgres -n freshmart --timeout=120s
kubectl rollout status deployment/freshmart-backend -n freshmart --timeout=120s
kubectl rollout status deployment/freshmart-frontend -n freshmart --timeout=120s

Write-Host "FreshMart URL:"
minikube service freshmart-frontend -n freshmart --url
