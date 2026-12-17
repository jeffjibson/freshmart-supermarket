#!/usr/bin/env bash
set -euo pipefail

# Task 9: Package and deploy FreshMart using Helm charts
VERSION="${1:-1.0.0}"

mkdir -p dist
helm lint ./helm/freshmart
helm package ./helm/freshmart --version "$VERSION" --app-version "$VERSION" -d ./dist

helm upgrade --install freshmart "./dist/freshmart-${VERSION}.tgz" \
  --namespace freshmart \
  --create-namespace \
  --set "backend.image.tag=${VERSION}" \
  --set "frontend.image.tag=${VERSION}" \
  --atomic \
  --wait \
  --timeout 180s

helm status freshmart -n freshmart
