#!/usr/bin/env bash
# ════════════════════════════════════════════════════════════════════
#  migrate-uploads-to-s3.sh  —  one-time copy of existing customer files
#  (ID proofs, signatures) from the EC2 box into an S3 bucket.
#
#  Run this ON THE EC2 BOX before switching STORAGE_BACKEND to s3, so no
#  existing document is lost. It is SAFE to re-run (S3 copy overwrites the
#  same key with identical content).
#
#  It copies the Docker uploads volume contents to S3 preserving the
#  id_proofs/ and signatures/ key layout the app expects.
#
#  Usage:
#    S3_BUCKET=udumulas-lms-prod-uploads S3_PREFIX=prod/ AWS_REGION=us-east-1 \
#      bash migrate-uploads-to-s3.sh
# ════════════════════════════════════════════════════════════════════
set -euo pipefail

: "${S3_BUCKET:?Set S3_BUCKET, e.g. S3_BUCKET=udumulas-lms-prod-uploads}"
AWS_REGION="${AWS_REGION:-us-east-1}"
S3_PREFIX="${S3_PREFIX:-}"                 # e.g. "prod/" or "staging/"
CONTAINER="${BACKEND_CONTAINER:-udumulas_lms_backend}"
CONTAINER_UPLOADS="/app/uploads"           # where lms_uploads is mounted

command -v aws >/dev/null 2>&1 || { echo "✗ aws CLI not found. Run ec2-setup-ecr.sh first."; exit 1; }

# Normalize prefix (ensure single trailing slash, or empty)
if [ -n "$S3_PREFIX" ]; then
  S3_PREFIX="${S3_PREFIX#/}"; S3_PREFIX="${S3_PREFIX%/}/"
fi
DEST="s3://${S3_BUCKET}/${S3_PREFIX}"

echo "▶ Migrating existing uploads → ${DEST}"

# Pull the files out of the running container's uploads volume to a temp dir.
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

if docker ps --format '{{.Names}}' | grep -qx "$CONTAINER"; then
  echo "  Copying from container ${CONTAINER}:${CONTAINER_UPLOADS} ..."
  docker cp "${CONTAINER}:${CONTAINER_UPLOADS}/." "$TMP/" 2>/dev/null || true
else
  # Fall back to the on-host repo uploads dir if the container isn't up.
  HOST_UPLOADS="${APP_DIR:-/opt/udumulas-lms}/uploads"
  echo "  Container not running; falling back to ${HOST_UPLOADS} ..."
  [ -d "$HOST_UPLOADS" ] && cp -a "${HOST_UPLOADS}/." "$TMP/" || true
fi

# Only sync the sensitive customer folders (skip logos/public assets, which
# stay served from the app image / nginx).
COUNT=0
for sub in id_proofs signatures; do
  if [ -d "$TMP/$sub" ]; then
    n=$(find "$TMP/$sub" -type f | wc -l | tr -d ' ')
    echo "  Uploading $n file(s) from $sub/ ..."
    aws s3 sync "$TMP/$sub/" "${DEST}${sub}/" \
      --region "$AWS_REGION" \
      --sse AES256 \
      --only-show-errors
    COUNT=$((COUNT + n))
  fi
done

echo "✓ Uploaded ${COUNT} file(s) to ${DEST}"
echo
echo "Next: set these in /opt/udumulas-lms/.env, then redeploy:"
echo "  STORAGE_BACKEND=s3"
echo "  S3_BUCKET=${S3_BUCKET}"
[ -n "$S3_PREFIX" ] && echo "  S3_PREFIX=${S3_PREFIX}"
echo "  AWS_REGION=${AWS_REGION}"
echo
echo "Verify a document loads in the app (open a customer's ID proof) BEFORE"
echo "removing the local uploads volume."
