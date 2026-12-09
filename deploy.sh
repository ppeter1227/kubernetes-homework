#!/usr/bin/env bash
set -euo pipefail

RELEASE_NAME="webapp"
CHART_DIR="./helm/webapp"
NAMESPACE="${1:-tuvpyn}"

if ! command -v helm >/dev/null 2>&1; then
  echo "Error: helm is not installed or not in PATH."
  exit 1
fi

echo "Deploying/upgrading Helm release '${RELEASE_NAME}' in namespace '${NAMESPACE}'..."
helm upgrade --install "${RELEASE_NAME}" "${CHART_DIR}" \
  --namespace "${NAMESPACE}" \
  --create-namespace

echo ""
echo "Helm release status:"
helm status "${RELEASE_NAME}" -n "${NAMESPACE}"
