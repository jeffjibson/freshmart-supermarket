param(
    [string]$Version = "1.0.0"
)
$ErrorActionPreference = "Stop"

# Task 9: Package and deploy FreshMart using Helm charts
New-Item -ItemType Directory -Force -Path dist | Out-Null
helm lint ./helm/freshmart
helm package ./helm/freshmart --version $Version --app-version $Version -d ./dist

helm upgrade --install freshmart "./dist/freshmart-$Version.tgz" `
  --namespace freshmart `
  --create-namespace `
  --set "backend.image.tag=$Version" `
  --set "frontend.image.tag=$Version" `
  --atomic `
  --wait `
  --timeout 180s

helm status freshmart -n freshmart
