#!/usr/bin/env bash
# Deploys the Redshift external schema, star schema views and Gold views:
# runs every NN_*.sql file in this folder, in order, with the Redshift Data API.
# Needs AWS credentials (AWS_PROFILE on your Mac, a role in Jenkins).
# The admin password stays in Secrets Manager; only its address (ARN) is used.
set -euo pipefail

NAMESPACE="${NAMESPACE:-smp-visakh-ns}"
WORKGROUP="${WORKGROUP:-smp-visakh-rs-wg}"
DATABASE="${DATABASE:-smartmeter}"
export AWS_REGION="${AWS_REGION:-eu-west-2}"

cd "$(dirname "$0")"

secret_arn="$(aws redshift-serverless get-namespace --namespace-name "${NAMESPACE}" \
              --query 'namespace.adminPasswordSecretArn' --output text)"

for file in [0-9]*.sql; do
  echo "Deploying ${file}"
  id="$(aws redshift-data execute-statement \
        --workgroup-name "${WORKGROUP}" \
        --database "${DATABASE}" \
        --secret-arn "${secret_arn}" \
        --sql "$(cat "${file}")" \
        --query 'Id' --output text)"

  while true; do
    state="$(aws redshift-data describe-statement --id "${id}" --query 'Status' --output text)"
    case "${state}" in
      FINISHED) echo "  OK"; break ;;
      FAILED|ABORTED)
        reason="$(aws redshift-data describe-statement --id "${id}" --query 'Error' --output text)"
        echo "  ${state}: ${reason}"
        exit 1 ;;
      *) sleep 2 ;;
    esac
  done
done
echo "Redshift external schema and views deployed."
