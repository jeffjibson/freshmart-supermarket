#!/usr/bin/env bash
set -euo pipefail

# Task 8: Deploy FreshMart to a local Minikube Kubernetes cluster
VERSION="${1:-1.0.0}"

docker build -t "freshmart-backend:${VERSION}" ./backend
docker build -t "freshmart-frontend:${VERSION}" ./frontend

minikube status >/dev/null 2>&1 || minikube start
minikube image load "freshmart-backend:${VERSION}"
minikube image load "freshmart-frontend:${VERSION}"

kubectl apply -f k8s/
kubectl rollout status deployment/freshmart-postgres -n freshmart --timeout=120s
kubectl rollout status deployment/freshmart-backend -n freshmart --timeout=120s
kubectl rollout status deployment/freshmart-frontend -n freshmart --timeout=120s

echo "FreshMart URL:"
minikube service freshmart-frontend -n freshmart --url
