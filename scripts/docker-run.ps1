$ErrorActionPreference = "Stop"

# Task 1: Build and run FreshMart using standalone Docker CLI commands
$NetworkName = "freshmart-standalone-net"
$DbPassword = if ($env:POSTGRES_PASSWORD) { $env:POSTGRES_PASSWORD } else { "freshmart_dev_password" }

$existingNet = docker network ls --filter "name=^$NetworkName$" --format "{{.Name}}"
if (-not $existingNet) {
    docker network create $NetworkName | Out-Null
}

docker build -t freshmart-backend:1.0.0 ./backend
docker build -t freshmart-frontend:1.0.0 ./frontend

docker rm -f freshmart-db freshmart-api freshmart-web 2>$null | Out-Null

docker run -d `
  --name freshmart-db `
  --network $NetworkName `
  -e POSTGRES_DB=freshmart `
  -e POSTGRES_USER=freshmart_user `
  -e POSTGRES_PASSWORD=$DbPassword `
  -v freshmart-standalone-pgdata:/var/lib/postgresql/data `
  postgres:16-alpine

Write-Host "Waiting for PostgreSQL..."
do {
    Start-Sleep -Seconds 2
    docker exec freshmart-db pg_isready -U freshmart_user -d freshmart | Out-Null
} while ($LASTEXITCODE -ne 0)

docker run -d `
  --name freshmart-api `
  --network $NetworkName `
  -e DATABASE_URL="postgresql://freshmart_user:${DbPassword}@freshmart-db:5432/freshmart" `
  -e APP_ENV=production `
  -p 5000:5000 `
  freshmart-backend:1.0.0

docker run -d `
  --name freshmart-web `
  --network $NetworkName `
  -e API_UPSTREAM=freshmart-api:5000 `
  -p 8080:80 `
  freshmart-frontend:1.0.0

Write-Host "FreshMart is running at http://localhost:8080"
