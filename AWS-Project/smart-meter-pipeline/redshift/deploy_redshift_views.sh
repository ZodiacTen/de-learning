#!/usr/bin/env bash
# Deploys the Redshift schemas, the materialized views over Gold and the QuickSight access:
# runs every SQL statement in this folder, in order, with the Redshift Data API.
# Run it after the first full load, because the views need the Gold tables.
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

run_sql() {
  local id state
  id="$(aws redshift-data execute-statement --workgroup-name "${WORKGROUP}" --database "${DATABASE}" \
        --secret-arn "${secret_arn}" --sql "$1" --query 'Id' --output text)"
  while true; do
    state="$(aws redshift-data describe-statement --id "${id}" --query 'Status' --output text)"
    case "${state}" in
      FINISHED) return 0 ;;
      FAILED|ABORTED)
        echo "  ${state}: $(aws redshift-data describe-statement --id "${id}" --query 'Error' --output text)"
        return 1 ;;
      *) sleep 2 ;;
    esac
  done
}

for file in [0-9]*.sql quicksight_access.sql; do
  echo "Deploying ${file}"
  # Statements in a file are separated by a semicolon at the end of a line
  while IFS= read -r -d ';' statement || [ -n "${statement}" ]; do
    run_sql "${statement}"
  done < "${file}"
  echo "  OK"
done
echo "Redshift schemas, materialized views and access deployed."
