#!/usr/bin/env bash
# Deploys the Gold views: runs every NN_*.sql file in this folder, in order.
# Needs AWS credentials (AWS_PROFILE on your Mac, a role in Jenkins) and the
# Athena workgroup created by Terraform.
set -euo pipefail

WORKGROUP="${WORKGROUP:-smp-visakh-wg}"
DATABASE="${DATABASE:-smp_visakh_db}"
REGION="${AWS_REGION:-eu-west-2}"

cd "$(dirname "$0")"

for file in [0-9]*.sql; do
  echo "Deploying ${file}"
  # Remove comment lines: Athena runs the statement exactly as sent
  sql="$(grep -v '^--' "${file}")"
  id="$(aws athena start-query-execution \
        --region "${REGION}" \
        --work-group "${WORKGROUP}" \
        --query-execution-context "Database=${DATABASE}" \
        --query-string "${sql}" \
        --query 'QueryExecutionId' --output text)"

  while true; do
    state="$(aws athena get-query-execution --region "${REGION}" \
              --query-execution-id "${id}" \
              --query 'QueryExecution.Status.State' --output text)"
    case "${state}" in
      SUCCEEDED) echo "  OK"; break ;;
      FAILED|CANCELLED)
        reason="$(aws athena get-query-execution --region "${REGION}" \
                  --query-execution-id "${id}" \
                  --query 'QueryExecution.Status.StateChangeReason' --output text)"
        echo "  ${state}: ${reason}"
        exit 1 ;;
      *) sleep 2 ;;
    esac
  done
done
echo "All Gold views deployed."
