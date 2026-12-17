# FreshMart Supermarket Management System

End-to-end DevOps & Cloud-Native implementation for **FreshMart** (a 3-branch supermarket chain in Kigali: *Kigali Heights*, *Nyabugogo*, and *Remera*).

## System Architecture

- **Web Frontend (`frontend/`)**: Responsive POS, Inventory, Supplier Ordering, Customer Loyalty, and Daily Sales Reporting dashboard served via Nginx (with `/api` reverse proxy).
- **REST API Backend (`backend/`)**: Python Flask + Gunicorn REST API supporting PostgreSQL (production/Docker/K8s) and SQLite (fast local unit testing).
- **Database (`db/`)**: PostgreSQL 16 schema and seed data for Kigali branches, products, suppliers, loyalty customers, and sales.

---

## DevOps Tasks Covered

| # | Task | Implementation Files |
|---|------|----------------------|
| 1 | Build and run FreshMart with Docker | `backend/Dockerfile`, `frontend/Dockerfile`, `scripts/docker-run.ps1`, `scripts/docker-run.sh` |
| 2 | Orchestrate multi-container app with Docker Compose | `docker-compose.yml`, `docker-compose.test.yml`, `.env.example` |
| 3 | Configure a declarative Jenkins pipeline (build stage) | `Jenkinsfile` (Checkout, Build Backend & Frontend images) |
| 4 | Automate unit and integration tests in the pipeline | `backend/tests/unit/`, `backend/tests/integration/`, `Jenkinsfile`, `.github/workflows/ci.yml` |
| 5 | Integrate Static Application Security Testing (SAST) | Bandit, Semgrep & Trivy in `Jenkinsfile`, `.github/workflows/ci.yml`, `.bandit` |
| 6 | Automate releases with GitHub Actions | `.github/workflows/ci.yml`, `.github/workflows/release.yml` |
| 7 | Automate deployment with Jenkins to the system | `Jenkinsfile` (Zero-downtime rolling deploy + smoke tests + rollback) |
| 8 | Deploy FreshMart to a local Kubernetes cluster (Minikube) | `k8s/*.yaml`, `scripts/deploy-minikube.ps1`, `scripts/deploy-minikube.sh` |
| 9 | Package and deploy with Helm charts | `helm/freshmart/`, `scripts/deploy-helm.ps1`, `scripts/deploy-helm.sh` |

---

## Quick Start

### Run Locally (Python + SQLite)
```powershell
cd backend
python -m unittest discover -s tests -v
python run.py
```

### Run with Docker Compose (Task 2)
```powershell
cp .env.example .env
docker compose up --build -d
```
Access the app at `http://localhost:8080` and API health at `http://localhost:8080/health`.

### Deploy to Minikube (Task 8)
```powershell
minikube start
minikube image load freshmart-backend:1.0.0
minikube image load freshmart-frontend:1.0.0
kubectl apply -f k8s/
minikube service freshmart-frontend -n freshmart --url
```

### Package & Deploy with Helm (Task 9)
```powershell
helm lint ./helm/freshmart
helm package ./helm/freshmart -d ./dist
helm upgrade --install freshmart ./helm/freshmart --namespace freshmart --create-namespace
```
