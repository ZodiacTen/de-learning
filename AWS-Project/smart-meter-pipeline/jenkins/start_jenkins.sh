#!/usr/bin/env bash
# Starts Jenkins in Docker on http://localhost:8080 (user: admin).
# Uses the temporary credentials of your AWS SSO login. When they expire,
# run `aws sso login` and this script again.
# Stop:   docker compose -p smp-visakh-jenkins stop
# Delete: docker compose -p smp-visakh-jenkins down -v
set -euo pipefail
cd "$(dirname "$0")"

PROFILE="${AWS_PROFILE:-aws-data-engineering-visakh}"

if [ -z "${JENKINS_ADMIN_PASSWORD:-}" ]; then
  read -rsp "Choose a Jenkins admin password: " JENKINS_ADMIN_PASSWORD; echo
fi
[ -n "${JENKINS_ADMIN_PASSWORD}" ] || { echo "The password cannot be empty."; exit 1; }
export JENKINS_ADMIN_PASSWORD

credentials="$(aws configure export-credentials --profile "${PROFILE}" --format env)"
eval "${credentials}"

docker compose up -d --build
echo "Jenkins is starting: http://localhost:8080 (user: admin)"
