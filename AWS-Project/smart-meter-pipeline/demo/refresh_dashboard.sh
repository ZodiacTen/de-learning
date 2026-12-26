#!/usr/bin/env bash
# Refreshes the four QuickSight datasets (SPICE) and waits until they are ready.
# The workflow already does this. Use this script only as a fallback, then reload the dashboard page in the browser.
set -euo pipefail
export AWS_PROFILE="${AWS_PROFILE:-aws-data-engineering-visakh}" AWS_REGION="${AWS_REGION:-eu-west-2}" AWS_PAGER=""

account="$(aws sts get-caller-identity --query Account --output text)" \
  || { echo "Please run: aws sso login --profile ${AWS_PROFILE}"; exit 1; }
id="refresh-$(date +%Y%m%d%H%M%S)"
datasets="smp-visakh-daily-usage smp-visakh-usage-by-tariff smp-visakh-customer-summary smp-visakh-pipeline-health"

for d in ${datasets}; do
  aws quicksight create-ingestion --aws-account-id "${account}" --data-set-id "${d}" --ingestion-id "${id}" >/dev/null
done
echo "Refresh started, please wait..."

for d in ${datasets}; do
  while true; do
    read -r state rows <<< "$(aws quicksight describe-ingestion --aws-account-id "${account}" --data-set-id "${d}" \
      --ingestion-id "${id}" --query 'Ingestion.[IngestionStatus,RowInfo.RowsIngested]' --output text)"
    case "${state}" in
      COMPLETED) echo "  ${d}: ready (${rows} rows)"; break ;;
      FAILED|CANCELLED) echo "  ${d}: ${state}"; exit 1 ;;
      *) sleep 2 ;;
    esac
  done
done
echo "DONE. Reload the dashboard page now."
