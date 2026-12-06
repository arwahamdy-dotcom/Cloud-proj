#!/usr/bin/env bash
# usage: bash scripts/upload_to_s3.sh <bucket> <version>   e.g. bash scripts/upload_to_s3.sh my-team-bucket v1
set -euo pipefail
BUCKET="$1"; VER="$2"
aws s3 sync "data/${VER}/" "s3://${BUCKET}/datasets/${VER}/" --exclude ".*"
aws s3 ls "s3://${BUCKET}/datasets/${VER}/"
echo "Share with the team: s3://${BUCKET}/datasets/${VER}/  (dataset version ${VER})"
