#!/usr/bin/env bash
set -euo pipefail

# Task 1: Build and run FreshMart using standalone Docker CLI commands
NETWORK_NAME="freshmart-standalone-net"
DB_PASSWORD="${POSTGRES_PASSWORD:-freshmart_dev_password}"

docker network inspect "$NETWORK_NAME" >/dev/null 2>&1 || docker network create "$NETWORK_NAME"

docker build -t freshmart-backend:1.0.0 ./backend
docker build -t freshmart-frontend:1.0.0 ./frontend

docker rm -f freshmart-db freshmart-api freshmart-web >/dev/null 2>&1 || true

docker run -d \
  --name freshmart-db \
  --network "$NETWORK_NAME" \
  -e POSTGRES_DB=freshmart \
  -e POSTGRES_USER=freshmart_user \
  -e POSTGRES_PASSWORD="$DB_PASSWORD" \
  -v freshmart-standalone-pgdata:/var/lib/postgresql/data \
  postgres:16-alpine

echo "Waiting for PostgreSQL..."
until docker exec freshmart-db pg_isready -U freshmart_user -d freshmart >/dev/null 2>&1; do
  sleep 2
done

docker run -d \
  --name freshmart-api \
  --network "$NETWORK_NAME" \
  -e DATABASE_URL="postgresql://freshmart_user:${DB_PASSWORD}@freshmart-db:5432/freshmart" \
  -e APP_ENV=production \
  -p 5000:5000 \
  freshmart-backend:1.0.0

docker run -d \
  --name freshmart-web \
  --network "$NETWORK_NAME" \
  -e API_UPSTREAM=freshmart-api:5000 \
  -p 8080:80 \
  freshmart-frontend:1.0.0

echo "FreshMart is running at http://localhost:8080"
